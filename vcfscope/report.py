"""Tables (TSV, CSV, JSON, Excel) and the printable PDF report of one sample."""

from __future__ import annotations

from collections import Counter
import csv
import io
import json
from dataclasses import asdict, dataclass, field
from datetime import datetime

from . import COPYRIGHT, SOURCE_ID, __version__
from .analysis import ACMG_CLASSES, Filters, Row, clinvar_plp
from .quality import SampleQC, Thresholds, lab_thresholds
from .vcf import VcfFile


def latin(text) -> str:
    """Text restricted to what the built-in PDF fonts can show."""
    text = str(text)
    for a, b in (("–", "-"), ("—", "-"), ("·", "-"), ("★", "*"), ("…", "..."),
                 ("“", '"'), ("”", '"'), ("‘", "'"), ("’", "'"), ("−", "-"),
                 ("≥", ">="), ("≤", "<=")):
        text = text.replace(a, b)
    return text.encode("latin-1", "replace").decode("latin-1")


@dataclass
class ReportInfo:
    sample: str
    file_name: str = ""
    build: str = ""
    sample_id: str = ""
    patient: str = ""
    analyst: str = ""
    indication: str = ""
    panel: str = ""
    panel_genes: list = field(default_factory=list)
    panel_missing: list = field(default_factory=list)
    filters: Filters | None = None
    family: str = ""
    annotation_note: str = ""
    generated_at: str = field(default_factory=lambda: datetime.now().astimezone().isoformat(timespec="seconds"))
    thresholds: Thresholds = field(default_factory=lab_thresholds)

    def metadata(self, rows: list[Row]) -> dict:
        return {
            "software": f"VCFScope {__version__}", "source_id": SOURCE_ID, "date": self.generated_at,
            "sample": self.sample, "file": self.file_name, "build": self.build,
            "panel": self.panel, "panel_genes": self.panel_genes, "panel_missing": self.panel_missing,
            "family": self.family, "annotation_note": self.annotation_note,
            "annotation_sources": source_counts(rows), "reported_variants": len(rows),
            "filters": self.filters.describe() if self.filters else [],
            "filter_settings": asdict(self.filters) if self.filters else {},
            "quality_thresholds": asdict(self.thresholds),
        }


def source_counts(rows: list[Row]) -> dict[str, int]:
    return dict(Counter(r.a.source or "Unannotated" for r in rows))


def metadata_table(info: ReportInfo, rows: list[Row]) -> dict:
    return {key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
            for key, value in info.metadata(rows).items()}


# ----------------------------------------------------------------------------- tables


def rows_to_dicts(rows: list[Row], extra: dict | None = None) -> list[dict]:
    return [{**(extra or {}), **r.to_dict()} for r in rows]


def to_delimited(rows: list[Row], delimiter: str = "\t", extra: dict | None = None) -> str:
    dicts = rows_to_dicts(rows, extra)
    out = io.StringIO()
    if not dicts:
        return ""
    fields = list(dict.fromkeys(k for d in dicts for k in d))
    writer = csv.DictWriter(out, fieldnames=fields, delimiter=delimiter, lineterminator="\n", extrasaction="ignore")
    writer.writeheader()
    writer.writerows(dicts)
    return out.getvalue()


def to_json(rows: list[Row], info: ReportInfo, qc: SampleQC | None = None, known=None) -> str:
    return json.dumps({
        **info.metadata(rows),
        "qc": None if qc is None else {k: v for k, v in qc.__dict__.items()},
        "known_variants": [k.__dict__ for k in (known or [])],
        "variants": rows_to_dicts(rows),
    }, indent=2, default=str)


def finish_excel(book):
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    for sheet in book:
        sheet.freeze_panes = "B2"
        sheet.auto_filter.ref = sheet.dimensions
        for row in sheet.iter_rows():
            for cell in row:
                # All input strings, including reviewer notes, must stay literal.
                if cell.data_type == "f":
                    cell.data_type = "s"
        for cell in sheet[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="24496F")
            sheet.column_dimensions[get_column_letter(cell.column)].width = max(16, min(48, len(str(cell.value)) + 5))


def to_excel(rows: list[Row], qc: SampleQC | None = None, known=None, info: ReportInfo | None = None,
             *, columns=None) -> bytes:
    import pandas as pd

    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        pd.DataFrame(rows_to_dicts(rows), columns=columns).to_excel(writer, sheet_name="Variants", index=False)
        if info is not None:
            pd.DataFrame(list(metadata_table(info, rows).items()), columns=["Field", "Value"]).to_excel(
                writer, sheet_name="Analysis", index=False)
        if qc is not None:
            pd.DataFrame(qc.rows(), columns=["Measure", "Value", "Usual range"]).to_excel(
                writer, sheet_name="QC", index=False)
        if known:
            pd.DataFrame([k.__dict__ for k in known]).to_excel(writer, sheet_name="Known variants", index=False)
        finish_excel(writer.book)
    return buffer.getvalue()


# ----------------------------------------------------------------------------- PDF


SHORT = {"uncertain significance": "VUS", "likely pathogenic": "LP", "likely benign": "LB",
         "pathogenic": "P", "benign": "B"}


def short(text: str) -> str:
    """Pathogenic -> P, Uncertain significance -> VUS, ... keeping anything after the class."""
    low = (text or "").lower()
    for long, abbr in SHORT.items():
        if low.startswith(long):
            return abbr + text[len(long):]
    return (text or "")[:28]


def _af(x) -> str:
    if x is None:
        return "-"
    if x == 0:
        return "absent"
    return f"{x:.2%}" if x >= 0.0001 else f"{x:.1e}"


def pdf_report(rows: list[Row], info: ReportInfo, qc: SampleQC | None = None, known=None,
               detail_classes=("Pathogenic", "Likely pathogenic", "Uncertain significance")) -> bytes:
    from fpdf import FPDF

    from .labsettings import load, pdf_header, pdf_signoff

    layout = load()
    accent = bytes.fromhex(layout["accent"].lstrip("#"))

    class Report(FPDF):
        def footer(self):
            self.set_y(-12)
            self.set_font("Helvetica", "I", 7)
            self.set_text_color(110, 110, 110)
            self.cell(0, 5, latin(f"VCFScope {__version__} - {info.sample} - page {self.page_no()}/{{nb}}"), align="C")
            self.set_text_color(0, 0, 0)

    pdf = Report(orientation="P", unit="mm", format=layout["paper"])
    pdf.alias_nb_pages()
    pdf.set_auto_page_break(True, margin=16)
    pdf.add_page()
    width = pdf.w - pdf.l_margin - pdf.r_margin
    pdf_header(pdf, "Variant report (VCF)")

    def heading(text):
        pdf.ln(2)
        pdf.set_font("Helvetica", "B", 11)
        pdf.set_fill_color(*(int(230 + x * 0.095) for x in accent))
        pdf.cell(0, 7, latin(text), fill=True, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(1)

    def pairs(items):
        for label, value in items:
            if value in ("", None):
                continue
            pdf.set_font("Helvetica", "B", 8.5)
            pdf.cell(42, 4.8, latin(label))
            pdf.set_font("Helvetica", "", 8.5)
            pdf.multi_cell(width - 42, 4.8, latin(value), new_x="LMARGIN", new_y="NEXT", align="L")

    def para(text, size=8.5, style=""):
        pdf.set_font("Helvetica", style, size)
        pdf.multi_cell(width, 4.3, latin(text), new_x="LMARGIN", new_y="NEXT", align="L")

    heading("Sample")
    pairs([("Sample ID", info.sample_id or info.sample), ("Name", info.patient), ("Sample in file", info.sample),
           ("File", info.file_name), ("Genome build", f"human {info.build}" if info.build else "unknown"), ("Indication", info.indication),
           ("Family", info.family), ("Analyst", info.analyst),
           ("Generated", info.generated_at), ("Software", f"VCFScope {__version__} ({SOURCE_ID})")])

    heading("What was analysed")
    if info.panel:
        genes = ", ".join(info.panel_genes) if info.panel_genes else ""
        pairs([("Regions", info.panel), ("Genes", genes),
               ("Not found", ", ".join(info.panel_missing))])
    else:
        para("All variants in the file (no gene panel or region restriction).")
    pairs([("Filters", "; ".join(info.filters.describe()) if info.filters else "none")])
    if rows:
        pairs([("Reported annotations", ", ".join(f"{k} ({n})" for k, n in source_counts(rows).items()))])
    if info.annotation_note:
        para(info.annotation_note, 7.5, "I")
    para("A VCF lists only the variants the caller found. Regions with low or no coverage, large deletions or "
         "duplications, repeat expansions and structural variants are not assessed unless stated.", 7.5, "I")

    if qc is not None:
        heading("Sample quality")
        pdf.set_font("Helvetica", "", 8)
        for measure, value, usual in qc.rows():
            pdf.set_font("Helvetica", "B", 8)
            pdf.cell(55, 4.5, latin(measure))
            pdf.set_font("Helvetica", "", 8)
            pdf.cell(40, 4.5, latin(value))
            pdf.set_text_color(100, 100, 100)
            pdf.multi_cell(width - 95, 4.5, latin(usual), new_x="LMARGIN", new_y="NEXT", align="L")
            pdf.set_text_color(0, 0, 0)
        for w in qc.warnings:
            pdf.set_text_color(160, 60, 0)
            para("Warning: " + w, 8)
            pdf.set_text_color(0, 0, 0)

    if known:
        heading("Known variants checked")
        _table(pdf, ["Variant", "Position", "Result", "Detail"], [36, 38, 28, width - 102],
               [[k.query + (f" ({k.gene_name})" if k.gene_name else ""), k.position, k.result, k.detail] for k in known])

    heading(f"Variants ({len(rows)})")
    if not rows:
        para("No variant passed the filters above.")
    else:
        counts = {c: sum(r.a.acmg_class.lower() == c.lower() for r in rows) for c in ACMG_CLASSES}
        if any(counts.values()):
            para("Automated ACMG classes: " + ", ".join(f"{c} {n}" for c, n in counts.items() if n), 8)
        data = []
        for r in rows:
            a = r.a
            name = (f"{a.hgvs_c} {a.hgvs_p}".strip() if a.hgvs_c else r.genomic)
            data.append([r.gene or "-", name, r.call.zygosity[:3], a.effect or "-", _af(a.gnomad_af),
                         short(a.clinvar) or "-", short(a.acmg_label) or "-", r.rating.level])
        _table(pdf, ["Gene", "Variant", "Zyg.", "Effect", "gnomAD", "ClinVar", "ACMG (auto)", "Call"],
               [18, 62, 9, 26, 16, 22, 22, width - 175], data, size=6.8)
        para("P pathogenic, LP likely pathogenic, VUS uncertain significance, LB likely benign, B benign; "
             "Zyg.: Het heterozygous, Hom homozygous, Hem hemizygous, Par partial call, No no call. Call: call quality (Good, Check, Poor).", 6.8)

        detailed = [r for r in rows if r.a.acmg_class in detail_classes or clinvar_plp(r.a)]
        reviewed = [r for r in rows if r.review]
        if reviewed:
            heading("Manual review")
            para("Reviewer opinions are separate from automated classifications.", 8)
            for r in reviewed:
                review = r.review
                pairs([("Variant", r.genomic), ("Reviewer", review["author"]), ("Reviewed", review["time"]),
                       ("Manual classification", review["classification"]), ("Evidence", review["evidence"]),
                       ("Notes", review["notes"]), ("Bookmarked", "Yes" if review["bookmarked"] else "No")])
        if detailed and layout["show_details"]:
            heading("Variant details")
            for r in detailed:
                a, v, c = r.a, r.variant, r.call
                if pdf.get_y() > pdf.h - 60:
                    pdf.add_page()
                pdf.set_font("Helvetica", "B", 9.5)
                pdf.multi_cell(width, 5, latin(f"{r.gene}  {r.name}"), new_x="LMARGIN", new_y="NEXT")
                ab = c.allele_fraction
                pairs([
                    ("Genome position", f"{info.build} chr{v.chrom}:{v.pos} {v.ref}>{v.alt}" + (f" ({v.id})" if v.id not in ('.', '') else "")),
                    ("Genotype", f"{c.zygosity} ({c.gt_text}); {c.dp if c.dp is not None else '?'} reads"
                                 + (f", {ab:.0%} with the variant" if ab is not None else "")
                                 + (f"; GQ {c.gq}" if c.gq is not None else "")),
                    ("Effect", f"{a.effect}" + (f", exon {a.exon}" if a.exon and not a.exon.startswith('intron') else (f", {a.exon}" if a.exon else ""))),
                    ("Population", f"gnomAD {_af(a.gnomad_af)}" + (f", {a.gnomad_hom} homozygotes" if a.gnomad_hom else "")),
                    ("ClinVar", f"{a.clinvar} ({a.clinvar_review})" if a.clinvar_review else a.clinvar_text),
                    ("Condition (ClinVar)", a.clinvar_disease[:300]),
                    ("ACMG (automated)", f"{a.acmg_label}; criteria {a.acmg_criteria}" if a.acmg_criteria else a.acmg_text),
                    ("Predictions", ", ".join(x for x in [f"REVEL {a.revel:.2f}" if a.revel is not None else "",
                                                          f"SpliceAI {a.spliceai:.2f}" if a.spliceai is not None else "",
                                                          f"AlphaMissense {a.alphamissense}" if a.alphamissense else ""] if x)),
                    ("Gene inheritance", a.inheritance),
                    ("Family", ", ".join(f"{k}: {cc.zygosity}" for k, cc in r.family.items())
                               + (f" - fits: {', '.join(r.inheritance)}" if r.inheritance else "")),
                    ("Call quality", r.rating.level + (": " + "; ".join(r.rating.notes) if r.rating.notes else "")),
                ])
                pdf.ln(2)

    heading("Notes")
    para("The ACMG classification shown is automated (GeneBe, genebe.net, intended for research purposes) and is a "
         "starting point for a qualified reviewer, not a final classification: segregation, de novo status, "
         "phenotype, functional and laboratory evidence must be added. Variants with call quality Check or Poor "
         "should be inspected in the reads and confirmed (for example by Sanger sequencing, see SangerScope) before "
         "reporting.", 7.5)
    t = info.thresholds
    para("Call quality rules" + ("" if t.is_default() else " (set by the laboratory)") + ": " + " ".join(t.describe()),
         7)
    pdf_signoff(pdf)
    pdf.ln(2)
    pdf.set_font("Helvetica", "I", 6.5)
    pdf.cell(0, 4, latin(COPYRIGHT), new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())


def _table(pdf, headers, widths, data, size=7.5):
    line = size * 0.55
    pdf.set_font("Helvetica", "B", size)
    pdf.set_fill_color(241, 243, 250)
    for h, w in zip(headers, widths):
        pdf.cell(w, line + 1.5, latin(h), border="B", fill=True)
    pdf.ln()
    pdf.set_font("Helvetica", "", size)
    for row in data:
        texts = [latin(x) for x in row]
        # height of the tallest cell
        heights = [len(pdf.multi_cell(w, line, t, dry_run=True, output="LINES", align="L")) for t, w in zip(texts, widths)]
        h = max(heights) * line
        if pdf.get_y() + h > pdf.h - 18:
            pdf.add_page()
        x, y = pdf.get_x(), pdf.get_y()
        for t, w in zip(texts, widths):
            pdf.set_xy(x, y)
            pdf.multi_cell(w, line, t, align="L")
            x += w
        pdf.set_xy(pdf.l_margin, y + h)
        pdf.set_draw_color(225, 225, 225)
        pdf.line(pdf.l_margin, pdf.get_y(), pdf.l_margin + sum(widths), pdf.get_y())
        pdf.set_draw_color(0, 0, 0)
    pdf.ln(1)


def info_from(vcf: VcfFile, sample: int, **kw) -> ReportInfo:
    return ReportInfo(sample=vcf.samples[sample] if vcf.samples else "", file_name=vcf.name, build=vcf.build, **kw)
