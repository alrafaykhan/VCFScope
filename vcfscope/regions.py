"""Gene panels and BED regions: which part of the genome a report covers.

A gene panel is a list of gene symbols. The position of each gene (whole gene,
from the first to the last base of any transcript, plus a margin for splice
sites and promoter variants) on GRCh38 or GRCh37 is read once from NCBI Gene
and kept in the VCFScope folder of the user, so it works offline afterwards.
Only the gene symbols are sent to NCBI. A BED file can be given instead.
"""

from __future__ import annotations

import bisect
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

from .labsettings import home_dir
from .vcf import norm_chrom

EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
ASSEMBLY = {"GRCh38": "GCF_000001405.", "GRCh37": "GCF_000001405.25"}
DEFAULT_MARGIN = 50
_CHROMOSOMES = {f"NC_{i:06d}": str(i) for i in range(1, 23)} | {"NC_000023": "X", "NC_000024": "Y", "NC_012920": "MT"}


class RegionError(Exception):
    """A gene or region could not be found; the message is meant for the user."""


@dataclass
class Region:
    chrom: str
    start: int   # 1-based, inclusive
    end: int
    name: str = ""


@dataclass
class RegionSet:
    """Regions indexed for fast lookup."""

    regions: list = field(default_factory=list)
    label: str = ""
    missing: list = field(default_factory=list)   # genes that could not be placed
    _index: dict = field(default_factory=dict)

    def __post_init__(self):
        self.build_index()

    def build_index(self) -> None:
        self._index = {}
        for r in sorted(self.regions, key=lambda r: (r.chrom, r.start)):
            starts, ends, names = self._index.setdefault(r.chrom, ([], [], []))
            starts.append(r.start)
            ends.append(r.end)
            names.append(r.name)
        # running maximum of the ends, so overlapping regions are found
        for chrom, (starts, ends, names) in self._index.items():
            best = 0
            for i, e in enumerate(ends):
                best = max(best, e)
                ends[i] = best
        self._raw = {c: [(r.start, r.end, r.name) for r in sorted(self.regions, key=lambda r: r.start)
                         if r.chrom == c] for c in self._index}

    def contains(self, chrom: str, start: int, end: int | None = None) -> bool:
        return bool(self.names_at(chrom, start, end, first_only=True))

    def names_at(self, chrom: str, start: int, end: int | None = None, first_only: bool = False) -> list[str]:
        end = end or start
        chrom = norm_chrom(chrom)
        if chrom not in self._index:
            return []
        starts, maxends, _ = self._index[chrom]
        i = bisect.bisect_right(starts, end) - 1
        out = []
        raw = self._raw[chrom]
        while i >= 0 and maxends[i] >= start:
            s, e, name = raw[i]
            if s <= end and e >= start:
                out.append(name)
                if first_only:
                    return out
            i -= 1
        return out

    def __len__(self) -> int:
        return len(self.regions)

    def total_bases(self) -> int:
        return sum(r.end - r.start + 1 for r in self.regions)


def parse_bed(text: str, label: str = "BED file") -> RegionSet:
    regions = []
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.startswith(("#", "track", "browser")):
            continue
        parts = re.split(r"\s+", line.strip())
        if len(parts) < 3:
            raise RegionError(f"line {n} of the BED file has fewer than 3 columns")
        try:
            start, end = int(parts[1]) + 1, int(parts[2])  # BED is 0-based, half-open
        except ValueError as ex:
            raise RegionError(f"line {n} of the BED file: start and end must be numbers") from ex
        regions.append(Region(norm_chrom(parts[0]), start, end, parts[3] if len(parts) > 3 else ""))
    if not regions:
        raise RegionError("the BED file contains no regions")
    return RegionSet(regions, label)


def parse_gene_list(text: str) -> list[str]:
    genes = [g.strip().upper() for g in re.split(r"[\s,;]+", text) if g.strip()]
    return list(dict.fromkeys(g for g in genes if re.fullmatch(r"[A-Z0-9][A-Z0-9\-\.@_]*", g)))


# ----------------------------------------------------------------------------- NCBI Gene


def _cache_path():
    return home_dir() / "gene_positions.json"


def _load_cache() -> dict:
    try:
        return json.loads(_cache_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save_cache(cache: dict) -> None:
    try:
        _cache_path().parent.mkdir(parents=True, exist_ok=True)
        _cache_path().write_text(json.dumps(cache), encoding="utf-8")
    except OSError:
        pass


def _eutils(tool: str, **params) -> dict:
    params = {**params, "retmode": "json", "tool": "vcfscope"}
    url = EUTILS + tool + "?" + urllib.parse.urlencode(params)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "vcfscope"}), timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as ex:
            if ex.code == 429 and attempt < 2:
                time.sleep(1.0 + attempt)
                continue
            raise RegionError("NCBI Gene could not be read") from ex
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as ex:
            if attempt < 2:
                time.sleep(1.0)
                continue
            raise RegionError("NCBI (eutils.ncbi.nlm.nih.gov) could not be reached") from ex
    raise RegionError("NCBI Gene could not be read")


def _positions_from_summary(doc: dict) -> dict:
    """{"GRCh38": [chrom, start, end], "GRCh37": [...]} from an NCBI Gene summary."""
    out = {}
    for build, prefix in ASSEMBLY.items():
        for loc in doc.get("locationhist", []):
            acc = str(loc.get("assemblyaccver", ""))
            if not acc.startswith(prefix) or (build == "GRCh38" and acc == ASSEMBLY["GRCh37"]):
                continue
            chrom = _CHROMOSOMES.get(str(loc.get("chraccver", "")).split(".")[0])
            if chrom is None:
                continue
            a, b = int(loc["chrstart"]) + 1, int(loc["chrstop"]) + 1  # NCBI gives 0-based positions
            out[build] = [chrom, min(a, b), max(a, b)]
            break
    if "GRCh38" not in out:
        for info in doc.get("genomicinfo", []):
            chrom = _CHROMOSOMES.get(str(info.get("chraccver", "")).split(".")[0])
            if chrom:
                a, b = int(info["chrstart"]) + 1, int(info["chrstop"]) + 1
                out["GRCh38"] = [chrom, min(a, b), max(a, b)]
                break
    return out


def gene_positions(genes: list[str], build: str) -> tuple[dict, list[str]]:
    """({gene: (chrom, start, end)}, genes not found) on the given build; uses and fills the cache."""
    cache = _load_cache()
    found, missing = {}, []
    todo = [g for g in genes if build not in cache.get(g, {})]
    for gene in todo:
        term = f"{gene}[sym] AND 9606[taxid] AND alive[prop]"
        ids = _eutils("esearch.fcgi", db="gene", term=term).get("esearchresult", {}).get("idlist", [])
        if not ids:
            ids = _eutils("esearch.fcgi", db="gene", term=f"{gene}[All Names] AND 9606[taxid] AND alive[prop]") \
                .get("esearchresult", {}).get("idlist", [])[:1]
        if not ids:
            cache.setdefault(gene, {})
            continue
        result = _eutils("esummary.fcgi", db="gene", id=",".join(ids[:3])).get("result", {})
        docs = [result[i] for i in result.get("uids", []) if i in result]
        doc = next((d for d in docs if str(d.get("name", "")).upper() == gene), docs[0] if docs else {})
        cache[gene] = {**cache.get(gene, {}), **_positions_from_summary(doc)}
        time.sleep(0.12)  # NCBI allows 3 requests per second without a key
    if todo:
        _save_cache(cache)
    for gene in genes:
        pos = cache.get(gene, {}).get(build)
        if pos:
            found[gene] = tuple(pos)
        else:
            missing.append(gene)
    return found, missing


def gene_panel(genes: list[str], build: str, margin: int = DEFAULT_MARGIN, label: str = "") -> RegionSet:
    if build not in ASSEMBLY:
        raise RegionError("choose the genome build (GRCh37 or GRCh38) before using a gene panel")
    found, missing = gene_positions(genes, build)
    regions = [Region(c, max(1, s - margin), e + margin, g) for g, (c, s, e) in found.items()]
    rs = RegionSet(regions, label or f"{len(found)} gene(s)")
    rs.missing = missing
    return rs
