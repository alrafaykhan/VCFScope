"""Build vcfscope/data/priority_<build>.txt.gz, the built-in map used to choose which variants of a large file
are annotated first (vcfscope/priority.py). Run it again to refresh the data:

    python tools/make_priority_data.py DOWNLOAD_FOLDER

Sources (public, NCBI / UCSC): RefSeq curated transcripts, ClinVar, dbSNP build 151 common variants.
The map only orders the variants; every classification shown to the user comes from GeneBe.
"""
import bisect
import gzip
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vcfscope.vcf import _trim, norm_chrom  # noqa: E402

UCSC = "https://hgdownload.soe.ucsc.edu/goldenPath/{}/database/ncbiRefSeqCurated.txt.gz"
CLINVAR = "https://ftp.ncbi.nlm.nih.gov/pub/clinvar/vcf_{}/clinvar.vcf.gz"
DBSNP = "https://ftp.ncbi.nlm.nih.gov/snp/organisms/human_9606_b151_{}/VCF/00-common_all.vcf.gz"
BUILDS = {"GRCh38": ("hg38", "GRCh38p7"), "GRCh37": ("hg19", "GRCh37p13")}
CHROMS = [str(i) for i in range(1, 23)] + ["X", "Y", "MT"]
COMMON = 0.02   # twice the usual 1 % limit, so that a variant near 1 % is never set aside as common
MARGIN = 20     # coding bases plus the splice region


def fetch(url, folder, name):
    path = folder / name
    if not path.exists():
        subprocess.run(["curl", "-sSf", "--retry", "4", "-C", "-", "-o", str(path) + ".part", url], check=True)
        Path(str(path) + ".part").rename(path)
    return path


def merged(intervals):
    out = []
    for a, b in sorted(intervals):
        if out and a <= out[-1][1] + 1:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def allele(chrom, pos, ref, alt):
    if set(ref + alt) - set("ACGT") or len(ref) + len(alt) > 200:
        return None
    pos, ref, alt = _trim(pos, ref, alt)
    return (chrom, pos, ref, alt)


def main(folder):
    folder.mkdir(parents=True, exist_ok=True)
    target = Path(__file__).resolve().parents[1] / "vcfscope" / "data"
    target.mkdir(exist_ok=True)
    for build, (ucsc, snp) in BUILDS.items():
        coding, genes = defaultdict(list), defaultdict(dict)
        with gzip.open(fetch(UCSC.format(ucsc), folder, f"refseq_{build}.gz"), "rt") as f:
            for line in f:
                x = line.rstrip("\n").split("\t")
                chrom = norm_chrom(x[2])
                if chrom not in CHROMS:
                    continue
                start, end, c0, c1, gene = int(x[4]), int(x[5]), int(x[6]), int(x[7]), x[12]
                old = genes[chrom].get(gene)
                if old is None or start <= old[1] and end >= old[0]:
                    genes[chrom][gene] = (min(start, old[0]) if old else start, max(end, old[1]) if old else end,
                                          bool(c1 > c0) or bool(old and old[2]))
                for a, b in zip(x[9].split(",")[:-1], x[10].split(",")[:-1]):
                    a, b = int(a), int(b)
                    if max(a, c0) < min(b, c1):
                        coding[chrom].append((max(a, c0) + 1 - MARGIN, min(b, c1) + MARGIN))
        coding = {c: merged(v) for c, v in coding.items()}
        starts = {c: [a for a, _ in v] for c, v in coding.items()}

        def is_coding(chrom, pos):
            i = bisect.bisect_right(starts.get(chrom, []), pos) - 1
            return i >= 0 and pos <= coding[chrom][i][1]

        clinvar, date = set(), ""
        with gzip.open(fetch(CLINVAR.format(build), folder, f"clinvar_{build}.gz"), "rt") as f:
            for line in f:
                if line.startswith("#"):
                    if line.startswith("##fileDate="):
                        date = line.strip().split("=")[1]
                    continue
                x = line.rstrip("\n").split("\t")
                sig = next((t[7:] for t in x[7].split(";") if t.startswith("CLNSIG=")), "").lower()
                chrom = norm_chrom(x[0])
                if chrom not in CHROMS or "pathogenic" not in sig or sig.startswith("conflicting"):
                    continue
                key = allele(chrom, int(x[1]), x[3], x[4])
                if key:
                    clinvar.add(key)
        common = set()
        with gzip.open(fetch(DBSNP.format(snp), folder, f"dbsnp_{build}.gz"), "rt") as f:
            for line in f:
                if line[0] == "#":
                    continue
                x = line.rstrip("\n").split("\t")
                chrom = norm_chrom(x[0])
                if chrom not in CHROMS or not is_coding(chrom, int(x[1])):
                    continue
                tags = dict(t.split("=", 1) for t in x[7].split(";") if "=" in t)
                lists = [tags[k].split(",")[1:] for k in ("CAF", "TOPMED") if k in tags]
                for i, alt in enumerate(x[4].split(",")):
                    values = [float(v[i]) for v in lists if i < len(v) and v[i] != "."]
                    if values and min(values) >= COMMON:
                        key = allele(chrom, int(x[1]), x[3], alt)
                        if key and key not in clinvar:
                            common.add(key)
        path = target / f"priority_{build}.txt.gz"
        with open(path, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", compresslevel=9, mtime=0, filename="") as z:
            def put(*fields):
                z.write(("\t".join(map(str, fields)) + "\n").encode())
            put("#", f"RefSeq curated (UCSC {ucsc})", f"ClinVar {date}", "dbSNP 151 common")
            for c in CHROMS:
                put(">", c)
                for g, (a, b, protein) in sorted(genes[c].items(), key=lambda t: t[1][:2]):
                    put("G", a + 1, b, int(protein), g)
                for a, b in coding.get(c, []):
                    put("C", a, b)
                for kind, keys in (("P", clinvar), ("F", common)):
                    for _, p, r, a in sorted(k for k in keys if k[0] == c):
                        put(kind, p, r, a)
        print(build, f"genes {sum(map(len, genes.values())):,} coding {sum(map(len, coding.values())):,} "
              f"clinvar {len(clinvar):,} common {len(common):,} size {path.stat().st_size / 1e6:.1f} MB", flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
