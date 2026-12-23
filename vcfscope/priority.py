"""Choose which variants of a large file are annotated, so that the user has nothing to set up.

An exome holds up to 100,000 variants, and most are intronic or common in the population. GeneBe accepts a
limited number per day, so the variants that can matter are sent first: those pathogenic in ClinVar, then those
in coding sequence or a splice region that are not common. The map used for this (vcfscope/data, made by
tools/make_priority_data.py) is part of the program: nothing is downloaded and nothing leaves the computer.
It decides only the order; it never classifies a variant.
"""

from __future__ import annotations

import gzip
from bisect import bisect_right
from collections import defaultdict
from pathlib import Path

from .annotate import SPLICE

DATA = Path(__file__).resolve().parent / "data"
CLINVAR, CODING, COMMON, OTHER = range(4)


def data_path(build: str) -> Path:
    return DATA / f"priority_{build}.txt.gz"


def _hit(starts: list[int], ends: list[int], first: int, last: int) -> bool:
    i = bisect_right(starts, last) - 1      # the intervals are merged and sorted
    return i >= 0 and ends[i] >= first


def _altering_in_file(v) -> bool:
    a = v.annotation
    return bool(a is not None and (a.protein_altering or a.consequence in SPLICE))


def assess(variants, build: str) -> tuple[list[int], list[str]] | None:
    """The tier of each variant and the gene it lies in; None when there is no map for the build."""
    path = data_path(build)
    if not path.is_file():
        return None
    variants = list(variants)
    tiers, genes = [OTHER] * len(variants), [""] * len(variants)
    by_chrom = defaultdict(list)
    for i, v in enumerate(variants):
        by_chrom[v.chrom].append(i)

    def finish(chrom, spans, coding, found):
        spans.sort()
        active, at = [], 0
        for i in sorted(by_chrom.get(chrom, ()), key=lambda i: variants[i].pos):
            v = variants[i]
            first, last = v.pos, max(v.pos, v.end())
            while at < len(spans) and spans[at][0] <= last:
                active.append(spans[at])
                at += 1
            active = [s for s in active if s[1] >= first]
            here = [s for s in active if s[0] <= last]
            if here:    # a protein-coding gene before a non-coding one, then the smaller (nested) gene
                genes[i] = min(here, key=lambda s: (not s[2], s[1] - s[0]))[3]
            flag = found.get((v.pos, v.ref, v.alt))
            if flag == "P":
                tiers[i] = CLINVAR
            elif flag == "F":
                tiers[i] = COMMON
            elif chrom == "MT" or _hit(*coding, first, last) or _altering_in_file(v):
                tiers[i] = CODING

    chrom, spans, coding, found, wanted = "", [], ([], []), {}, set()
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            kind, _, rest = line.rstrip("\n").partition("\t")
            if kind == ">":
                finish(chrom, spans, coding, found)
                chrom, spans, coding, found = rest, [], ([], []), {}
                wanted = {str(variants[i].pos) for i in by_chrom.get(chrom, ())}
            elif not wanted or kind == "#":
                continue
            elif kind in "PF":
                pos, ref, alt = rest.split("\t")
                if pos in wanted:
                    found[int(pos), ref, alt] = kind
            elif kind == "G":
                a, b, protein, name = rest.split("\t")
                spans.append((int(a), int(b), protein == "1", name))
            else:
                a, b = rest.split("\t")
                coding[0].append(int(a))
                coding[1].append(int(b))
    finish(chrom, spans, coding, found)
    return tiers, genes
