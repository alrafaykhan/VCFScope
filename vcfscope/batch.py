"""Many samples at once: every sample of every VCF given, with one gene panel, one set of filters and the
same known variants, as SangerScope's batch mode does for Sanger traces.

Each file is read once (a genome only within the gene panel or BED regions); every sample of a multi-sample
file becomes its own row. Variants are annotated with GeneBe once per position: a variant seen in several
samples is sent only once.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import analysis, annotate, known, offline, quality, report
from . import vcf as vcfmod

MAX_PEOPLE = 200          # people in one file; a larger cohort would take hours
LARGE_GZ_BYTES = 40 * 2**20
LARGE_PLAIN_BYTES = 300 * 2**20


@dataclass
class SampleResult:
    file: str
    sample: str
    index: int
    vcf: vcfmod.VcfFile
    rows: list
    qc: quality.SampleQC
    known: list = field(default_factory=list)

    @property
    def label(self) -> str:
        return self.sample if self.sample else self.file


@dataclass
class BatchResult:
    samples: list = field(default_factory=list)
    skipped: list = field(default_factory=list)   # (file, reason)
    notes: list = field(default_factory=list)
    panel: object = None


def is_large(source) -> bool:
    from pathlib import Path

    if isinstance(source, (str, Path)):
        size = Path(source).stat().st_size
        with open(source, "rb") as f:
            compressed = f.read(2) == b"\x1f\x8b"
    else:
        source.seek(0)
        compressed = source.read(2) == b"\x1f\x8b"
        source.seek(0)
        size = getattr(source, "size", 0)
        if not size and hasattr(source, "getbuffer"):
            size = len(source.getbuffer())
    return size > (LARGE_GZ_BYTES if compressed else LARGE_PLAIN_BYTES)


def run(sources: list[tuple], panel=None, build: str = "", do_annotate: bool = False, known_queries=None,
        limit: int = annotate.DEFAULT_LIMIT, progress=None) -> BatchResult:
    """`sources`: (name, file) pairs, the file as a path, bytes or an open binary file.
    `build` is used for files whose header does not state it. `progress(fraction, text)` reports progress."""
    known_queries = [q for q in (known_queries or []) if q.strip()]
    result = BatchResult(panel=panel)
    cache: dict = {}  # (build, chrom-pos-ref-alt) -> Annotation from GeneBe
    errors: set = set()
    for n, (name, source) in enumerate(sources):
        if progress:
            progress(n / max(len(sources), 1), f"Reading {name} ({n + 1} of {len(sources)})")
        try:
            header = vcfmod.read_header(source, name)
            file_build = header.build or build
            if len(header.samples) > MAX_PEOPLE:
                result.skipped.append((name, f"holds {len(header.samples):,} people: choose who to read on the "
                                             "\"Analyse a VCF\" page"))
                continue
            if panel is not None and build and file_build != build:
                result.skipped.append((name, f"file build {file_build} differs from region build {build}"))
                continue
            keep, keep_ids = None, None
            if panel is not None:
                spots, keep_ids = known.targets(known_queries, file_build)
                keep = lambda c, a, b, spots=spots: panel.contains(c, a, b) or spots.contains(c, a, b)  # noqa: E731
            elif is_large(source):
                result.skipped.append((name, "a genome-sized file: choose a gene panel or BED regions to include it"))
                continue
            def reading(records):
                progress(n / len(sources), f"Reading {name} · {records:,} records")

            v = quality.load(source, name, keep=keep, keep_ids=keep_ids, progress=reading if progress else None)
        except vcfmod.VcfError as ex:
            result.skipped.append((name, f"cannot be read: {ex}"))
            continue
        if not v.build:
            v.build, v.build_reason = build, "chosen on the batch page"
        annotate.from_file(v)
        offline.apply(v.variants, v.build)
        if do_annotate and v.build and not errors:
            for x in v.variants:
                hit = cache.get((v.build, x.key))
                if hit is not None:
                    x.annotation = hit
            try:
                message = annotate.genebe(v.variants if panel is None else
                                          [x for x in v.variants if panel.contains(x.chrom, x.pos, x.end())],
                                          v.build, limit=limit)
                if message:
                    result.notes.append(f"{name}: {message}")
            except annotate.AnnotationError as ex:
                errors.add(str(ex))
                result.notes.append(f"Annotation stopped: {ex}. The remaining files are shown without it.")
            for x in v.variants:
                if isinstance(x.annotation, annotate.Annotation) and x.annotation.source == "GeneBe":
                    cache[(v.build, x.key)] = x.annotation
        for i in range(max(len(v.samples), 1)):
            rows = analysis.build_rows(v, i, panel=panel)
            if panel is not None:
                rows = [r for r in rows if r.panel_genes]
            calls = known.genotype(v, i, known_queries) if known_queries else []
            result.samples.append(SampleResult(name, v.samples[i] if v.samples else name, i, v, rows,
                                               quality.sample_qc(v, i), calls))
    if progress:
        progress(1.0, "Done")
    return result


# ----------------------------------------------------------------------------- tables


def qc_status(s: SampleResult) -> str:
    return "Check" if s.qc.warnings else "OK"


def summary_rows(result: BatchResult, filters: analysis.Filters) -> list[dict]:
    out = []
    for s in result.samples:
        shown = analysis.apply(s.rows, filters)
        counts = analysis.summary_counts(shown)
        q = s.qc
        out.append({
            "Sample": s.label, "File": s.file, "Build": s.vcf.build,
            "Variants": len(s.rows), "Shown": len(shown),
            "ACMG classified": counts["classified"], "ClinVar records": counts["clinvar_records"],
            "P/LP (automated)": (counts["acmg_Pathogenic"] + counts["acmg_Likely pathogenic"]
                                 if counts["classified"] else None),
            "ClinVar P/LP": counts["clinvar_plp"] if counts["clinvar_records"] else None,
            "VUS": counts["acmg_Uncertain significance"] if counts["classified"] else None,
            "Call quality Good/Check/Poor": f"{sum(r.rating.level == 'Good' for r in shown)}/"
                                            f"{sum(r.rating.level == 'Check' for r in shown)}/"
                                            f"{sum(r.rating.level == 'Poor' for r in shown)}",
            "Ti/Tv": round(q.titv, 2) if q.titv else None,
            "Het/hom": round(q.het_hom, 2) if q.het_hom else None,
            "Median depth": q.median_dp, "Sex": q.sex.split(" ")[0],
            "Sample QC": qc_status(s), "QC notes": " ".join(q.warnings),
        })
    return out


def all_variants(result: BatchResult, filters: analysis.Filters) -> list[tuple]:
    """(sample result, row) of every variant shown, most relevant first."""
    pairs = [(s, r) for s in result.samples for r in analysis.apply(s.rows, filters)]
    return sorted(pairs, key=lambda p: analysis.sort_key(p[1]))


def known_matrix(result: BatchResult) -> list[dict]:
    out = []
    for s in result.samples:
        row = {"Sample": s.label}
        for k in s.known:
            row[k.query] = k.result
        out.append(row)
    return out


def variants_table(result: BatchResult, filters: analysis.Filters, delimiter: str = "\t") -> str:
    import csv
    import io

    dicts = [{"sample": s.label, "file": s.file, **r.to_dict()} for s, r in all_variants(result, filters)]
    if not dicts:
        return ""
    buffer = io.StringIO()
    fields = list(dict.fromkeys(k for d in dicts for k in d))
    writer = csv.DictWriter(buffer, fieldnames=fields, delimiter=delimiter, lineterminator="\n", extrasaction="ignore")
    writer.writeheader()
    writer.writerows(dicts)
    return buffer.getvalue()


def _report_info(result: BatchResult, s: SampleResult, filters: analysis.Filters, analyst: str = ""):
    panel = result.panel
    return report.info_from(s.vcf, s.index, analyst=analyst, filters=filters,
                            panel=panel.label if panel else "",
                            panel_genes=sorted({r.name for r in panel.regions}) if panel else [],
                            panel_missing=panel.missing if panel else [])


def excel(result: BatchResult, filters: analysis.Filters, *, columns=None) -> bytes:
    import io

    import pandas as pd

    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        metadata = [report.metadata_table(_report_info(result, s, filters), analysis.apply(s.rows, filters))
                    for s in result.samples]
        pd.DataFrame(summary_rows(result, filters)).to_excel(writer, sheet_name="Samples", index=False)
        pd.DataFrame([{"sample": s.label, "file": s.file, **r.to_dict()} for s, r in all_variants(result, filters)], columns=columns) \
            .to_excel(writer, sheet_name="Variants", index=False)
        if any(s.known for s in result.samples):
            pd.DataFrame(known_matrix(result)).to_excel(writer, sheet_name="Known variants", index=False)
        pd.DataFrame(metadata).to_excel(writer, sheet_name="Analysis", index=False)
        pd.DataFrame([{"Filters": "; ".join(filters.describe())}]).to_excel(writer, sheet_name="Filters", index=False)
        report.finish_excel(writer.book)
    return buffer.getvalue()


def reports_zip(result: BatchResult, filters: analysis.Filters, analyst: str = "", progress=None) -> bytes:
    """One PDF report per sample, in a zip."""
    import io
    import re
    import zipfile

    buffer = io.BytesIO()
    used = set()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        for n, s in enumerate(result.samples):
            if progress:
                progress(n / max(len(result.samples), 1), f"Report {n + 1} of {len(result.samples)}")
            shown = sorted(analysis.apply(s.rows, filters), key=analysis.sort_key)
            info = _report_info(result, s, filters, analyst)
            name = re.sub(r"[^A-Za-z0-9._-]+", "_", s.label).strip("_") or "sample"
            while name in used:
                name += "_"
            used.add(name)
            z.writestr(f"{name}_report.pdf", report.pdf_report(shown, info, s.qc, s.known))
    return buffer.getvalue()
