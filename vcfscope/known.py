"""Genotype of known variants (a familial variant, a variant to confirm from another test).

Each variant is given as a genome position ("17-7674220-C-T", "chr17:7674220 C>T",
"17:g.7674220C>T"), as an rs number present in the ID column, or in transcript
notation ("NM_000546.6:c.743G>A"), which is placed on the genome with NCBI
Variation Services (only the variant name is sent).

The answer is stated explicitly:
- Heterozygous / Homozygous / Hemizygous: the variant is called.
- Not present: a gVCF reference block covers the position with enough reads
  (or the sample has an explicit reference genotype in a multi-sample VCF).
- Not called: the position is absent from a plain VCF. A plain VCF lists only
  variants, so this does NOT prove the variant is absent: the position may not
  have been sequenced. Use a gVCF, or the reads (BAM), to confirm.
- Check: the variant is called but did not pass the filters, has Poor call
  quality, or the reference base given differs from the file.
"""

from __future__ import annotations

import functools
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

from .quality import POOR, Thresholds, rate
from .vcf import VcfFile, norm_chrom

VARIATION = "https://api.ncbi.nlm.nih.gov/variation/v0/"
MIN_REF_DP = 15
_GRCH38 = {1: 11, 2: 12, 3: 12, 4: 12, 5: 10, 6: 12, 7: 14, 8: 11, 9: 12, 10: 11, 11: 10, 12: 12, 13: 11, 14: 9,
           15: 10, 16: 10, 17: 11, 18: 10, 19: 10, 20: 11, 21: 9, 22: 11, 23: 11, 24: 10}
_GRCH37 = {1: 10, 2: 11, 3: 11, 4: 11, 5: 9, 6: 11, 7: 13, 8: 10, 9: 11, 10: 10, 11: 9, 12: 11, 13: 10, 14: 8,
           15: 9, 16: 9, 17: 10, 18: 9, 19: 9, 20: 10, 21: 8, 22: 10, 23: 10, 24: 9}

_POSITION = [
    re.compile(r"^(?:chr)?([0-9XYM]{1,2}|MT)[-:_](\d+)[-:_ ]([ACGTN]+)[-:_ >/]+([ACGTN]+)$", re.I),
    re.compile(r"^(?:chr)?([0-9XYM]{1,2}|MT):g\.(\d+)([ACGTN])>([ACGTN])$", re.I),
]


@dataclass
class KnownCall:
    query: str
    position: str = ""
    result: str = ""
    detail: str = ""
    gene_name: str = ""


def parse_position(text: str) -> tuple[str, int, str, str] | None:
    t = text.strip().replace(",", "")
    for pattern in _POSITION:
        m = pattern.match(t)
        if m:
            return norm_chrom(m.group(1)), int(m.group(2)), m.group(3).upper(), m.group(4).upper()
    return None


@functools.lru_cache(maxsize=512)
def hgvs_to_position(hgvs: str, build: str) -> tuple[str, int, str, str]:
    """A transcript-level name such as NM_000546.6:c.743G>A placed on GRCh37/GRCh38 (VCF style)."""
    def get(path):
        req = urllib.request.Request(VARIATION + path, headers={"User-Agent": "vcfscope"})
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.load(r)
        except urllib.error.HTTPError as ex:
            raise ValueError("NCBI did not recognise this variant name") from ex
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as ex:
            raise ValueError("NCBI could not be reached") from ex

    q = lambda s: urllib.parse.quote(s, safe="")
    spdis = get(f"hgvs/{q(hgvs)}/contextuals").get("data", {}).get("spdis", [])
    if not spdis:
        raise ValueError("NCBI did not recognise this variant name")
    s = spdis[0]
    spdi = f"{s['seq_id']}:{s['position']}:{s['deleted_sequence']}:{s['inserted_sequence']}"
    versions = _GRCH37 if build == "GRCh37" else _GRCH38
    for e in get(f"spdi/{q(spdi)}/all_equivalent_contextual").get("data", {}).get("spdis", []):
        acc = str(e.get("seq_id", ""))
        if not acc.startswith("NC_0000"):
            continue
        number, version = (int(x) for x in acc[3:].split("."))
        if versions.get(number) != version:
            continue
        genomic = f"{acc}:{e['position']}:{e['deleted_sequence']}:{e['inserted_sequence']}"
        vcf = get(f"spdi/{q(genomic)}/vcf_fields").get("data", {})
        chrom = {23: "X", 24: "Y"}.get(number, str(number))
        return chrom, int(vcf["pos"]), vcf["ref"].upper(), vcf["alt"].upper()
    raise ValueError(f"NCBI could not place this variant on {build}")


def needs_ncbi(queries: list[str]) -> bool:
    """Transcript names require external mapping. Coordinates and rs IDs are checked locally."""
    return any(":c." in q or ":n." in q for q in queries)


def targets(queries: list[str], build: str):
    """(regions, ids) to keep while reading a large file, so that every known variant can be checked even
    outside the gene panel: positions given or placed by NCBI, and rs numbers."""
    from .regions import Region, RegionSet

    spots, ids = [], set()
    for q in [x.strip() for x in queries if x.strip()]:
        if q.lower().startswith("rs"):
            ids.add(q.lower())
            continue
        target = parse_position(q)
        if target is None and needs_ncbi([q]):
            try:
                target = hgvs_to_position(q, build or "GRCh38")
            except ValueError:
                continue
        if target is not None:
            chrom, pos, ref, _ = target
            spots.append(Region(chrom, pos, pos + max(len(ref), 1) - 1, q))
    return RegionSet(spots, "known variants"), ids


def genotype(vcf: VcfFile, sample: int, queries: list[str], thresholds: Thresholds | None = None) -> list[KnownCall]:
    out = []
    by_pos = {}
    for v in vcf.variants:
        by_pos.setdefault((v.chrom, v.pos), []).append(v)
    for q in [x.strip() for x in queries if x.strip()]:
        kc = KnownCall(q)
        target = None
        if q.lower().startswith("rs"):
            hits = [v for v in vcf.variants if q.lower() in v.id.lower().split(";")]
            if not hits:
                kc.result, kc.detail = "Not called", ("this rs number is not in the ID column; rs numbers are only "
                                                      "there if the file was annotated with dbSNP")
                out.append(kc)
                continue
            target = (hits[0].chrom, hits[0].pos, hits[0].ref, hits[0].alt)
        else:
            target = parse_position(q)
            if target is None and needs_ncbi([q]):
                try:
                    target = hgvs_to_position(q, vcf.build or "GRCh38")
                except ValueError as ex:
                    kc.result, kc.detail = "Not checked", str(ex)
                    out.append(kc)
                    continue
            if target is None:
                kc.result, kc.detail = "Not checked", ("not understood; write it as 17-7674220-C-T, "
                                                       "NM_000546.6:c.743G>A or an rs number")
                out.append(kc)
                continue
        chrom, pos, ref, alt = target
        kc.position = f"chr{chrom}:{pos} {ref}>{alt}"
        candidates = by_pos.get((chrom, pos), [])
        hit = next((v for v in candidates if v.ref == ref and v.alt == alt), None)
        if hit is not None:
            call = hit.calls[sample] if hit.calls else None
            if call is None:
                kc.result, kc.detail = "Present (no genotype)", "the file has no sample columns"
            elif call.zygosity == "Partial call":
                kc.result, kc.detail = "Check", f"incomplete genotype ({call.gt_text}), zygosity unknown"
            elif call.alt_copies > 0:
                r = rate(hit, call, thresholds)
                kc.result = call.zygosity
                ab = call.allele_fraction
                kc.detail = f"{call.dp if call.dp is not None else '?'} reads" + (f", {ab:.0%} with the variant" if ab is not None else "")
                if not hit.passed or r.level == POOR:
                    kc.result = f"Check ({call.zygosity.lower()})"
                    kc.detail += "; " + "; ".join(r.notes)
            elif call.zygosity == "Reference":
                if call.dp is None:
                    kc.result, kc.detail = "Check", "reference genotype with unknown read depth"
                elif call.dp < MIN_REF_DP:
                    kc.result, kc.detail = "Check", f"reference genotype but only {call.dp} reads"
                else:
                    kc.result, kc.detail = "Not present", f"reference genotype ({call.dp if call.dp is not None else '?'} reads)"
            else:
                kc.result, kc.detail = "Not called", f"no genotype for this sample at this position ({call.gt_text})"
            if hit.annotation is not None and getattr(hit.annotation, "hgvs_c", ""):
                kc.gene_name = f"{hit.annotation.gene} {hit.annotation.hgvs_c}"
            out.append(kc)
            continue
        if candidates and len(ref) == 1 and any(len(v.ref) == 1 and v.ref != ref for v in candidates):
            kc.result, kc.detail = "Check", f"the file has reference base {candidates[0].ref} at this position, not {ref}"
            out.append(kc)
            continue
        other = [v for v in candidates if v.calls and v.calls[sample].alt_copies > 0]
        if other:
            kc.result = "Check"
            kc.detail = "another variant is called at this position: " + ", ".join(f"{v.ref}>{v.alt}" for v in other)
            out.append(kc)
            continue
        block = vcf.reference_call(sample, chrom, pos)
        if block is not None:
            if block.end < pos + len(ref) - 1:
                kc.result, kc.detail = "Check", "reference block does not cover the full variant"
            elif block.dp is None:
                kc.result, kc.detail = "Check", "reference block with unknown read depth"
            elif block.dp < MIN_REF_DP:
                kc.result, kc.detail = "Check", f"reference only, but with {block.dp} reads (gVCF block)"
            else:
                kc.result, kc.detail = "Not present", (f"reference only, {block.dp if block.dp is not None else '?'} "
                                                       "reads (gVCF reference block)")
        else:
            kc.result = "Not called"
            kc.detail = ("not in the file; a plain VCF lists only variants, so this does not prove the variant is "
                         "absent (the position may not have been read) — confirm with a gVCF or the reads")
        out.append(kc)
    return out
