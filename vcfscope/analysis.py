"""One sample of a VCF, ready for review: the variant rows, their quality and filters.

A Row joins a variant with the chosen sample's genotype, its call quality, its
annotation, and (for a family) the genotypes of the relatives and the
inheritance patterns it fits. Filters never change the rows; they only choose
which are shown and reported, and the filters used are printed on the report.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .annotate import SPLICE, Annotation
from .quality import GOOD, POOR, Rating, Thresholds, rate
from .vcf import Call, Variant, VcfFile

ACMG_CLASSES = ["Pathogenic", "Likely pathogenic", "Uncertain significance", "Likely benign", "Benign"]
EFFECT_GROUPS = {
    "Protein-altering and splice": "protein-altering (nonsense, frameshift, splice site, start/stop, in-frame, "
                                   "missense) and splice region",
    "Protein-altering only": "protein-altering (nonsense, frameshift, splice site, start/stop, in-frame, missense)",
    "All": "",
}


@dataclass
class Row:
    variant: Variant
    call: Call
    rating: Rating
    family: dict = field(default_factory=dict)      # relative -> Call
    inheritance: list = field(default_factory=list)  # patterns the variant fits
    panel_genes: list = field(default_factory=list)
    review: dict = field(default_factory=dict)

    @property
    def a(self) -> Annotation:
        return self.variant.annotation if isinstance(self.variant.annotation, Annotation) else Annotation()

    @property
    def gene(self) -> str:
        return self.a.gene or (self.panel_genes[0] if self.panel_genes else "")

    @property
    def name(self) -> str:
        """The clinical name: transcript:c. (p.) when annotated, else the genomic position."""
        a = self.a
        if a.hgvs_c:
            tx = f"{a.transcript}:" if a.transcript else ""
            p = f" {a.hgvs_p}" if a.hgvs_p else ""
            return f"{tx}{a.hgvs_c}{p}"
        return self.genomic

    @property
    def genomic(self) -> str:
        v = self.variant
        return f"chr{v.chrom}:{v.pos} {v.ref}>{v.alt}"

    def to_dict(self, samples_family: list[str] | None = None) -> dict:
        v, c, a = self.variant, self.call, self.a
        row = {
            "gene": self.gene, "chrom": v.chrom, "pos": v.pos, "ref": v.ref, "alt": v.alt, "id": v.id,
            "transcript": a.transcript, "hgvs_c": a.hgvs_c, "hgvs_p": a.hgvs_p, "effect": a.effect,
            "impact": a.impact, "exon": a.exon, "zygosity": c.zygosity, "genotype": c.gt_text,
            "depth": c.dp, "alt_reads": c.alt_reads, "allele_fraction": _round(c.allele_fraction, 3),
            "genotype_quality": c.gq, "qual": v.qual, "filter": ";".join(v.filters),
            "call_quality": self.rating.level, "quality_notes": "; ".join(self.rating.notes),
            "gnomad_af": a.gnomad_af, "gnomad_hom": a.gnomad_hom, "clinvar": a.clinvar,
            "clinvar_review": a.clinvar_review, "acmg": a.acmg_label, "acmg_criteria": a.acmg_criteria,
            "inheritance_mode": a.inheritance, "revel": a.revel, "spliceai": a.spliceai,
            "alphamissense": a.alphamissense, "bayesdel": a.bayesdel, "phylop": a.phylop,
            "gnomad_max_af": a.gnomad_max_af, "gnomad_max_population": a.gnomad_max_pop, "dbsnp": a.dbsnp, "annotation_source": a.source or a.not_checked,
        }
        if self.review:
            row.update({f"review_{k}": value for k, value in self.review.items()})
        for rel, call in self.family.items():
            row[f"{rel}_genotype"] = f"{call.zygosity} ({call.gt_text})"
        if self.family:
            row["fits"] = ", ".join(self.inheritance)
        return row


def _round(x, n):
    return None if x is None else round(x, n)


def build_rows(vcf: VcfFile, sample: int, thresholds: Thresholds | None = None, panel=None) -> list[Row]:
    """Rows of the variants the sample carries (at least one copy of the ALT allele)."""
    rows = []
    for v in vcf.variants:
        call = v.calls[sample] if v.calls else Call()
        if v.calls and call.alt_copies == 0:
            continue
        r = Row(v, call, rate(v, call, thresholds))
        if panel is not None:
            r.panel_genes = panel.names_at(v.chrom, v.pos, v.end())
        rows.append(r)
    return rows


@dataclass
class Filters:
    pass_only: bool = True
    hide_poor: bool = False
    max_af: float | None = None              # e.g. 0.01 for rare variants
    effects: str = "All"                     # a key of EFFECT_GROUPS
    acmg: list = field(default_factory=list)  # classes to keep; empty = all
    clinvar_plp: bool = False                # keep only P/LP in ClinVar
    keep_clinvar_plp: bool = True            # ...and always keep ClinVar P/LP whatever the other filters say
    genes: list = field(default_factory=list)
    zygosity: list = field(default_factory=list)
    inheritance: list = field(default_factory=list)
    quality: list = field(default_factory=list)  # call quality levels to keep (Good, Check, Poor); empty = all
    search: str = ""
    bookmarked: bool = False

    def describe(self) -> list[str]:
        out = []
        if self.bookmarked:
            out.append("bookmarked variants only")
        if self.search:
            out.append(f"variant search: {self.search}")
        if self.pass_only:
            out.append("passed the caller's filters (FILTER = PASS)")
        if self.hide_poor:
            out.append("call quality Good or Check")
        if self.quality:
            out.append("call quality: " + ", ".join(self.quality))
        if self.max_af is not None:
            out.append(f"gnomAD allele frequency at most {self.max_af:.2%} (or absent)")
        if EFFECT_GROUPS.get(self.effects):
            out.append(EFFECT_GROUPS[self.effects])
        if self.acmg:
            out.append("automated ACMG class: " + ", ".join(self.acmg))
        if self.clinvar_plp:
            out.append("pathogenic or likely pathogenic in ClinVar")
        if self.genes:
            out.append("genes: " + ", ".join(self.genes[:30]) + (" …" if len(self.genes) > 30 else ""))
        if self.zygosity:
            out.append("zygosity: " + ", ".join(self.zygosity))
        if self.inheritance:
            out.append("fits: " + ", ".join(self.inheritance))
        if self.keep_clinvar_plp and (self.max_af is not None or self.effects != "All" or self.acmg):
            out.append("variants pathogenic or likely pathogenic in ClinVar are always kept")
        return out or ["none (all variants of the sample)"]


def clinvar_plp(a: Annotation) -> bool:
    text = a.clinvar.lower()
    return "pathogenic" in text and "conflicting" not in text and "benign" not in text


def keep(row: Row, f: Filters) -> bool:
    v, a = row.variant, row.a
    if f.bookmarked and not row.review.get("bookmarked"):
        return False
    if f.search:
        fields = (row.gene, row.genomic, v.key, v.id, a.dbsnp, a.transcript, a.hgvs_c, a.hgvs_p,
                  row.name, *row.panel_genes)
        query = f.search.casefold()
        if not any(query in str(field).casefold() for field in fields):
            return False
    if f.pass_only and not v.passed:
        return False
    if f.hide_poor and row.rating.level == POOR:
        return False
    if f.quality and row.rating.level not in f.quality:
        return False
    if f.genes:
        names = {g.upper() for g in ([a.gene] if a.gene else []) + row.panel_genes}
        if not names & {g.upper() for g in f.genes}:
            return False
    if f.zygosity and row.call.zygosity not in f.zygosity:
        return False
    if f.inheritance and not set(row.inheritance) & set(f.inheritance):
        return False
    if f.clinvar_plp and not clinvar_plp(a):
        return False
    rescued = f.keep_clinvar_plp and clinvar_plp(a)
    if f.max_af is not None and a.gnomad_af is not None and a.gnomad_af > f.max_af and not rescued:
        return False
    if f.effects != "All" and not rescued:
        wanted = a.protein_altering or (f.effects == "Protein-altering and splice" and a.consequence in SPLICE)
        if not wanted:
            return False
    if f.acmg and not rescued and not any(a.acmg_class.lower() == c.lower() for c in f.acmg):
        return False
    return True


def apply(rows: list[Row], f: Filters) -> list[Row]:
    return [r for r in rows if keep(r, f)]


PRESETS = {
    "All variants": Filters(pass_only=False),
    "Needs review": Filters(pass_only=False, quality=["Check", "Poor"]),
    "Reportable candidates": Filters(pass_only=True, max_af=0.01, effects="Protein-altering and splice"),
    "Pathogenic / likely pathogenic": Filters(pass_only=False, acmg=["Pathogenic", "Likely pathogenic"],
                                              keep_clinvar_plp=True),
    "Rare (gnomAD ≤ 1%)": Filters(pass_only=True, max_af=0.01),
}


def sort_key(row: Row):
    """Most relevant first: ACMG class, ClinVar, impact, then position; variants that were not checked come last."""
    a = row.a
    acmg_rank = next((i for i, c in enumerate(ACMG_CLASSES) if a.acmg_class.lower() == c.lower()), 9 if a.not_checked else 2.5)
    impact_rank = {"High": 0, "Moderate": 1, "Low": 2, "Modifier": 3}.get(a.impact, 4)
    chrom = row.variant.chrom
    chrom_rank = int(chrom) if chrom.isdigit() else {"X": 23, "Y": 24, "MT": 25}.get(chrom, 26)
    return (acmg_rank, 0 if clinvar_plp(a) else 1, impact_rank, chrom_rank, row.variant.pos)


def summary_counts(rows: list[Row]) -> dict:
    a_counts = {c: 0 for c in ACMG_CLASSES}
    for r in rows:
        for c in ACMG_CLASSES:
            if r.a.acmg_class.lower() == c.lower():
                a_counts[c] += 1
    return {
        "variants": len(rows),
        "classified": sum(a_counts.values()),
        "clinvar_records": sum(bool(r.a.clinvar) for r in rows),
        "good": sum(r.rating.level == GOOD for r in rows),
        "poor": sum(r.rating.level == POOR for r in rows),
        "clinvar_plp": sum(clinvar_plp(r.a) for r in rows),
        **{f"acmg_{k}": v for k, v in a_counts.items()},
    }
