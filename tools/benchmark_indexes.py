"""Exercise both local reference importers and exact matching with synthetic records only."""
import argparse
import io
import json
import os
import random
import sqlite3
import tempfile
from contextlib import closing, redirect_stdout
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace
from unittest.mock import patch

from vcfscope import SOURCE_ID, offline, vcf


def benchmark(records, queries):
    if not 1 <= queries <= records <= 100_000_000:
        raise ValueError("Require 1 <= queries <= records <= 100000000")
    stats = dict(source=SOURCE_ID, records_per_index=records, queries=queries)
    with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, VCFSCOPE_HOME=folder):
        path = Path(folder) / "synthetic.vcf"
        with path.open("w", encoding="ascii") as stream:
            stream.write("##reference=GRCh38\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n")
            for pos in range(1, records + 1):
                stream.write(f"1\t{pos}\t.\tA\tC\t.\tPASS\tAF={pos % 101 / 100};CLNSIG=synthetic_{pos}\n")
        for kind in ("clinvar", "gnomad"):
            args = SimpleNamespace(database=kind, path=path, build="GRCh38", source="benchmark", replace=False)
            start = perf_counter()
            with redirect_stdout(io.StringIO()):
                offline.import_vcf(args)
            database = offline.location(kind)
            stats[kind] = dict(seconds=round(perf_counter() - start, 3), bytes=database.stat().st_size)
            with closing(sqlite3.connect(database)) as db:
                if db.execute("PRAGMA quick_check").fetchall() != [("ok",)] or (
                        db.execute("SELECT count(*) FROM annotations").fetchone()[0] != records):
                    raise RuntimeError(f"{kind} index failed integrity check")
        positions = random.Random(42).sample(range(1, records + 1), queries)
        variants = [vcf.Variant("1", p, "A", "C") for p in positions]
        if offline.apply(variants[:100], "GRCh37") or offline.apply([vcf.Variant("1", 1, "A", "G")], "GRCh38"):
            raise RuntimeError("Incorrect assembly or alternate allele match")
        start = perf_counter()
        hits = offline.apply(variants, "GRCh38")
        elapsed = perf_counter() - start
        if hits != queries or any(v.annotation.clinvar != f"synthetic {v.pos}" or
                                  v.annotation.gnomad_af != v.pos % 101 / 100 for v in variants):
            raise RuntimeError("Incorrect annotation")
        stats.update(lookup_seconds=round(elapsed, 4), variants_per_second=round(queries / elapsed))
    return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--records", type=int, default=1_000_000)
    parser.add_argument("--queries", type=int, default=100_000)
    args = parser.parse_args()
    print(json.dumps(benchmark(args.records, args.queries), indent=2))
