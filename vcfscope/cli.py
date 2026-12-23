"""Command line: vcfscope run | batch | qc | app."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from . import SOURCE_ID, __version__, analysis, annotate, family, known, offline, quality, regions, report, vcf as vcfmod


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
    f.search = (args.search or "").strip()
    if args.acmg:
        wanted = {c.strip().lower() for c in args.acmg.split(",")}
        f.acmg = [c for c in analysis.ACMG_CLASSES if c.lower() in wanted or c.split()[0].lower() in wanted]
    if args.zygosity:
        f.zygosity = [z.strip().capitalize() for z in args.zygosity.split(",")]
    return f


def _progress(records: int) -> None:
    print(f"  read {records:,} records", file=sys.stderr, end="\r")


def _people(header, args) -> list | None:
    """Of a file with many people, only those named on the command line are read (all would take hours)."""
    if len(header.samples) <= 20 or not hasattr(args, "sample"):
        return None
    names = [n for n in (args.sample, getattr(args, "mother", None), getattr(args, "father", None)) if n]
    if not names:
        print(f"note: the file holds {len(header.samples):,} people; the first is read. Use --sample to choose.",
              file=sys.stderr)
    return list(dict.fromkeys(header.sample_index(n) for n in names)) or [0]


def _load(path: str, args, with_panel: bool = True, known_queries: list | None = None):
    """Header first (build, samples), then one pass over the file that keeps only the gene panel, BED regions
    and known variants when they are given (a whole genome then needs little memory) and counts the sample QC
    over every variant. Returns (vcf, panel)."""
    header = vcfmod.read_header(path, Path(path).name)
    build = args.build or header.build
    if not build:
        print(f"{path}: the genome build could not be read from the header; give --build GRCh37 or GRCh38",
              file=sys.stderr)
    panel = None
    if with_panel and (getattr(args, "genes", None) or getattr(args, "gene_file", None) or getattr(args, "bed", None)):
        panel = _panel(args, build)
        if panel.missing:
            print("warning: not found at NCBI, so not analysed: " + ", ".join(panel.missing), file=sys.stderr)
    keep, keep_ids = None, None
    spots, ids = known.targets(known_queries or [], build)
    if panel is not None:
        keep_ids = ids
        keep = lambda c, a, b: panel.contains(c, a, b) or spots.contains(c, a, b)  # noqa: E731
    v = quality.load(path, Path(path).name, keep=keep, keep_ids=keep_ids, progress=_progress,
                     samples=_people(header, args), keep_blocks=spots.contains)
    print(" " * 40, file=sys.stderr, end="\r")
    if args.build:
        v.build, v.build_reason = args.build, "given on the command line"
    if panel is None and len(v.variants) > 1_000_000:
        print(f"note: {len(v.variants):,} variants were kept in memory; a gene panel (--genes, --bed) keeps only the "
              "regions of interest and needs much less memory", file=sys.stderr)
    return v, panel


def analyse_sample(v, sample: int, args, panel) -> tuple:
    rows = analysis.build_rows(v, sample, panel=panel)
    if panel is not None:
        rows = [r for r in rows if r.panel_genes]  # known variants outside the panel are only genotyped
    qc = quality.sample_qc(v, sample)
    note = "GeneBe off." if not args.annotate else ""
    n_file = annotate.from_file(v)
    if n_file:
        note += f" {n_file:,} variants carry annotations from the file (VEP/snpEff)."
    hits = offline.apply(v.variants, v.build)
    if hits:
        note += f" {hits:,} variants matched the local annotation index."
    if args.annotate and not v.build:
        note = "GeneBe skipped because the genome build is unknown. " + note
        print(note, file=sys.stderr)
    if args.annotate and v.build:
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
    queries = [q for q in (args.known or "").split(",") if q.strip()]
    v, panel = _load(args.vcf, args, known_queries=queries)
    sample = v.sample_index(args.sample) if v.samples else 0
    rows, qc, note, trio_text = analyse_sample(v, sample, args, panel)
    f = _filters(args)
    if args.inheritance:
        f.inheritance = [p for p in family.PATTERNS if p.lower() in args.inheritance.lower()]
    shown = sorted(analysis.apply(rows, f), key=analysis.sort_key)
    known_calls = known.genotype(v, sample, queries) if queries else []
    for w in qc.warnings:
        print("QC warning:", w, file=sys.stderr)
    text = {"tsv": lambda: report.to_delimited(shown), "csv": lambda: report.to_delimited(shown, ","),
            "json": lambda: report.to_json(shown, info, qc, known_calls)}
    info = report.info_from(v, sample, panel=panel.label if panel else "",
                            panel_genes=sorted({r.name for r in panel.regions}) if panel else [],
                            panel_missing=panel.missing if panel else [], filters=f, family=trio_text,
                            annotation_note=note, analyst=args.analyst or "", sample_id=args.sample_id or "")
    if args.out and args.out.endswith(".xlsx"):
        Path(args.out).write_bytes(report.to_excel(shown, qc, known_calls, info))
    elif args.out:
        Path(args.out).write_text(text[args.format](), encoding="utf-8")
    else:
        sys.stdout.write(text[args.format]())
    if args.report:
        Path(args.report).write_bytes(report.pdf_report(shown, info, qc, known_calls))
        print(f"report written to {args.report}", file=sys.stderr)
    for k in known_calls:
        print(f"known variant {k.query}: {k.result} ({k.detail})", file=sys.stderr)
    print(f"{len(shown):,} of {len(rows):,} variants shown after filters: {'; '.join(f.describe())}", file=sys.stderr)
    return 0


def cmd_qc(args) -> int:
    for path in args.vcf:
        v = quality.scan(path, Path(path).name, _progress)  # keeps no variant in memory
        if args.build:
            v.build = args.build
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
        v, panel = _load(path, args)
        for i, s in enumerate(v.samples or ["sample"]):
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
                base = Path(args.report_dir) / (safe.strip(".") or "sample")
                path_pdf = Path(f"{base}.pdf")
                number = 2
                while path_pdf.exists():
                    path_pdf = Path(f"{base}_{number}.pdf")
                    number += 1
                with path_pdf.open("xb") as output:
                    output.write(report.pdf_report(shown, info, qc))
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


def _healthy(url: str) -> bool:
    import urllib.request

    try:
        urllib.request.urlopen(url + "/_stcore/health", timeout=2).read()
        return True
    except OSError:
        return False


def _message(text: str) -> None:
    """Tell the user something even when there is no console window (a message box on Windows)."""
    if sys.stdout is not None and getattr(sys.stdout, "isatty", lambda: False)():
        print(text, file=sys.stderr)
        return
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.user32.MessageBoxW(None, text, "VCFScope", 0x10)
            return
        except Exception:
            pass
    print(text, file=sys.stderr)


def _running_file() -> Path:
    from .labsettings import home_dir

    return home_dir() / "running.json"


def cmd_app(args) -> int:
    import json
    import os
    import time
    import webbrowser

    from .labsettings import home_dir

    app = Path(__file__).resolve().parent / "app.py"
    local = args.address in ("localhost", "127.0.0.1")
    if not local or "VCFSCOPE_ROLES" in os.environ:
        from .cases import check_shared_config

        try:
            check_shared_config()
        except ValueError as exc:
            print(f"Shared launch refused. {exc} See REVIEW.md for OIDC setup.", file=sys.stderr)
            return 2
    desktop = local and not args.keep_running and "VCFSCOPE_ROLES" not in os.environ
    home_dir().mkdir(parents=True, exist_ok=True)

    # started again while it runs: open the running copy instead of a second one
    if desktop and not args.port:
        try:
            running = json.loads(_running_file().read_text())
            url = running["url"]
            if _healthy(url):
                if not args.no_browser:
                    webbrowser.open(url)
                print(f"VCFScope is already running at {url}")
                return 0
        except (OSError, ValueError, KeyError):
            pass

    # without a console window (pythonw.exe) there is nowhere to print: write to a log file
    log_path = home_dir() / "vcfscope.log"
    quiet = sys.stdout is None or sys.stderr is None
    log = open(log_path, "a", encoding="utf-8", buffering=1) if quiet else None
    if quiet:
        sys.stdout = sys.stderr = log

    port = args.port or _free_port(8502)
    url = f"http://{'localhost' if args.address in ('localhost', '127.0.0.1', '0.0.0.0') else args.address}:{port}"
    dark = args.theme == "dark"
    command = [
        sys.executable, "-m", "streamlit", "run", str(app),
        "--server.port", str(port), "--server.address", args.address, "--server.headless", "true",
        "--server.maxUploadSize", str(args.max_upload_mb),
        "--browser.gatherUsageStats", "false", "--server.fileWatcherType", "none",
        "--client.toolbarMode", "minimal", "--client.showErrorLinks", "false",
        "--theme.base", args.theme, "--theme.primaryColor", "#2f5d8a",
        "--theme.backgroundColor", "#101525" if dark else "#f5f7fa",
        "--theme.secondaryBackgroundColor", "#1c253a" if dark else "#ebeff5",
        "--theme.textColor", "#edf2f8" if dark else "#1e293b",
    ]
    env = dict(os.environ)
    contact = home_dir() / f"contact-{port}"
    contact.unlink(missing_ok=True)
    if desktop:
        env["VCFSCOPE_DESKTOP"] = "1"
        env["VCFSCOPE_CONTACT_FILE"] = str(contact)
    print(f"VCFScope is starting at {url}")
    if desktop:
        print("It stops by itself a few seconds after its browser tab is closed (or with “Close VCFScope”).")
    else:
        print("Keep this window open while you use it; close it (or press Ctrl+C) to stop.")
    options = {}
    if quiet:
        options["stdout"] = options["stderr"] = log
        options["stdin"] = subprocess.DEVNULL
        if sys.platform == "win32":
            options["creationflags"] = 0x08000000  # CREATE_NO_WINDOW
    try:
        server = subprocess.Popen(command, env=env, **options)
    except OSError as ex:
        _message(f"VCFScope could not start: {ex}")
        return 1
    try:
        deadline = time.time() + 120
        while not _healthy(url):
            if server.poll() is not None or time.time() > deadline:
                server.kill()
                _message("VCFScope could not start. The details are in this file:\n" + str(log_path)
                         if quiet else "VCFScope could not start (see the messages above).")
                return 1
            time.sleep(0.5)
        if desktop:
            _running_file().write_text(json.dumps({"url": url, "pid": server.pid}))
        if not args.no_browser:
            webbrowser.open(url)
        # desktop mode: if no browser ever opens the page, do not keep running unseen
        from .desktop import STARTUP_TIMEOUT

        opened = time.time()
        while server.poll() is None:
            if desktop and not contact.exists() and time.time() - opened > STARTUP_TIMEOUT:
                print("No browser opened VCFScope: stopping.")
                server.terminate()
                break
            time.sleep(1)
        return server.wait() or 0
    except KeyboardInterrupt:
        server.terminate()
        return 0
    finally:
        contact.unlink(missing_ok=True)
        if desktop:
            try:
                if json.loads(_running_file().read_text()).get("url") == url:
                    _running_file().unlink()
            except (OSError, ValueError):
                pass


def _common(p: argparse.ArgumentParser) -> None:
    p.add_argument("--build", choices=["GRCh37", "GRCh38"], help="genome build, when the header does not say")
    p.add_argument("--genes", help="gene panel: gene symbols, comma-separated (positions from NCBI Gene)")
    p.add_argument("--gene-file", help="gene panel: a text file with one gene symbol per line")
    p.add_argument("--bed", help="regions to analyse (BED file) instead of a gene panel")
    p.add_argument("--margin", type=int, default=regions.DEFAULT_MARGIN, help="bases added on each side of a gene")
    annotation = p.add_mutually_exclusive_group()
    annotation.add_argument("--annotate", action="store_true",
                            help="send chromosome, position, REF and ALT to GeneBe for annotation")
    annotation.add_argument("--no-annotate", dest="annotate", action="store_false",
                            help="use only annotations from the file (default)")
    p.set_defaults(annotate=False)
    p.add_argument("--allow-ncbi", action="store_true",
                   help="allow NCBI lookups for gene panels and transcript HGVS queries")
    p.add_argument("--annotate-limit", type=int, default=annotate.DEFAULT_LIMIT,
                   help=f"most variants sent to GeneBe per sample (default {annotate.DEFAULT_LIMIT})")
    p.add_argument("--search", help="match gene, variant ID, position, transcript or HGVS text")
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
    parser = argparse.ArgumentParser(prog="vcfscope", description="Clinical review of human VCF files (GRCh37/GRCh38)")
    parser.add_argument("--version", action="version", version=f"VCFScope {__version__} ({SOURCE_ID})")
    sub = parser.add_subparsers(dest="command", required=True)

    index = sub.add_parser("index", help="install a local annotation TSV")
    index.add_argument("tsv")
    index.add_argument("--source", required=True, help="database name and version for reports")
    index.add_argument("--replace", action="store_true", help="replace an existing index after successful import")
    index.set_defaults(func=offline.install)

    db = sub.add_parser("import-vcf", help="index a local ClinVar or gnomAD VCF")
    db.add_argument("database", choices=["clinvar", "gnomad"])
    db.add_argument("path")
    db.add_argument("--build", required=True, choices=["GRCh37", "GRCh38"])
    db.add_argument("--source", required=True, help="release name for reports")
    db.add_argument("--replace", action="store_true")
    db.set_defaults(func=offline.import_vcf)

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
    app.add_argument("--theme", choices=["light", "dark"], default="light")
    app.add_argument("--port", type=int, default=None)
    app.add_argument("--no-browser", action="store_true")
    app.add_argument("--address", default="localhost",
                     help="network address (default localhost; 0.0.0.0 for a laboratory server)")
    app.add_argument("--max-upload-mb", type=int, default=2000, help="largest VCF that can be uploaded (MB)")
    app.add_argument("--keep-running", action="store_true",
                     help="do not stop when the browser tab is closed (always so with --address 0.0.0.0)")
    app.set_defaults(func=cmd_app)

    args = parser.parse_args(argv)
    if args.command in ("run", "batch") and not args.allow_ncbi:
        if args.genes or args.gene_file or known.needs_ncbi((getattr(args, "known", "") or "").split(",")):
            parser.error("gene panels and transcript HGVS queries require --allow-ncbi. "
                         "For offline analysis use --bed and genomic coordinates or rs IDs.")
    try:
        return args.func(args)
    except (vcfmod.VcfError, regions.RegionError, OSError) as ex:
        print(f"error: {ex}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
