"""Family (trio) analysis: which inheritance patterns each variant of the proband fits.

Needs a VCF in which the proband and the parents were called together (joint
calling), so that a parent's reference genotype (0/0) is written explicitly.
A parent without a genotype at a position ("./." or not in the file) cannot be
used to exclude a pattern, and the pattern is then marked "possible".

Patterns
- De novo: proband heterozygous, both parents homozygous for the reference with
  enough reads (a missed parental allele looks like a de novo variant).
- Homozygous recessive: proband homozygous, both parents heterozygous.
- Compound heterozygous (candidate): at least two heterozygous variants of the
  proband in one gene, one from each parent. Only candidate variants are
  paired: passing the caller's filters, gnomAD frequency at most 1% (or not
  known), not classified benign or likely benign, and protein-altering or in a
  splice region when annotated. Pathogenic or likely pathogenic variants (ClinVar
  or automated ACMG) are always paired, as common carrier alleles exist.
- X-linked: chromosome X outside the pseudo-autosomal regions; proband
  hemizygous/homozygous, mother heterozygous, father without the variant.
- Inherited from mother / father: present in that parent only (dominant with
  incomplete penetrance or a carrier state).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from .analysis import Row, clinvar_plp
from .annotate import NON_CODING, SAME_AS_38, SPLICE
from .quality import PAR
from .vcf import Call, VcfFile

DE_NOVO = "De novo"
DE_NOVO_POSSIBLE = "De novo (possible)"
HOM_RECESSIVE = "Homozygous recessive"
COMPOUND_HET = "Compound heterozygous"
X_LINKED = "X-linked"
FROM_MOTHER = "Inherited from mother"
FROM_FATHER = "Inherited from father"
FROM_BOTH = "Both parents carry it"
PATTERNS = [DE_NOVO, DE_NOVO_POSSIBLE, HOM_RECESSIVE, COMPOUND_HET, X_LINKED, FROM_MOTHER, FROM_FATHER, FROM_BOTH]
MIN_PARENT_DP = 10
COMPOUND_MAX_AF = 0.01


@dataclass
class Trio:
    proband: int
    mother: int | None = None
    father: int | None = None

    def relatives(self, vcf: VcfFile) -> dict[str, int]:
        out = {}
        if self.mother is not None:
            out["mother"] = self.mother
        if self.father is not None:
            out["father"] = self.father
        return out


def _has(call: Call | None) -> bool | None:
    """True if the parent carries the ALT, False if confidently reference, None if unknown."""
    if call is None or not call.called:
        return None
    if call.alt_copies > 0:
        return True
    if call.zygosity == "Reference":
        return False
    return None


def _confident_ref(call: Call | None) -> bool:
    return _has(call) is False and call.dp is not None and call.dp >= MIN_PARENT_DP


def annotate(rows: list[Row], vcf: VcfFile, trio: Trio) -> None:
    """Fill row.family and row.inheritance for every row of the proband."""
    par = PAR.get(vcf.build, PAR["GRCh38"])
    relatives = trio.relatives(vcf)
    for r in rows:
        v = r.variant
        r.family = {rel: v.calls[i] for rel, i in relatives.items()}
        r.inheritance = []
        if not r.call.called:
            continue
        mom, dad = r.family.get("mother"), r.family.get("father")
        m, d = _has(mom), _has(dad)
        zyg = r.call.zygosity
        on_x = v.chrom == "X" and not any(a <= v.pos <= b for a, b in par)
        could_be_new = zyg == "Heterozygous" or (on_x and zyg in ("Hemizygous", "Homozygous"))
        if could_be_new and mom is not None and dad is not None and not m and not d:
            if _confident_ref(mom) and _confident_ref(dad):
                r.inheritance.append(DE_NOVO)
            else:  # a parent without a genotype, or reference with few reads
                r.inheritance.append(DE_NOVO_POSSIBLE)
        if zyg == "Homozygous" and not on_x and m and d and mom.zygosity == "Heterozygous" \
                and dad.zygosity == "Heterozygous":
            r.inheritance.append(HOM_RECESSIVE)
        if on_x and zyg in ("Hemizygous", "Homozygous") and m and mom.zygosity == "Heterozygous" and d is not True:
            r.inheritance.append(X_LINKED)
        if m and d is False:
            r.inheritance.append(FROM_MOTHER)
        elif d and m is False:
            r.inheritance.append(FROM_FATHER)
        elif m and d and HOM_RECESSIVE not in r.inheritance:
            r.inheritance.append(FROM_BOTH)
    _compound_het(rows)


def _candidate(r: Row) -> bool:
    a = r.a
    if not (r.call.zygosity == "Heterozygous" and r.variant.passed and r.gene):
        return False
    if clinvar_plp(a) or a.acmg_class.lower() in ("pathogenic", "likely pathogenic"):
        return True  # known disease alleles can be common carrier variants (e.g. CFTR p.Phe508del)
    if a.gnomad_af is not None and a.gnomad_af > COMPOUND_MAX_AF:
        return False
    if "benign" in a.acmg_class.lower() or a.not_checked in (NON_CODING, SAME_AS_38):
        return False
    if a.consequence and not (a.protein_altering or a.consequence in SPLICE):
        return False
    return True


def _compound_het(rows: list[Row]) -> None:
    by_gene = defaultdict(list)
    for r in rows:
        if _candidate(r):
            by_gene[r.gene].append(r)
    for gene, group in by_gene.items():
        maternal = [r for r in group if FROM_MOTHER in r.inheritance]
        paternal = [r for r in group if FROM_FATHER in r.inheritance]
        unknown = [r for r in group if DE_NOVO in r.inheritance or DE_NOVO_POSSIBLE in r.inheritance]
        if maternal and paternal:
            for r in maternal + paternal:
                r.inheritance.append(COMPOUND_HET)
        elif unknown and (maternal or paternal) or len(unknown) >= 2:
            for r in maternal + paternal + unknown:
                r.inheritance.append(COMPOUND_HET + " (possible)")


def guess_trio(vcf: VcfFile) -> Trio | None:
    """Proband, mother and father from the sample names (words such as mother/mom/mat, father/dad/pat)."""
    if len(vcf.samples) < 2:
        return None
    mother = father = None
    for i, s in enumerate(vcf.samples):
        low = s.lower()
        if mother is None and any(w in low for w in ("mother", "mom", "mum", "_mat", "-mat", "_m_", "maternal")):
            mother = i
        elif father is None and any(w in low for w in ("father", "dad", "_pat", "-pat", "_f_", "paternal")):
            father = i
    others = [i for i in range(len(vcf.samples)) if i not in (mother, father)]
    return Trio(others[0] if others else 0, mother, father)


def parse_ped(text: str, vcf: VcfFile) -> Trio | None:
    """Trio from a PED file: family, individual, father, mother, sex, phenotype; the affected child is the proband."""
    names = {s: i for i, s in enumerate(vcf.samples)}
    best = None
    for line in text.splitlines():
        parts = line.split()
        if len(parts) < 6 or line.startswith("#"):
            continue
        _, ind, dad, mom, _, pheno = parts[:6]
        if ind in names and (dad in names or mom in names):
            trio = Trio(names[ind], names.get(mom), names.get(dad))
            if pheno == "2" or best is None:
                best = trio
    return best
