"""Opt-in live checks using only fixed public examples, independent of patient files."""
import os
import tempfile
from pathlib import Path

from vcfscope import annotate, known, regions, vcf


BUILD = "GRCh38"
TARGET = ("17", 7674220, "C", "T")


def genebe():
    variant = vcf.Variant(*TARGET)
    annotate.genebe([variant], BUILD, limit=1)
    result = variant.annotation
    return bool(result and result.source == "GeneBe" and result.gene == "TP53" and "Arg248Gln" in result.hgvs_p)


def ncbi_gene():
    panel = regions.gene_panel(["TP53"], BUILD, margin=0)
    return not panel.missing and panel.contains(*TARGET[:2])


def ncbi_hgvs():
    known.hgvs_to_position.cache_clear()
    return known.hgvs_to_position("NM_000546.6:c.743G>A", BUILD) == TARGET


def main():
    # Force a fresh NCBI lookup without changing the user's index or gene cache.
    previous = os.environ.get("VCFSCOPE_HOME")
    failures = 0
    try:
        with tempfile.TemporaryDirectory() as directory:
            os.environ["VCFSCOPE_HOME"] = str(Path(directory))
            for name, check in [("GeneBe", genebe), ("NCBI Gene", ncbi_gene), ("NCBI Variation", ncbi_hgvs)]:
                try:
                    if check():
                        print(f"PASS {name}")
                        continue
                    reason = "unexpected result for the simulated TP53 example"
                except Exception as exc:
                    # Avoid logging URLs, secrets or service responses.
                    reason = type(exc).__name__
                    if "Tunnel connection failed: 403" in str(exc.__cause__):
                        reason = "proxy denied the connection (HTTP 403)"
                print(f"FAIL {name} — {reason}")
                failures += 1
    finally:
        if previous is None:
            os.environ.pop("VCFSCOPE_HOME", None)
        else:
            os.environ["VCFSCOPE_HOME"] = previous
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
