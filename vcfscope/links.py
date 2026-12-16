"""Links from a variant to outside databases (opened by the reviewer; nothing is sent by VCFScope)."""

from __future__ import annotations

import urllib.parse

from .vcf import Variant


def _hg(build: str) -> str:
    return "hg19" if build == "GRCh37" else "hg38"


def links(v: Variant, build: str, gene: str = "", hgvs_c: str = "", transcript: str = "") -> dict[str, str]:
    """{label: url} for the variant on the given build."""
    hg = _hg(build)
    spec = f"{v.chrom}-{v.pos}-{v.ref}-{v.alt}"
    out = {
        "gnomAD": f"https://gnomad.broadinstitute.org/variant/{spec}?dataset="
                  + ("gnomad_r2_1" if build == "GRCh37" else "gnomad_r4"),
        "GeneBe": f"https://genebe.net/variant/{hg}/chr{spec}",
        "Franklin": f"https://franklin.genoox.com/clinical-db/variant/snp/chr{spec}"
                    + ("" if build == "GRCh37" else "-hg38"),
        "VarSome": f"https://varsome.com/variant/{hg}/chr{v.chrom}-{v.pos}-{v.ref}-{v.alt}",
        "UCSC": f"https://genome.ucsc.edu/cgi-bin/hgTracks?db={hg}&position=chr{v.chrom}:{max(1, v.pos - 25)}-{v.pos + 25}",
    }
    if transcript and hgvs_c:
        term = f"{transcript}:{hgvs_c}"
    elif v.id.startswith("rs"):
        term = v.id.split(";")[0]
    else:
        term = f"{v.chrom}[chr] AND {v.pos}[chrpos{'37' if build == 'GRCh37' else ''}]"
    out["ClinVar"] = "https://www.ncbi.nlm.nih.gov/clinvar/?term=" + urllib.parse.quote(term)
    if v.id.startswith("rs"):
        out["dbSNP"] = "https://www.ncbi.nlm.nih.gov/snp/" + v.id.split(";")[0]
    if gene:
        out["OMIM (gene)"] = "https://www.omim.org/search?search=" + urllib.parse.quote(gene)
    literature = " ".join(filter(None, (gene, hgvs_c or (v.id.split(";")[0] if v.id.startswith("rs") else ""))))
    if not literature:
        literature = f"chr{v.chrom}:{v.pos} {v.ref}>{v.alt} {build}"
    out["PubMed"] = "https://pubmed.ncbi.nlm.nih.gov/?term=" + urllib.parse.quote(literature, safe="")
    return out
