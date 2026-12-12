"""Call quality of each variant, and quality-control figures for a whole sample.

Each variant gets a rating, as SangerScope gives each Sanger call a signal
quality: Good (report as it is), Check (look at the reads, for example in IGV,
before reporting) or Poor (confirm with another method, such as Sanger
sequencing, before reporting). The rating uses the caller's FILTER, the read
depth, the genotype quality, the variant quality and the share of reads that
carry the variant (allele balance). It is a guide, not a validated cut-off,
and it does not remove any variant.

The sample figures (Ti/Tv, heterozygous/homozygous ratio, depth, sex check)
are compared with the ranges usually seen in human exomes and genomes; values
outside them point to contamination, a sample swap or a technical problem.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from statistics import median

from .vcf import Call, Variant, VcfFile, iter_sample

GOOD, CHECK, POOR = "Good", "Check", "Poor"
ORDER = {GOOD: 0, CHECK: 1, POOR: 2}

# pseudo-autosomal regions of chromosome X, which behave as autosomes in males
PAR = {"GRCh38": [(10001, 2781479), (155701383, 156030895)], "GRCh37": [(60001, 2699520), (154931044, 155260560)]}


@dataclass
class Thresholds:
    min_dp_poor: int = 8
    min_dp_check: int = 15
    min_gq_poor: int = 20
    min_gq_check: int = 30
    min_qual_check: float = 30.0
    het_ab_low_poor: float = 0.15
    het_ab_low: float = 0.25
    het_ab_high: float = 0.75
    hom_ab_low: float = 0.85


@dataclass
class Rating:
    level: str = GOOD
    notes: list = field(default_factory=list)

    def worsen(self, level: str, note: str) -> None:
        if ORDER[level] > ORDER[self.level]:
            self.level = level
        self.notes.append(note)


def rate(variant: Variant, call: Call, t: Thresholds | None = None) -> Rating:
    t = t or Thresholds()
    r = Rating()
    if not variant.passed:
        r.worsen(POOR, f"did not pass the caller's filter ({';'.join(variant.filters)})")
    if call.dp is not None:
        if call.dp < t.min_dp_poor:
            r.worsen(POOR, f"read depth {call.dp} < {t.min_dp_poor}")
        elif call.dp < t.min_dp_check:
            r.worsen(CHECK, f"read depth {call.dp} < {t.min_dp_check}")
    if call.gq is not None:
        if call.gq < t.min_gq_poor:
            r.worsen(POOR, f"genotype quality {call.gq} < {t.min_gq_poor}")
        elif call.gq < t.min_gq_check:
            r.worsen(CHECK, f"genotype quality {call.gq} < {t.min_gq_check}")
    if variant.qual is not None and variant.qual < t.min_qual_check:
        r.worsen(CHECK, f"variant quality (QUAL) {variant.qual:g} < {t.min_qual_check:g}")
    ab = call.allele_fraction
    zyg = call.zygosity
    if ab is not None:
        if zyg == "Heterozygous":
            if ab < t.het_ab_low_poor:
                r.worsen(POOR, f"only {ab:.0%} of reads carry the variant: possible artefact or low-level mosaicism")
            elif ab < t.het_ab_low or ab > t.het_ab_high:
                r.worsen(CHECK, f"{ab:.0%} of reads carry the variant (expected about 50% for a heterozygote)")
        elif zyg in ("Homozygous", "Hemizygous") and ab < t.hom_ab_low:
            r.worsen(CHECK, f"{ab:.0%} of reads carry the variant (expected nearly 100% for a homozygote): "
                            "possibly heterozygous")
    if variant.multiallelic:
        r.notes.append("several alternative alleles at this position")
    return r


# ----------------------------------------------------------------------------- sample QC


@dataclass
class SampleQC:
    sample: str
    variants: int = 0
    snvs: int = 0
    indels: int = 0
    other: int = 0
    passed: int = 0
    het: int = 0
    hom: int = 0
    transitions: int = 0
    transversions: int = 0
    no_calls: int = 0
    median_dp: float | None = None
    median_gq: float | None = None
    good: int = 0
    check: int = 0
    poor: int = 0
    x_het: int = 0
    x_hom: int = 0
    y_variants: int = 0
    sex: str = "Unknown"
    sex_reason: str = ""
    warnings: list = field(default_factory=list)

    @property
    def titv(self) -> float | None:
        return self.transitions / self.transversions if self.transversions else None

    @property
    def het_hom(self) -> float | None:
        return self.het / self.hom if self.hom else None

    @property
    def pass_rate(self) -> float | None:
        return self.passed / self.variants if self.variants else None

    def rows(self) -> list[tuple[str, str, str]]:
        """(measure, value, usual range) for display and reports."""
        def f(x, fmt):
            return "-" if x is None else format(x, fmt)
        return [
            ("Variants", f"{self.variants:,}", ""),
            ("SNVs / indels / other", f"{self.snvs:,} / {self.indels:,} / {self.other:,}", ""),
            ("Passed the caller's filters", f(self.pass_rate, ".1%"), ""),
            ("Ti/Tv (SNVs)", f(self.titv, ".2f"), "about 2.0-2.1 genome; 2.8-3.3 exome coding regions"),
            ("Heterozygous / homozygous", f(self.het_hom, ".2f"), "about 1.3-2.0 (lower with consanguinity)"),
            ("Median read depth", f(self.median_dp, ".0f"), "panel/exome usually > 50; genome about 30"),
            ("Median genotype quality", f(self.median_gq, ".0f"), "usually > 60"),
            ("Call quality Good / Check / Poor", f"{self.good:,} / {self.check:,} / {self.poor:,}", ""),
            ("Sex from chromosome X", self.sex, self.sex_reason),
        ]


def sample_qc(vcf: VcfFile, sample: int, thresholds: Thresholds | None = None) -> SampleQC:
    name = vcf.samples[sample] if vcf.samples else "(no sample column)"
    q = SampleQC(name)
    dps, gqs = [], []
    par = PAR.get(vcf.build, PAR["GRCh38"])
    for v, call in iter_sample(vcf, sample, include_reference=True):
        if v.calls and not call.called and call.alt_copies == 0:
            q.no_calls += 1
            continue
        if v.calls and call.alt_copies == 0:
            continue
        q.variants += 1
        q.passed += v.passed
        if v.is_snv:
            q.snvs += 1
            if v.is_transition:
                q.transitions += 1
            else:
                q.transversions += 1
        elif v.kind in ("Insertion", "Deletion", "Delins"):
            q.indels += 1
        else:
            q.other += 1
        zyg = call.zygosity
        if zyg == "Heterozygous":
            q.het += 1
        elif zyg in ("Homozygous", "Hemizygous"):
            q.hom += 1
        if call.dp is not None:
            dps.append(call.dp)
        if call.gq is not None:
            gqs.append(call.gq)
        level = rate(v, call, thresholds).level
        q.good += level == GOOD
        q.check += level == CHECK
        q.poor += level == POOR
        if v.chrom == "X" and v.passed and not any(a <= v.pos <= b for a, b in par):
            if zyg == "Heterozygous":
                q.x_het += 1
            elif zyg in ("Homozygous", "Hemizygous"):
                q.x_hom += 1
        if v.chrom == "Y" and v.passed and not any(a <= v.pos <= b for a, b in par):
            q.y_variants += 1
    q.median_dp = median(dps) if dps else None
    q.median_gq = median(gqs) if gqs else None
    _sex(q)
    _warnings(q)
    return q


def _sex(q: SampleQC) -> None:
    x = q.x_het + q.x_hom
    if x < 20:
        q.sex, q.sex_reason = "Unknown", f"too few variants on chromosome X ({x}) to tell"
        return
    share = q.x_het / x
    reason = f"{share:.0%} of {x} chromosome X variants (outside the pseudo-autosomal regions) are heterozygous"
    if share < 0.15:
        q.sex, q.sex_reason = "Male (likely)", reason
    elif share > 0.35:
        q.sex, q.sex_reason = "Female (likely)", reason
    else:
        q.sex, q.sex_reason = "Unclear", reason + "; check for contamination or a sex chromosome anomaly"


def _warnings(q: SampleQC) -> None:
    if q.titv is not None and q.snvs >= 500 and not 1.8 <= q.titv <= 3.5:
        q.warnings.append(f"Ti/Tv of {q.titv:.2f} is outside the usual range (1.8-3.5): many SNVs may be artefacts.")
    if q.het_hom is not None and q.variants >= 500:
        if q.het_hom > 3.0:
            q.warnings.append(f"Heterozygous/homozygous ratio of {q.het_hom:.2f} is high: possible contamination "
                              "with DNA of another person.")
        elif q.het_hom < 1.0:
            q.warnings.append(f"Heterozygous/homozygous ratio of {q.het_hom:.2f} is low: consanguinity, loss of "
                              "heterozygosity or a calling problem.")
    if q.pass_rate is not None and q.variants >= 50 and q.pass_rate < 0.7:
        q.warnings.append(f"Only {q.pass_rate:.0%} of the variants passed the caller's filters.")
    if q.median_dp is not None and q.median_dp < 15:
        q.warnings.append(f"Median read depth of {q.median_dp:.0f} is low: heterozygous variants may be missed.")
    if q.variants and q.poor / q.variants > 0.3:
        q.warnings.append(f"{q.poor / q.variants:.0%} of the variants have Poor call quality.")
