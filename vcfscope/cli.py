"""Command line: vcfscope run | batch | qc | app."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from . import __version__, analysis, annotate, family, known, quality, regions, report, vcf as vcfmod


def _panel(args, build: str):
    if getattr(args, "bed", None):
        return regions.parse_bed(Path(args.bed).read_text(), Path(args.bed).name)
    genes = []
    if getattr(args, "genes", None):
        genes += regions.parse_gene_list(args.genes)
    if getattr(args, "gene_file", None):
        genes += regions.parse_gene_list(Path(args.gene_file).read_text())
    if genes:
        return regions.gene_panel(genes, build, args.margin, label=f"Gene panel ({len(genes)} genes)")
    return None


def _filters(args) -> analysis.Filters:
    f = analysis.Filters(pass_only=not args.all_filters, hide_poor=args.hide_poor, effects=args.effects,
                         max_af=args.max_af, clinvar_plp=args.clinvar_plp)
    if args.acmg:
        wanted = {c.strip().lower() for c in args.acmg.split(",")}
        f.acmg = [c for c in analysis.ACMG_CLASSES if c.lower() in wanted or c.split()[0].lower() in wanted]
    if args.zygosity:
        f.zygosity = [z.strip().capitalize() for z in args.zygosity.split(",")]
    return f


def _load(path: str, args, panel_genes=None):
    data = Path(path).read_bytes()
    # read once without restriction to learn the build, unless it is given
    v = vcfmod.read(data, Path(path).name, pass_only=False)
    if args.build:
        v.build, v.build_reason = args.build, "given on the command line"
    if not v.build:
        print(f"{path}: the genome build could not be read from the header; give --build GRCh37 or GRCh38",
              file=sys.stderr)
    return v


def analyse_sample(v, sample: int, args, panel) -> tuple:
    if panel is not None:
        v.variants = [x for x in v.variants if panel.contains(x.chrom, x.pos, x.end())]
    rows = analysis.build_rows(v, sample, panel=panel)
    qc = quality.sample_qc(v, sample)
    note = ""
    n_file = annotate.from_file(v)
    if n_file:
        note = f"{n_file:,} variants carry annotations from the file (VEP/snpEff)."
    if not args.no_annotate and v.build:
        candidates = [r.variant for r in rows if r.variant.passed or args.all_filters]
        try:
            msg = annotate.genebe(candidates, v.build, limit=args.annotate_limit,
                                  progress=lambda d, n: print(f"  annotated {d:,}/{n:,}", file=sys.stderr))
            note = (note + " " if note else "") + "Annotation and automated ACMG classification by GeneBe." + \
                   (f" {msg}" if msg else "")
        except annotate.AnnotationError as ex:
            note = (note + " " if note else "") + f"GeneBe annotation not available: {ex}."
            print(f"warning: {ex}", file=sys.stderr)
    trio_text = ""
    if args.mother or args.father or args.ped:
        trio = family.parse_ped(Path(args.ped).read_text(), v) if args.ped else family.Trio(
            sample, v.sample_index(args.mother) if args.mother else None,
            v.sample_index(args.father) if args.father else None)
        if trio:
            family.annotate(rows, v, trio)
            trio_text = ", ".join(f"{k}: {v.samples[i]}" for k, i in trio.relatives(v).items())
    return rows, qc, note, trio_text


def cmd_run(args) -> int:
    v = _load(args.vcf, args)
    panel = _panel(args, v.build) if (args.genes or args.gene_file or args.bed) else None
    if panel is not None and panel.missing:
        print("warning: not found at NCBI, so not analysed: " + ", ".join(panel.missing), file=sys.stderr)
    sample = v.sample_index(args.sample) if v.samples else 0
    rows, qc, note, trio_text = analyse_sample(v, sample, args, panel)
    f = _filters(args)
    if args.inheritance:
        f.inheritance = [p for p in family.PATTERNS if p.lower() in args.inheritance.lower()]
    shown = sorted(analysis.apply(rows, f), key=analysis.sort_key)
    known_calls = known.genotype(v, sample, args.known.split(",")) if args.known else []
    for w in qc.warnings:
        print("QC warning:", w, file=sys.stderr)
    text = {"tsv": lambda: report.to_delimited(shown), "csv": lambda: report.to_delimited(shown, ","),
            "json": lambda: report.to_json(shown, info, qc, known_calls)}
    info = report.info_from(v, sample, panel=panel.label if panel else "",
                            panel_genes=sorted({r.name for r in panel.regions}) if panel else [],
                            panel_missing=panel.missing if panel else [], filters=f, family=trio_text,
                            annotation_note=note, analyst=args.analyst or "", sample_id=args.sample_id or "")
    out = text[args.format]()
    if args.out:
        if args.out.endswith(".xlsx"):
            Path(args.out).write_bytes(report.to_excel(shown, qc, known_calls))
        else:
            Path(args.out).write_text(out)
    else:
        sys.stdout.write(out)
    if args.report:
        Path(args.report).write_bytes(report.pdf_report(shown, info, qc, known_calls))
        print(f"report written to {args.report}", file=sys.stderr)
    for k in known_calls:
        print(f"known variant {k.query}: {k.result} ({k.detail})", file=sys.stderr)
    print(f"{len(shown):,} of {len(rows):,} variants shown after filters: {'; '.join(f.describe())}", file=sys.stderr)
    return 0


def cmd_qc(args) -> int:
    for path in args.vcf:
        v = _load(path, args)
        print(f"# {path}  (build: {v.build or 'unknown'}{', gVCF' if v.is_gvcf else ''}; "
              f"{len(v.samples)} sample(s); caller: {v.source or 'unknown'})")
        for i, s in enumerate(v.samples or [""]):
            qc = quality.sample_qc(v, i)
            print(f"## {qc.sample}")
            for m, val, usual in qc.rows():
                print(f"{m}\t{val}\t{usual}")
            for w in qc.warnings:
                print(f"WARNING\t{w}")
    return 0


def cmd_batch(args) -> int:
    out_rows = []
    if args.report_dir:
        Path(args.report_dir).mkdir(parents=True, exist_ok=True)
    f = _filters(args)
    for path in args.vcf:
        v = _load(path, args)
        panel = _panel(args, v.build) if (args.genes or args.gene_file or args.bed) else None
        variants_all = list(v.variants)
        for i, s in enumerate(v.samples or ["sample"]):
            v.variants = list(variants_all)
            rows, qc, note, _ = analyse_sample(v, i, args, panel)
            shown = sorted(analysis.apply(rows, f), key=analysis.sort_key)
            out_rows += report.rows_to_dicts(shown, {"file": Path(path).name, "sample": s})
            print(f"{Path(path).name} {s}: {len(shown)} variant(s); QC: {'; '.join(qc.warnings) or 'ok'}",
                  file=sys.stderr)
            if args.report_dir:
                info = report.info_from(v, i, panel=panel.label if panel else "",
                                        panel_genes=sorted({r.name for r in panel.regions}) if panel else [],
                                        filters=f, annotation_note=note, analyst=args.analyst or "")
                safe = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in s)
                (Path(args.report_dir) / f"{safe}.pdf").write_bytes(report.pdf_report(shown, info, qc))
    import csv

    fields = list(dict.fromkeys(k for d in out_rows for k in d)) or ["file", "sample"]
    with open(args.out, "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="," if args.out.endswith(".csv") else "\t",
                                extrasaction="ignore")
        writer.writeheader()
        writer.writerows(out_rows)
    print(f"{len(out_rows):,} rows written to {args.out}", file=sys.stderr)
    return 0


def _free_port(preferred: int) -> int:
    import socket

    with socket.socket() as probe:
        if probe.connect_ex(("127.0.0.1", preferred)) != 0:
            return preferred
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _open_browser_when_ready(url: str, timeout: float = 90.0) -> None:
    import threading
    import time
    import urllib.request
    import webbrowser

    def wait() -> None:
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                urllib.request.urlopen(url + "/_stcore/health", timeout=2).read()
                webbrowser.open(url)
                return
            except OSError:
                time.sleep(0.5)

    threading.Thread(target=wait, daemon=True).start()


def cmd_app(args) -> int:
    app = Path(__file__).resolve().parent / "app.py"
    port = args.port or _free_port(8502)
    url = f"http://{'localhost' if args.address in ('localhost', '127.0.0.1', '0.0.0.0') else args.address}:{port}"
    command = [
        sys.executable, "-m", "streamlit", "run", str(app),
        "--server.port", str(port), "--server.address", args.address, "--server.headless", "true",
        "--server.maxUploadSize", str(args.max_upload_mb),
        "--browser.gatherUsageStats", "false", "--server.fileWatcherType", "none",
        "--client.toolbarMode", "minimal", "--theme.base", "light", "--theme.primaryColor", "#0f766e",
        "--theme.backgroundColor", "#f3f7f6", "--theme.secondaryBackgroundColor", "#e6eeec",
        "--theme.textColor", "#10302c",
    ]
    print(f"VCFScope is starting at {url}")
    print("Keep this window open while you use it; close it (or press Ctrl+C) to stop.")
    if not args.no_browser:
        _open_browser_when_ready(url)
    try:
        return subprocess.call(command)
    except KeyboardInterrupt:
        return 0


def _common(p: argparse.ArgumentParser) -> None:
    p.add_argument("--build", choices=["GRCh37", "GRCh38"], help="genome build, when the header does not say")
    p.add_argument("--genes", help="gene panel: gene symbols, comma-separated (positions from NCBI Gene)")
    p.add_argument("--gene-file", help="gene panel: a text file with one gene symbol per line")
    p.add_argument("--bed", help="regions to analyse (BED file) instead of a gene panel")
    p.add_argument("--margin", type=int, default=regions.DEFAULT_MARGIN, help="bases added on each side of a gene")
    p.add_argument("--no-annotate", action="store_true", help="do not ask GeneBe (nothing leaves this computer)")
    p.add_argument("--annotate-limit", type=int, default=annotate.DEFAULT_LIMIT,
                   help=f"most variants sent to GeneBe per sample (default {annotate.DEFAULT_LIMIT})")
    p.add_argument("--all-filters", action="store_true", help="also keep variants that failed the caller's filters")
    p.add_argument("--hide-poor", action="store_true", help="hide variants with Poor call quality")
    p.add_argument("--max-af", type=float, help="keep variants with gnomAD allele frequency at most this (e.g. 0.01)")
    p.add_argument("--effects", choices=list(analysis.EFFECT_GROUPS), default="All")
    p.add_argument("--acmg", help="keep these automated ACMG classes, e.g. \"pathogenic,likely pathogenic\"")
    p.add_argument("--clinvar-plp", action="store_true", help="keep only pathogenic/likely pathogenic in ClinVar")
    p.add_argument("--zygosity", help="keep these zygosities, e.g. \"homozygous,hemizygous\"")
    p.add_argument("--analyst", help="analyst name printed on the report")
    p.add_argument("--mother", help="sample name of the mother (family analysis)")
    p.add_argument("--father", help="sample name of the father (family analysis)")
    p.add_argument("--ped", help="PED file describing the family")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="vcfscope", description="Clinical review of VCF files")
    parser.add_argument("--version", action="version", version=f"VCFScope {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="analyse one sample of a VCF/gVCF")
    run.add_argument("vcf")
    run.add_argument("--sample", help="sample name (default: the first; the proband in a family)")
    run.add_argument("--sample-id", help="sample ID printed on the report")
    run.add_argument("--format", choices=["tsv", "csv", "json"], default="tsv")
    run.add_argument("--out", help="write the variant table to this file (.tsv/.csv/.json/.xlsx)")
    run.add_argument("--report", help="also write a PDF report")
    run.add_argument("--known", help="known variants to genotype, comma-separated (17-7674220-C-T, "
                                     "NM_000546.6:c.743G>A, rs number)")
    run.add_argument("--inheritance", help="family: keep variants fitting these patterns, e.g. \"de novo\"")
    _common(run)
    run.set_defaults(func=cmd_run)

    batch = sub.add_parser("batch", help="analyse every sample of one or more VCFs")
    batch.add_argument("vcf", nargs="+")
    batch.add_argument("--out", required=True, help="table of all samples (.tsv or .csv)")
    batch.add_argument("--report-dir", help="also write one PDF report per sample into this folder")
    _common(batch)
    batch.set_defaults(func=cmd_batch, mother=None, father=None, ped=None)

    qc = sub.add_parser("qc", help="quality-control figures of each sample")
    qc.add_argument("vcf", nargs="+")
    qc.add_argument("--build", choices=["GRCh37", "GRCh38"])
    qc.set_defaults(func=cmd_qc)

    app = sub.add_parser("app", help="start the browser interface")
    app.add_argument("--port", type=int, default=None)
    app.add_argument("--no-browser", action="store_true")
    app.add_argument("--address", default="localhost",
                     help="network address (default localhost; 0.0.0.0 for a laboratory server)")
    app.add_argument("--max-upload-mb", type=int, default=2000, help="largest VCF that can be uploaded (MB)")
    app.set_defaults(func=cmd_app)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (vcfmod.VcfError, regions.RegionError, OSError) as ex:
        print(f"error: {ex}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
