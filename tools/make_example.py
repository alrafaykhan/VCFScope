"""Build vcfscope/examples/trio_GRCh38.vcf: a simulated trio (proband, mother, father) on GRCh38.

The background variants are placed on real GRCh38 reference bases (read once from NCBI) and are inherited
following Mendel's laws; a few known clinical variants are added (a de novo TP53 variant, compound
heterozygous CFTR variants, an inherited BRCA2 frameshift) together with some low-quality calls.
Run: python tools/make_example.py   (needs internet access to NCBI)
"""

import random
import time
import urllib.error
import urllib.request
from pathlib import Path

random.seed(7)
ACC = {"1": "NC_000001.11", "2": "NC_000002.12", "7": "NC_000007.14", "13": "NC_000013.11", "17": "NC_000017.11",
       "X": "NC_000023.11"}
WINDOWS = {"1": [(11780000, 11830000)], "2": [(47400000, 47500000)], "7": [(117480000, 117680000)],
           "13": [(32315000, 32400000)], "17": [(7660000, 7690000), (43040000, 43130000)],
           "X": [(31000000, 31300000), (100000000, 100300000)]}
LENGTHS = {"1": 248956422, "2": 242193529, "7": 159345973, "13": 114364328, "17": 83257441, "X": 156040895}


def fetch(acc, start, end):
    url = ("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=nuccore&rettype=fasta&retmode=text"
           f"&id={acc}&seq_start={start}&seq_stop={end}&tool=vcfscope")
    for attempt in range(8):
        time.sleep(1 + 3 * attempt)
        try:
            text = urllib.request.urlopen(url, timeout=120).read().decode()
            break
        except urllib.error.HTTPError as ex:
            if ex.code != 429 or attempt == 7:
                raise
    return "".join(text.splitlines()[1:]).upper()


TS = {"A": "G", "G": "A", "C": "T", "T": "C"}
TV = {"A": "CT", "G": "CT", "C": "AG", "T": "AG"}


def gt_fields(gt, dp=None, ab=None):
    alt_copies = gt.count("1")
    dp = dp or random.randint(28, 70)
    if ab is None:
        ab = {0: 0.0, 1: random.uniform(0.4, 0.6), 2: 1.0}[alt_copies if len(gt) == 3 else min(alt_copies * 2, 2)]
    alt = round(dp * ab)
    gq = 99 if dp > 20 else max(10, dp * 3)
    return f"{gt}:{dp - alt},{alt}:{dp}:{gq}"


def child_gt(m, f, male_x=False, chrom=""):
    if chrom == "X" and male_x:
        return random.choice(m.split("/"))
    return "/".join(sorted([random.choice(m.split("/")), random.choice(f.split("/"))]))


records = []
for chrom, windows in WINDOWS.items():
    for start, end in windows:
        n = 70 if chrom != "X" else 45
        positions = sorted(random.sample(range(start, end), n))
        window = fetch(ACC[chrom], start, end)
        for pos in positions:
            base = window[pos - start]
            if base not in "ACGT":
                continue
            alt = TS[base] if random.random() < 0.68 else random.choice(TV[base])
            freq = random.choice([0.05, 0.2, 0.4, 0.6])
            def parent(male=False):
                if chrom == "X" and male:
                    return "1" if random.random() < freq else "0"
                return "/".join(sorted("1" if random.random() < freq else "0" for _ in range(2)))
            m, f = parent(), parent(male=True)
            if chrom == "X":
                c = "/".join(sorted([random.choice(m.split("/")), f]))  # female proband
                f_gt = f
            else:
                c = child_gt(m, f)
                f_gt = f
            if "1" not in c + m + f_gt:
                continue
            records.append([chrom, pos, ".", base, alt, random.randint(200, 3000), "PASS", [c, m, f_gt]])

# known clinical variants: (chrom, pos, ref, alt, proband, mother, father, extra)
clinical = [
    ("17", 7674220, "C", "T", "0/1", "0/0", "0/0", {}),                  # TP53 c.743G>A de novo
    ("7", 117559590, "ATCT", "A", "0/1", "0/1", "0/0", {}),              # CFTR p.Phe508del, maternal
    ("7", 117587778, "G", "T", "0/1", "0/0", "0/1", {}),                 # CFTR p.Gly542Ter, paternal
    ("13", 32340301, "TG", "T", "0/1", "0/0", "0/1", {}),                # BRCA2 c.5948del, paternal
    ("1", 11796321, "G", "A", "1/1", "0/1", "0/1", {}),                  # MTHFR c.665C>T, common
    ("15", 48487333, "G", "T", "0/1", "0/1", "0/0", {"dp": 11, "ab": 0.18}),  # FBN1 VUS, weak call
    ("X", 31478242, "T", "A", "0/1", "0/1", "0", {}),                    # DMD VUS, maternal
]
for chrom, pos, ref, alt, c, m, f, extra in clinical:
    records.append([chrom, pos, "." , ref, alt, 1500, "PASS", [c, m, f], extra])

# artefacts: failed filter, low depth
for chrom, pos in (("17", 7670001), ("2", 47410001), ("13", 32330001)):
    base = fetch(ACC[chrom], pos, pos)
    records.append([chrom, pos, ".", base, TS[base], 18, "LowQual", ["0/1", "0/0", "0/0"], {"dp": 6, "ab": 0.17}])

records.sort(key=lambda r: (list(LENGTHS).index(r[0]) if r[0] in LENGTHS else 99, r[1]))
lines = [
    "##fileformat=VCFv4.2",
    "##source=VCFScope example (simulated trio)",
    "##reference=GRCh38",
    '##FILTER=<ID=PASS,Description="All filters passed">',
    '##FILTER=<ID=LowQual,Description="Low quality">',
    '##FORMAT=<ID=GT,Number=1,Type=String,Description="Genotype">',
    '##FORMAT=<ID=AD,Number=R,Type=Integer,Description="Allelic depths">',
    '##FORMAT=<ID=DP,Number=1,Type=Integer,Description="Read depth">',
    '##FORMAT=<ID=GQ,Number=1,Type=Integer,Description="Genotype quality">',
]
for chrom in ["1", "2", "7", "13", "15", "17", "X"]:
    length = {"15": 101991189}.get(chrom, LENGTHS.get(chrom))
    lines.append(f"##contig=<ID=chr{chrom},length={length}>")
lines.append("#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tPROBAND\tMOTHER\tFATHER")
for r in sorted(records, key=lambda r: (["1", "2", "7", "13", "15", "17", "X"].index(r[0]), r[1])):
    extra = r[8] if len(r) > 8 else {}
    cols = []
    for i, gt in enumerate(r[7]):
        if i == 0 and extra:
            cols.append(gt_fields(gt, extra.get("dp"), extra.get("ab")))
        else:
            cols.append(gt_fields(gt) if len(gt) == 3 else f"{gt}:{0 if gt == '1' else 30},{30 if gt == '1' else 0}:30:99")
    lines.append("\t".join([f"chr{r[0]}", str(r[1]), r[2], r[3], r[4], str(r[5]), r[6], ".", "GT:AD:DP:GQ"] + cols))
out = Path(__file__).resolve().parent.parent / "vcfscope" / "examples" / "trio_GRCh38.vcf"
out.write_text("\n".join(lines) + "\n")
print(f"{len(records)} records written to {out}")
