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
from collections import Counter

from .vcf import Call, Variant, VcfFile, read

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
    strand_bias: float = 0.1          # fewer than 10% of the variant reads on one strand
    min_strand_reads: int = 10

    def describe(self) -> list[str]:
        """The rules in words, for the page and the reports."""
        return [
            f"Poor: did not pass the caller's filters; read depth below {self.min_dp_poor}; genotype quality below "
            f"{self.min_gq_poor}; or under {self.het_ab_low_poor:.0%} of the reads carry a heterozygous variant.",
            f"Check: incomplete genotype or partial allele depths; read depth below {self.min_dp_check}; "
            f"genotype quality below {self.min_gq_check}; QUAL below "
            f"{self.min_qual_check:g}; a heterozygous variant in under {self.het_ab_low:.0%} or over "
            f"{self.het_ab_high:.0%} of the reads; a homozygous variant in under {self.hom_ab_low:.0%} of the reads; "
            f"or strand bias (under {self.strand_bias:.0%} of at least {self.min_strand_reads} variant reads on one "
            "strand while the reference reads come from both).",
            "Good: none of these.",
        ]

    def is_default(self) -> bool:
        return self == Thresholds()


FIELDS = {  # name: (label, kind) for the lab settings page
    "min_dp_poor": ("Poor below this read depth", int),
    "min_dp_check": ("Check below this read depth", int),
    "min_gq_poor": ("Poor below this genotype quality", int),
    "min_gq_check": ("Check below this genotype quality", int),
    "min_qual_check": ("Check below this QUAL", float),
    "het_ab_low_poor": ("Poor: heterozygous, share of variant reads below", float),
    "het_ab_low": ("Check: heterozygous, share of variant reads below", float),
    "het_ab_high": ("Check: heterozygous, share of variant reads above", float),
    "hom_ab_low": ("Check: homozygous, share of variant reads below", float),
    "strand_bias": ("Check: share of variant reads on one strand below", float),
    "min_strand_reads": ("Strand bias checked from this many variant reads", int),
}

_active: Thresholds | None = None


def lab_thresholds() -> Thresholds:
    """The laboratory's thresholds from the lab settings (the defaults where none are set); read once."""
    global _active
    if _active is None:
        from .labsettings import load as load_settings

        stored = load_settings().get("quality") or {}
        values = {}
        for name, (_, kind) in FIELDS.items():
            try:
                if name in stored:
                    values[name] = kind(stored[name])
            except (TypeError, ValueError):
                pass
        _active = Thresholds(**values)
    return _active


def reset_lab_thresholds() -> None:
    """Read the thresholds again (after the lab settings changed)."""
    global _active
    _active = None


@dataclass
class Rating:
    level: str = GOOD
    notes: list = field(default_factory=list)

    def worsen(self, level: str, note: str) -> None:
        if ORDER[level] > ORDER[self.level]:
            self.level = level
        self.notes.append(note)


def rate(variant: Variant, call: Call, t: Thresholds | None = None) -> Rating:
    t = t or lab_thresholds()
    r = Rating()
    if not call.called:
        r.worsen(CHECK, f"incomplete genotype ({call.gt_text})")
    if (call.ref_reads is None) != (call.alt_reads is None):
        r.worsen(CHECK, "incomplete allele depths")
    if not variant.passed:
        r.worsen(POOR, f"did not pass the caller's filter ({';'.join(variant.filters)})")
    if call.dp is not None:
        if call.dp < t.min_dp_poor:
            r.worsen(POOR, f"read depth {call.dp} < {t.min_dp_poor}")
        elif call.dp < t.min_dp_check:
            r.worsen(CHECK, f"read depth {call.dp} < {t.min_dp_check}")
    if call.gq is not None:
        if call.gq < t.min_gq_poor:
            r.worsen(POOR, f"genotype quality {call.gq} < {t.min_gq_poor}" + (" (from PL)" if call.gq_from_pl else ""))
        elif call.gq < t.min_gq_check:
            r.worsen(CHECK, f"genotype quality {call.gq} < {t.min_gq_check}" + (" (from PL)" if call.gq_from_pl else ""))
    if call.strands is not None:
        ref_f, ref_r, alt_f, alt_r = call.strands
        alt, ref = alt_f + alt_r, ref_f + ref_r
        # variant reads on one strand only, while the reference reads come from both: a typical artefact
        if alt and alt >= t.min_strand_reads and min(alt_f, alt_r) / alt < t.strand_bias and \
                (not ref or ref < t.min_strand_reads or min(ref_f, ref_r) / ref >= 0.2):
            r.worsen(CHECK, f"strand bias: variant reads {alt_f} forward and {alt_r} reverse; confirm, for example "
                            "by Sanger sequencing")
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
    x_good: bool = False         # x_het and x_hom count the good-quality calls only
    x_het: int = 0
    x_hom: int = 0
    y_variants: int = 0
    sex: str = "Unknown"
    sex_reason: str = ""
    warnings: list = field(default_factory=list)
    depth_counts: dict = field(default_factory=dict)    # read depth -> number of variants
    ab_histogram: list = field(default_factory=list)     # heterozygous calls per 0.025 of variant reads
    per_chromosome: dict = field(default_factory=dict)  # passing variants per chromosome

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


AB_BINS = 40  # histogram of the share of variant reads of heterozygous calls, 0-1 in steps of 0.025


def _median(counts: Counter) -> float | None:
    """Median of values given as {value: how many times}."""
    total = sum(counts.values())
    if not total:
        return None
    k1, k2 = (total - 1) // 2, total // 2
    low = high = None
    seen = 0
    for value in sorted(counts):
        seen += counts[value]
        if low is None and seen > k1:
            low = value
        if seen > k2:
            high = value
            break
    return (low + high) / 2


class QCAccumulator:
    """Sample QC counted one variant at a time, so that it can be filled while a large file is read
    (even when only a gene panel's variants are kept in memory)."""

    def __init__(self, n_samples: int | None = None, thresholds: Thresholds | None = None):
        self.thresholds = thresholds
        self.n = 0
        if n_samples is not None:
            self._size(n_samples)

    def _size(self, n_samples: int) -> None:
        """Lists per sample, made when the number of samples is known (at the latest, the first variant)."""
        self.n = max(n_samples, 1)
        self.q = [SampleQC("") for _ in range(self.n)]
        self.dp = [Counter() for _ in range(self.n)]
        self.gq = [Counter() for _ in range(self.n)]
        self.ab = [[0] * AB_BINS for _ in range(self.n)]
        self.chroms = [Counter() for _ in range(self.n)]
        # chromosome X/Y counts for both builds; the build is chosen at the end
        self.xy = [{b: [0, 0, 0] for b in PAR} for _ in range(self.n)]
        self.xy_good = [{b: [0, 0, 0] for b in PAR} for _ in range(self.n)]     # the "Good" calls only

    def add(self, v: Variant) -> None:
        if not self.n:
            self._size(len(v.calls))
        calls = v.calls or [Call()]
        on_xy = v.chrom in ("X", "Y")
        for i, call in enumerate(calls[: self.n]):
            q = self.q[i]
            if v.calls and call.alt_copies == 0:
                if not call.called:
                    q.no_calls += 1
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
                self.dp[i][call.dp] += 1
            if call.gq is not None:
                self.gq[i][call.gq] += 1
            level = rate(v, call, self.thresholds).level
            q.good += level == GOOD
            q.check += level == CHECK
            q.poor += level == POOR
            if v.passed:
                self.chroms[i][v.chrom] += 1
                ab = call.allele_fraction
                if zyg == "Heterozygous" and ab is not None:
                    self.ab[i][min(int(ab * AB_BINS), AB_BINS - 1)] += 1
                if on_xy and call.called:
                    for build, regions in PAR.items():
                        if any(a <= v.pos <= b for a, b in regions):
                            continue
                        column = (2 if v.chrom == "Y" else 0 if zyg == "Heterozygous"
                                  else 1 if zyg in ("Homozygous", "Hemizygous") else None)
                        if column is not None:
                            self.xy[i][build][column] += 1
                            if level == GOOD:
                                self.xy_good[i][build][column] += 1

    def result(self, i: int, name: str, build: str) -> SampleQC:
        if not self.n:
            self._size(1)
        q = self.q[i]
        q.sample = name
        q.median_dp = _median(self.dp[i])
        q.median_gq = _median(self.gq[i])
        # weak calls (some callers keep many) look heterozygous in a male, so the good ones decide when there are enough
        par = build if build in PAR else "GRCh38"
        good = self.xy_good[i][par]
        q.x_good = good[0] + good[1] >= 20
        q.x_het, q.x_hom, q.y_variants = good if q.x_good else self.xy[i][par]
        q.depth_counts = dict(self.dp[i])
        q.ab_histogram = list(self.ab[i])
        q.per_chromosome = dict(self.chroms[i])
        q.sex, q.sex_reason, q.warnings = "Unknown", "", []
        _sex(q)
        _warnings(q)
        return q


def sample_qc(vcf: VcfFile, sample: int, thresholds: Thresholds | None = None) -> SampleQC:
    """QC of one sample: the figures counted while the file was read, if any, else counted now."""
    name = vcf.samples[sample] if vcf.samples else "(no sample column)"
    if getattr(vcf, "qc", None) is not None and thresholds is None:
        return vcf.qc.result(sample, name, vcf.build)
    acc = QCAccumulator(len(vcf.samples), thresholds)
    for v in vcf.variants:
        acc.add(v)
    return acc.result(sample, name, vcf.build)


def _sex(q: SampleQC) -> None:
    x = q.x_het + q.x_hom
    if x < 20:
        q.sex, q.sex_reason = "Unknown", f"too few variants on chromosome X ({x}) to tell"
        return
    share = q.x_het / x
    reason = f"{share:.0%} of {x:,} {'good-quality ' if q.x_good else ''}chromosome X variants (outside the pseudo-autosomal regions) are heterozygous"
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
    if q.variants >= 20 and q.poor / q.variants > 0.3:
        q.warnings.append(f"{q.poor / q.variants:.0%} of the variants have Poor call quality.")


def load(data, name: str = "", keep=None, keep_ids: set | None = None, progress=None,
         thresholds: Thresholds | None = None, **options) -> VcfFile:
    """Read a VCF in one pass: the variants inside `keep` (all when None) are kept, and the sample QC is
    counted over every variant of the file. A whole genome restricted to a gene panel needs little memory.
    `options` are those of vcf.read (samples, keep_blocks, max_kept, max_blocks, stop_when_full)."""
    acc = QCAccumulator(None, thresholds)
    v = read(data, name, keep=keep, keep_ids=keep_ids, on_variant=acc.add, progress=progress, **options)
    if not acc.n:
        acc._size(len(v.samples))
    v.qc = acc
    return v


def scan(data, name: str = "", progress=None) -> VcfFile:
    """Header, counts and sample QC of a file, keeping no variant in memory (for very large files)."""
    return load(data, name, keep=lambda chrom, start, end: False, progress=progress)
