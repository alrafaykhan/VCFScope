"""Gene, HGVS, population frequency, ClinVar and automated ACMG classification for each variant.

Two sources:
- Annotations already in the file, written by Ensembl VEP (INFO/CSQ) or snpEff
  (INFO/ANN): gene, transcript, HGVS names, consequence. These stay on this
  computer.
- GeneBe (genebe.net), asked on request: gene, MANE Select transcript, HGVS
  names, consequence, gnomAD v4 frequencies, ClinVar, REVEL, SpliceAI,
  AlphaMissense and an automated ACMG/AMP classification with its criteria.
  Only the positions of the variants (chromosome, position, ref, alt) are sent.
  GeneBe states that it is intended only for research purposes; its
  classification is a starting point for a qualified reviewer, not a final one.
  The public service limits how many variants an anonymous user may send per
  day; an account can be given with the GENEBE_USER and GENEBE_API_KEY
  environment variables.
"""

from __future__ import annotations

import base64
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field, replace
from itertools import zip_longest

from .vcf import Variant, VcfFile

GENEBE_API = "https://api.genebe.net/cloud/api-public/v1/variants"
BATCH = 1000
CHROMOSOMES = {str(i) for i in range(1, 23)} | {"X", "Y", "MT"}
WHOLE_FILE = 10_000       # up to this many variants, every one is annotated
DEFAULT_LIMIT = 50_000    # above it, the ones worth annotating, up to this many (see priority.py)

# Sequence Ontology terms, most severe first (Ensembl's order)
SO_ORDER = [
    "transcript_ablation", "splice_acceptor_variant", "splice_donor_variant", "stop_gained", "frameshift_variant",
    "stop_lost", "start_lost", "transcript_amplification", "feature_elongation", "feature_truncation",
    "inframe_insertion", "inframe_deletion", "missense_variant", "protein_altering_variant",
    "splice_donor_5th_base_variant", "splice_region_variant", "splice_donor_region_variant",
    "splice_polypyrimidine_tract_variant", "incomplete_terminal_codon_variant", "start_retained_variant",
    "stop_retained_variant", "synonymous_variant", "coding_sequence_variant", "mature_miRNA_variant",
    "5_prime_UTR_variant", "3_prime_UTR_variant", "non_coding_transcript_exon_variant", "intron_variant",
    "NMD_transcript_variant", "non_coding_transcript_variant", "coding_transcript_variant", "upstream_gene_variant",
    "downstream_gene_variant", "TFBS_ablation", "TFBS_amplification", "TF_binding_site_variant",
    "regulatory_region_ablation", "regulatory_region_amplification", "regulatory_region_variant",
    "intergenic_variant", "sequence_variant",
]
RANK = {term: i for i, term in enumerate(SO_ORDER)}
HIGH = set(SO_ORDER[:9])
PROTEIN_ALTERING = HIGH | {"inframe_insertion", "inframe_deletion", "missense_variant", "protein_altering_variant"}
SPLICE = {"splice_region_variant", "splice_donor_5th_base_variant", "splice_donor_region_variant",
          "splice_polypyrimidine_tract_variant"}

PLAIN = {
    "splice_acceptor_variant": "splice site (acceptor)", "splice_donor_variant": "splice site (donor)",
    "stop_gained": "nonsense", "frameshift_variant": "frameshift", "stop_lost": "stop lost",
    "start_lost": "start lost", "inframe_insertion": "in-frame insertion", "inframe_deletion": "in-frame deletion",
    "missense_variant": "missense", "protein_altering_variant": "protein altering",
    "splice_region_variant": "splice region", "splice_donor_5th_base_variant": "splice region (donor +5)",
    "splice_donor_region_variant": "splice region (donor)", "splice_polypyrimidine_tract_variant": "splice region",
    "synonymous_variant": "synonymous", "stop_retained_variant": "synonymous (stop retained)",
    "start_retained_variant": "synonymous (start retained)", "5_prime_UTR_variant": "5' UTR",
    "3_prime_UTR_variant": "3' UTR", "intron_variant": "intronic",
    "non_coding_transcript_exon_variant": "non-coding exon", "upstream_gene_variant": "upstream",
    "downstream_gene_variant": "downstream", "intergenic_variant": "intergenic",
    "coding_sequence_variant": "coding",
}


class AnnotationError(Exception):
    """The annotation service could not be used; the message is meant for the user."""


class LimitReached(AnnotationError):
    """GeneBe's daily limit: asking again does not help."""


@dataclass
class Annotation:
    source: str = ""
    gene: str = ""
    transcript: str = ""
    mane: bool = False
    hgvs_c: str = ""
    hgvs_p: str = ""
    consequence: str = ""           # most severe SO term
    exon: str = ""                  # "7/11" or "intron 3/10"
    dbsnp: str = ""
    gnomad_af: float | None = None
    gnomad_hom: int | None = None
    clinvar: str = ""
    clinvar_review: str = ""
    clinvar_disease: str = ""
    acmg_class: str = ""
    acmg_score: int | None = None
    acmg_criteria: str = ""
    inheritance: str = ""
    revel: float | None = None
    spliceai: float | None = None
    alphamissense: str = ""
    bayesdel: float | None = None       # BayesDel without allele frequency
    phylop: float | None = None         # conservation in 100 vertebrates
    gnomad_max_af: float | None = None  # highest frequency in any one gnomAD population
    gnomad_max_pop: str = ""
    url: str = ""
    not_checked: str = ""           # why GeneBe has no answer for this variant, shown in place of an empty cell

    @property
    def acmg_text(self) -> str:
        return self.acmg_label or self.not_checked or ("No result" if self.source == "GeneBe" else "Not checked")

    @property
    def clinvar_text(self) -> str:
        return self.clinvar or ("No record" if self.source == "GeneBe" else self.not_checked or "Not checked")

    @property
    def effect(self) -> str:
        return PLAIN.get(self.consequence, self.consequence.replace("_variant", "").replace("_", " "))

    @property
    def protein_altering(self) -> bool:
        return self.consequence in PROTEIN_ALTERING

    @property
    def impact(self) -> str:
        c = self.consequence
        if c in HIGH:
            return "High"
        if c in PROTEIN_ALTERING:
            return "Moderate"
        if c in SPLICE or c in ("synonymous_variant", "stop_retained_variant", "start_retained_variant"):
            return "Low"
        return "Modifier" if c else ""

    @property
    def acmg_label(self) -> str:
        if not self.acmg_class:
            return ""
        return f"{self.acmg_class} ({self.acmg_score})" if self.acmg_score is not None else self.acmg_class

    def to_dict(self) -> dict:
        return asdict(self)


def most_severe(terms) -> str:
    terms = [t for t in terms if t]
    return min(terms, key=lambda t: RANK.get(t, len(SO_ORDER))) if terms else ""


# ----------------------------------------------------------------------------- annotations in the file


def _vep_allele(variant: Variant) -> str:
    """The allele as VEP writes it in CSQ: without the shared first base, "-" when nothing is left."""
    ref, alt = variant.ref, variant.alt
    if len(ref) != len(alt) and ref[0] == alt[0]:
        return alt[1:] or "-"
    return alt


def from_file(vcf: VcfFile) -> int:
    """Attach annotations written by VEP or snpEff; returns how many variants got one."""
    if not (vcf.csq_fields or vcf.ann_fields):
        return 0
    n = 0
    for v in vcf.variants:
        a = None
        if vcf.csq_fields and "CSQ" in v.info:
            a = _from_csq(v, vcf.csq_fields)
        if a is None and vcf.ann_fields and "ANN" in v.info:
            a = _from_ann(v, vcf.ann_fields)
        if a is not None:
            v.annotation = a
            n += 1
    return n


def _from_csq(v: Variant, names: list) -> Annotation | None:
    entries = [dict(zip(names, e.split("|"))) for e in str(v.info["CSQ"]).split(",")]
    allele = _vep_allele(v)
    mine = [e for e in entries if e.get("Allele") in (allele, v.alt)] or entries
    if not mine:
        return None

    def score(e):
        terms = e.get("Consequence", "").split("&")
        return (0 if e.get("MANE_SELECT") or e.get("MANE") else 1, 0 if e.get("CANONICAL") == "YES" else 1,
                RANK.get(most_severe(terms), 99))

    e = min(mine, key=score)
    a = Annotation(source="VEP (in file)", gene=e.get("SYMBOL", ""), transcript=e.get("Feature", ""),
                   mane=bool(e.get("MANE_SELECT") or e.get("MANE")),
                   hgvs_c=e.get("HGVSc", "").split(":")[-1], hgvs_p=urllib.parse.unquote(e.get("HGVSp", "").split(":")[-1]),
                   consequence=most_severe(e.get("Consequence", "").split("&")))
    if e.get("EXON"):
        a.exon = e["EXON"]
    elif e.get("INTRON"):
        a.exon = "intron " + e["INTRON"]
    ids = [x for x in e.get("Existing_variation", "").split("&") if x.startswith("rs")]
    a.dbsnp = ids[0] if ids else ""
    for key in ("gnomADe_AF", "gnomAD_AF", "gnomADg_AF", "MAX_AF", "AF"):
        try:
            a.gnomad_af = float(e[key])
            break
        except (KeyError, ValueError):
            continue
    a.clinvar = e.get("CLIN_SIG", "").replace("_", " ").replace("&", ", ")
    try:
        a.revel = float(e["REVEL"]) if e.get("REVEL") else None
    except ValueError:
        pass
    return a


def _from_ann(v: Variant, names: list) -> Annotation | None:
    entries = [e.split("|") for e in str(v.info["ANN"]).split(",")]
    mine = [e for e in entries if e and e[0] == v.alt] or entries
    if not mine or len(mine[0]) < 11:
        return None

    def score(e):
        return RANK.get(most_severe(e[1].split("&")), 99)

    e = min(mine, key=score)
    a = Annotation(source="snpEff (in file)", gene=e[3], transcript=e[6], hgvs_c=e[9], hgvs_p=e[10],
                   consequence=most_severe(e[1].split("&")))
    if e[8]:
        a.exon = e[8] if "exon" in e[1] or "intron" not in e[1] else "intron " + e[8]
    return a


# ----------------------------------------------------------------------------- GeneBe


def _genebe_chrom(chrom: str) -> str:
    return "M" if chrom == "MT" else chrom


def _post(url: str, body: bytes, timeout: int = 120) -> dict:
    headers = {"Content-Type": "application/json", "User-Agent": "vcfscope"}
    user, key = os.environ.get("GENEBE_USER"), os.environ.get("GENEBE_API_KEY")
    if user and key:
        headers["Authorization"] = "Basic " + base64.b64encode(f"{user}:{key}".encode()).decode()
    request = urllib.request.Request(url, data=body, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.load(response)
    except urllib.error.HTTPError as ex:
        if ex.code == 429:
            raise LimitReached("GeneBe's daily limit for anonymous use is reached; try again tomorrow or set "
                               "GENEBE_USER and GENEBE_API_KEY (a free account at genebe.net)") from ex
        raise AnnotationError(f"GeneBe answered with an error ({ex.code})") from ex
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as ex:
        raise AnnotationError("GeneBe (api.genebe.net) could not be reached") from ex


def _ask(url: str, body: bytes) -> dict:
    """One request; a passing failure is tried twice more, so that it does not end a long annotation."""
    for wait in (2, 5):
        try:
            return _post(url, body)
        except LimitReached:
            raise
        except AnnotationError:
            time.sleep(wait)
    return _post(url, body)


POPULATIONS = {"afr": "African", "ami": "Amish", "amr": "Admixed American", "asj": "Ashkenazi Jewish",
               "eas": "East Asian", "fin": "Finnish", "mid": "Middle Eastern", "nfe": "European (non-Finnish)",
               "sas": "South Asian"}


def genebe_page(build: str, v: Variant) -> str:
    return f"https://genebe.net/variant/{'hg19' if build == 'GRCh37' else 'hg38'}/chr{v.chrom}-{v.pos}-{v.ref}-{v.alt}"


def from_genebe_row(row: dict, build: str, v: Variant) -> Annotation:
    consequences = row.get("consequences") or []

    def score(c):
        tx = str(c.get("transcript", ""))
        return (0 if c.get("mane_select") else 1, 0 if tx.startswith("NM_") else 1,
                0 if c.get("protein_coding") else 1, RANK.get(most_severe(c.get("consequences") or []), 99))

    chosen = min(consequences, key=score) if consequences else {}
    a = Annotation(source="GeneBe", url=genebe_page(build, v))
    a.gene = chosen.get("gene_symbol") or row.get("gene_symbol") or ""
    a.transcript = chosen.get("transcript") or row.get("transcript") or ""
    a.mane = bool(chosen.get("mane_select"))
    a.hgvs_c = chosen.get("hgvs_c") or ""
    a.hgvs_p = chosen.get("hgvs_p") or ""
    a.consequence = most_severe(chosen.get("consequences") or [row.get("effect") or ""])
    if chosen.get("exon_rank"):
        a.exon = f"{chosen['exon_rank']}/{chosen.get('exon_count') or '?'}"
    elif chosen.get("intron_rank"):
        a.exon = f"intron {chosen['intron_rank']}/{(chosen.get('exon_count') or 1) - 1}"
    a.dbsnp = row.get("dbsnp") or ""
    a.gnomad_af = row.get("frequency_reference_population")
    if a.gnomad_af is None and (row.get("gnomad_exomes_af") is not None or row.get("gnomad_genomes_af") is not None):
        a.gnomad_af = max(row.get("gnomad_exomes_af") or 0, row.get("gnomad_genomes_af") or 0)
    if a.gnomad_af is None:
        a.gnomad_af = 0.0  # GeneBe answers null for variants absent from gnomAD
    a.gnomad_hom = row.get("hom_count_reference_population")
    clinvar = str(row.get("clinvar_classification") or "").replace("_", " ")
    a.clinvar = clinvar[:1].upper() + clinvar[1:]
    a.clinvar_review = row.get("clinvar_review_status") or ""
    a.clinvar_disease = (row.get("clinvar_disease") or "").strip(" ,")
    by_gene = row.get("acmg_by_gene") or []
    entry = next((e for e in by_gene if str(e.get("transcript", "")).split(".")[0] == a.transcript.split(".")[0]), None)
    entry = entry or next((e for e in by_gene if e.get("gene_symbol") == a.gene), None)
    if entry:
        a.acmg_class = str(entry.get("verdict") or "").replace("_", " ").capitalize()
        a.acmg_score = entry.get("score")
        a.acmg_criteria = ", ".join(entry.get("criteria") or [])
        a.inheritance = entry.get("inheritance_mode") or ""
        a.hgvs_c = a.hgvs_c or entry.get("hgvs_c") or ""
        a.hgvs_p = a.hgvs_p or entry.get("hgvs_p") or ""
    elif row.get("acmg_classification"):
        a.acmg_class = str(row["acmg_classification"]).replace("_", " ").capitalize()
        a.acmg_score = row.get("acmg_score")
        a.acmg_criteria = str(row.get("acmg_criteria") or "").replace(",", ", ")
    a.revel = row.get("revel_score")
    a.spliceai = row.get("spliceai_max_score")
    a.alphamissense = row.get("alphamissense_prediction") or ""
    a.bayesdel, a.phylop = row.get("bayesdelnoaf_score"), row.get("phylop100way_score")
    a.gnomad_max_af = row.get("gnomad_grpmax_joint_af")
    a.gnomad_max_pop = POPULATIONS.get(row.get("gnomad_grpmax_joint") or "", row.get("gnomad_grpmax_joint") or "")
    return a


NON_CODING, STOPPED, NO_ANSWER = "Not checked (non-coding)", "Not checked (GeneBe stopped)", "No GeneBe result"
# GRCh37 has some rare or wrong bases that GRCh38 corrected: a "variant" there is the normal base.
SAME_AS_38 = "Normal base in GRCh38"


def _mark(v: Variant, reason: str, gene: str = "") -> None:
    old = v.annotation if isinstance(v.annotation, Annotation) else Annotation()
    v.annotation = replace(old, not_checked=reason, gene=old.gene or gene)   # a copy: the loaded file stays as it is


def unchecked(variants: list[Variant]) -> list[Variant]:
    """The variants GeneBe was not asked about."""
    return [v for v in variants if v.chrom in CHROMOSOMES and not (
        isinstance(v.annotation, Annotation) and (v.annotation.source == "GeneBe" or v.annotation.not_checked in (NO_ANSWER, SAME_AS_38)))]


def _most_relevant(todo: list[Variant], build: str, limit: int) -> tuple[list[Variant], str]:
    """For a large file: the variants to send, most important first, and a sentence for the user about the others."""
    from . import priority

    assessed = priority.assess(todo, build)
    if assessed is None:
        return todo[:limit], (f"Only the first {limit:,} of {len(todo):,} variants were annotated; use a gene panel "
                              "to annotate the genes of interest.")
    tiers, genes = assessed
    wanted = sorted((i for i, t in enumerate(tiers) if t <= priority.COMMON), key=lambda i: (tiers[i], i))
    send = wanted[:limit]
    sent = set(send)
    for i, v in enumerate(todo):
        if i not in sent:
            _mark(v, NON_CODING if tiers[i] > priority.COMMON else "Not checked (above the limit)", genes[i])
    if len(wanted) > limit:
        message = (f"Large file: {len(send):,} of the {len(wanted):,} coding, splice-region and ClinVar pathogenic "
                   f"variants were annotated, rare ones first; {len(wanted) - limit:,} were NOT. Use a gene panel to "
                   "annotate them.")
    else:
        message = (f"Large file: of {len(todo):,} variants, all {len(send):,} that are coding, splice-region or "
                   "pathogenic in ClinVar were annotated.")
    return [todo[i] for i in send], (
        message + " The others (intronic, UTR or intergenic) are marked \"Not checked\": they were not looked up, "
        "which does not mean benign.")


def genebe(variants: list[Variant], build: str, limit: int = DEFAULT_LIMIT, progress=None,
           everything: bool = False) -> str:
    """Annotate variants with GeneBe (keeps an annotation from the file when GeneBe has none).

    Returns "" or a message for the user (for example when a file above `limit` was annotated in part).
    With `everything`, no variant is left out, whatever the size of the file.
    """
    if build not in ("GRCh37", "GRCh38"):
        raise AnnotationError("the genome build (GRCh37 or GRCh38) must be known to annotate")
    genome = "hg19" if build == "GRCh37" else "hg38"
    todo = unchecked(variants)
    message = ""
    if len(todo) > min(limit, WHOLE_FILE) and not everything:
        todo, message = _most_relevant(todo, build, limit)
    done = 0
    for start in range(0, len(todo), BATCH):
        batch = todo[start : start + BATCH]
        body = json.dumps([{"chr": _genebe_chrom(v.chrom), "pos": v.pos, "ref": v.ref, "alt": v.alt}
                           for v in batch]).encode()
        try:
            answer = _ask(f"{GENEBE_API}?genome={genome}", body)
        except AnnotationError:
            for v in todo[start:]:
                _mark(v, STOPPED)
            raise
        rows = answer.get("variants", []) if isinstance(answer, dict) else []
        for v, row in zip_longest(batch, rows[:len(batch)]):
            if not row:
                _mark(v, NO_ANSWER)
                continue
            # GeneBe quietly corrects a wrong reference base; such answers are not about this variant
            if str(row.get("ref", "")).upper() != v.ref or str(row.get("alt", "")).upper() != v.alt:
                corrected = build == "GRCh37" and str(row.get("ref", "")).upper() == v.alt
                _mark(v, SAME_AS_38 if corrected else NO_ANSWER)
                continue
            new = from_genebe_row(row, build, v)
            old = v.annotation
            if isinstance(old, Annotation) and old.source and not new.gene:
                _mark(v, NO_ANSWER)
                continue
            v.annotation = new
        done += len(batch)
        if progress:
            progress(done, len(todo))
    return message
