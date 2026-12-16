"""Local data exchange and review helpers. No network requests."""
import csv
import json
import re
from collections import defaultdict

from .vcf import norm_chrom


def phenotype_matches(stream, terms, genes):
    """Exact matches in HPO genes_to_phenotype.txt, restricted to genes under review."""
    wanted = set(re.split(r"[\s,;]+", terms.strip().upper()))
    if not wanted or any(not re.fullmatch(r"HP:\d{7}", t) for t in wanted):
        raise ValueError("Enter valid HPO IDs such as HP:0001250")
    allowed = {g.upper() for g in genes if g}
    reader = csv.DictReader(stream, delimiter="\t")
    if not {"gene_symbol", "hpo_id"} <= set(reader.fieldnames or []):
        raise ValueError("Expected gene_symbol and hpo_id columns in the HPO file.")
    groups = defaultdict(set)
    for item in reader:
        symbol = (item.get("gene_symbol") or "").upper()
        term = item.get("hpo_id")
        if symbol in allowed and term in wanted:
            groups[symbol].add(term)
    return [{"Gene": gene, "Matched terms": len(matched), "HPO IDs": ", ".join(sorted(matched))}
            for gene, matched in sorted(groups.items(), key=lambda pair: (-len(pair[1]), pair[0]))]


def sanger_queries(rows):
    groups = defaultdict(set)
    for row in rows:
        tx, change = row.a.transcript, row.a.hgvs_c
        if tx and change.startswith("c.") and not re.search(r"[\s,]", change):
            groups[tx].add(change)
    return {tx: sorted(values) for tx, values in groups.items()}


def accession(stream, sample):
    rows = [row for row in csv.DictReader(stream) if row.get("sample") == sample]
    if len(rows) != 1 or not (rows[0].get("accession") or "").strip():
        raise ValueError("The CSV must have one matching sample and a nonempty accession.")
    return rows[0]["accession"].strip()


def lims_payload(info, rows, identifier):
    """File-based exchange. Do not include patient names or arbitrary notes in the manifest."""
    if not identifier.strip():
        raise ValueError("An accession is required")
    fields = ("source_id", "software", "build", "date", "sample", "filter_settings", "quality_thresholds")
    metadata = info.metadata(rows)
    return json.dumps({"schema": "vcfscope.lims.v1", "accession": identifier.strip(),
                       **{key: metadata[key] for key in fields},
                       "observations": [{"variant": r.variant.key, "gene": r.gene, "genotype": r.call.gt_text,
                                         "zygosity": r.call.zygosity, "quality": r.rating.level,
                                         "automated_class": r.a.acmg_label,
                                         "manual_class": r.review.get("classification"),
                                         "source": r.a.source} for r in rows]}, indent=2, allow_nan=False)


def aligned_sequence(start, cigar, sequence, left, right):
    """CIGAR-aware slice with insertions attached to their preceding reference base."""
    cells = [""] * (right - left + 1)
    operations = re.findall(r"(\d+)([MIDNSHP=X])", cigar)
    if not operations or "".join(a+b for a, b in operations) != cigar:
        raise ValueError("Invalid SAM CIGAR")
    ref, query = start, 0
    for length, op in operations:
        length = int(length)
        if length <= 0:
            raise ValueError("Invalid SAM CIGAR length")
        if op in "MDN=X":
            for pos in range(max(ref, left), min(ref + length, right + 1)):
                if op in "DN":
                    cells[pos-left] = "-" if op == "D" else "…"
                else:
                    cells[pos-left] = sequence[query+pos-ref:query+pos-ref+1]
            ref += length
        elif op == "I" and left < ref <= right + 1:
            cells[ref-left-1] += "+" + sequence[query:query+length]
        if op in "MIS=X":
            query += length
    if query != len(sequence):
        raise ValueError("Sequence length does not match the SAM CIGAR")
    return cells


def pileup(stream, chrom, left, right, min_mapq=0):
    if left < 1 or not 0 <= right - left <= 200:
        raise ValueError("Select a window of 1–201 bases.")
    reads = []
    for line in stream:
        if line.startswith("@") or not line.strip():
            continue
        parts = line.rstrip().split("\t")
        if len(parts) < 11:
            raise ValueError("Expected a tab-separated SAM alignment")
        flag, start, mapq = int(parts[1]), int(parts[3]), int(parts[4])
        if (norm_chrom(parts[2]) != norm_chrom(chrom) or flag & (4 | 256 | 2048) or start > right
                or mapq < min_mapq or (mapq == 255 and min_mapq) or parts[9] == "*"):
            continue
        cells = aligned_sequence(start, parts[5], parts[9], left, right)
        if any(cells):
            reads.append((("-" if flag & 16 else "+"), mapq, cells))
            if len(reads) == 100:
                break
    return reads
