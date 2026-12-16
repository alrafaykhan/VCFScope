"""Compare VCFScope's sequence calls with pysam/HTSlib on a public single-sample benchmark."""
import argparse
from collections import Counter
from pathlib import Path

import pysam

from vcfscope import analysis, quality


def check(path):
    expected = Counter()
    with pysam.VariantFile(str(path)) as reader:
        sample, = reader.header.samples
        for rec in reader:
            gt = rec.samples[sample]["GT"]
            for index, alt in enumerate(rec.alts or (), 1):
                if index not in gt or not set(alt) <= set("ACGTN"):
                    continue
                ref, pos = rec.ref, rec.pos
                while min(len(ref), len(alt)) > 1 and ref[-1] == alt[-1]:
                    ref, alt = ref[:-1], alt[:-1]
                while min(len(ref), len(alt)) > 1 and ref[0] == alt[0]:
                    ref, alt, pos = ref[1:], alt[1:], pos + 1
                expected[(rec.chrom.removeprefix("chr"), pos, ref, alt, gt.count(index))] += 1
    loaded = quality.load(path)
    actual = Counter((r.variant.chrom, r.variant.pos, r.variant.ref, r.variant.alt, r.call.alt_copies)
                     for r in analysis.build_rows(loaded, 0))
    if not expected or expected != actual or quality.sample_qc(loaded, 0).variants != expected.total():
        raise SystemExit(f"Mismatch: {sum((expected-actual).values())} missing, "
                         f"{sum((actual-expected).values())} extra, {expected.total()} expected")
    print(f"Matched {expected.total():,} sequence calls, allele copy counts and sample QC count")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    check(parser.parse_args().path)
