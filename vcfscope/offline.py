"""Build and query a local, genome-specific annotation index."""
import csv
import json
import gzip
from dataclasses import replace
import os
import sqlite3
from contextlib import closing

from .annotate import Annotation
from .labsettings import home_dir
from .vcf import VcfError, norm_chrom, _trim, detect_build

FIELDS = ("gene", "transcript", "hgvs_c", "hgvs_p", "consequence", "clinvar", "clinvar_review",
          "gnomad_af", "dbsnp", "exon")


def location(kind="annotations"):
    return home_dir() / f"{kind}.sqlite"


def version():
    return tuple((p.name, p.stat().st_mtime_ns) for p in indexes())


def indexes():
    return [p for p in (location(), location("clinvar"), location("gnomad")) if p.is_file()]


def install(args):
    target = location()
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and not args.replace:
        raise VcfError("An index already exists. Use --replace to replace it.")
    staging = target.with_suffix(f".{os.getpid()}.tmp")
    try:
        with closing(sqlite3.connect(staging)) as db, db, open(args.tsv, encoding="utf-8-sig", newline="") as stream:
            db.execute("CREATE TABLE annotations (build TEXT, key TEXT, data TEXT, PRIMARY KEY(build,key)) WITHOUT ROWID")
            reader = csv.DictReader(stream, delimiter="\t")
            if not {"build", "chrom", "pos", "ref", "alt"} <= set(reader.fieldnames or []):
                raise VcfError("Required TSV columns: build, chrom, pos, ref, alt")
            count = 0
            for line, row in enumerate(reader, 2):
                try:
                    build = row["build"]
                    chrom = norm_chrom(row["chrom"])
                    pos = int(row["pos"])
                    ref, alt = row["ref"].upper(), row["alt"].upper()
                    values = {k: row[k] for k in FIELDS if row.get(k) and row[k] != "."}
                    if not (build in ("GRCh37", "GRCh38") and chrom and pos > 0 and ref and alt and values):
                        raise ValueError()
                    if ref == alt or set(ref + alt) - set("ACGTN"):
                        raise ValueError()
                    pos, ref, alt = _trim(pos, ref, alt)
                    if "gnomad_af" in values:
                        values["gnomad_af"] = float(values["gnomad_af"])
                        if not 0 <= values["gnomad_af"] <= 1:
                            raise ValueError()
                    values["source"] = "Local · " + args.source
                    db.execute("INSERT INTO annotations VALUES(?,?,?)",
                               (build, f"{chrom}-{pos}-{ref}-{alt}", json.dumps(values)))
                    count += 1
                except (AttributeError, ValueError, TypeError, sqlite3.IntegrityError) as e:
                    raise VcfError(f"Invalid or duplicate annotation on line {line}") from e
            if not count:
                raise VcfError("No annotation records")
        staging.replace(target)
        print(f"Indexed {count:,} annotations")
        return 0
    finally:
        staging.unlink(missing_ok=True)


def import_vcf(args):
    """Stream an assembly-specific ClinVar or gnomAD VCF into its own atomic index."""
    target = location(args.database)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and not args.replace:
        raise VcfError(f"{args.database} index exists. Use --replace to replace it.")
    staging = target.with_suffix(f".{os.getpid()}.tmp")
    opener = gzip.open if str(args.path).endswith((".gz", ".bgz")) else open
    count = skipped = duplicates = 0
    meta = []
    try:
        with closing(sqlite3.connect(staging)) as db, db, opener(args.path, "rt", encoding="utf-8") as stream:
            db.execute("CREATE TABLE annotations (build TEXT, key TEXT, data TEXT, PRIMARY KEY(build,key)) WITHOUT ROWID")
            header = False
            for n, line in enumerate(stream, 1):
                if line.startswith("##"):
                    meta.append(line)
                    continue
                if line.startswith("#CHROM"):
                    detected, _ = detect_build(meta)
                    if detected and args.build != detected:
                        raise VcfError(f"Expected {args.build}, header states {detected}")
                    header = True
                    continue
                fields = line.rstrip().split("\t", 8)
                if not header or len(fields) < 8:
                    raise VcfError(f"Invalid VCF at line {n}")
                chrom, raw_pos, _, ref, raw_alt, _, filt, info = fields[:8]
                tags = dict(x.split("=", 1) for x in info.split(";") if "=" in x and
                            x.startswith(("AF=", "CLNSIG=", "CLNREVSTAT=", "GENEINFO=")))
                alts = raw_alt.split(",")
                if args.database == "clinvar" and len(alts) != 1:
                    skipped += len(alts)  # CLNSIG cannot be assigned unambiguously
                    continue
                afs = tags.get("AF", ".").split(",")
                for i, alt in enumerate(alts):
                    if filt not in ("PASS", ".") or not ref or not alt or set(ref+alt) - set("ACGTN"):
                        skipped += 1
                        continue
                    values = {"source": f"{args.database} · {args.source}"}
                    if args.database == "gnomad":
                        if len(afs) != len(alts) or afs[i] == ".":
                            skipped += 1
                            continue
                        values["gnomad_af"] = float(afs[i])
                        if not 0 <= values["gnomad_af"] <= 1:
                            raise VcfError(f"Invalid frequency on line {n}")
                    else:
                        if tags.get("CLNSIG", ".") == ".":
                            skipped += 1
                            continue
                        values["clinvar"] = tags["CLNSIG"].replace("_", " ")
                        values["clinvar_review"] = tags.get("CLNREVSTAT", "").replace("_", " ")
                        if "GENEINFO" in tags and "|" not in tags["GENEINFO"]:
                            values["gene"] = tags["GENEINFO"].split(":")[0]
                    pos, r, a = _trim(int(raw_pos), ref, alt)
                    if pos <= 0 or not chrom or r == a:
                        raise VcfError(f"Invalid allele on line {n}")
                    key = f"{norm_chrom(chrom)}-{pos}-{r}-{a}"
                    existing = db.execute("SELECT data FROM annotations WHERE build=? AND key=?",
                                          (args.build, key)).fetchone()
                    if existing is None:
                        db.execute("INSERT INTO annotations VALUES(?,?,?)", (args.build, key, json.dumps(values)))
                        count += 1
                    else:
                        # Two records that trim to the same allele (overlapping representations): merge them
                        # instead of failing the whole import.
                        merged = _merge_duplicate(json.loads(existing[0]), values)
                        db.execute("UPDATE annotations SET data=? WHERE build=? AND key=?",
                                   (json.dumps(merged), args.build, key))
                        duplicates += 1
            if not count:
                raise VcfError("No usable annotations. Check database type, assembly and INFO fields.")
        staging.replace(target)
    except (ValueError, sqlite3.Error, EOFError) as exc:
        raise VcfError(f"Could not index {args.database} at record {count+1}: {exc}") from exc
    finally:
        staging.unlink(missing_ok=True)
    print(f"Indexed {count:,} alleles, skipped {skipped:,}"
          + (f", merged {duplicates:,} duplicate records of the same allele" if duplicates else ""))
    return 0


def _merge_duplicate(old: dict, new: dict) -> dict:
    """One entry for two records of the same allele: the higher gnomAD frequency, and for ClinVar the shared
    classification, or both marked as conflicting so the variant is never shown as plainly pathogenic or benign."""
    merged = dict(old)
    if "gnomad_af" in new:
        merged["gnomad_af"] = max(old.get("gnomad_af", 0.0), new["gnomad_af"])
    if "clinvar" in new:
        first, second = old.get("clinvar", ""), new["clinvar"]
        if first and second != first and not first.startswith("Conflicting (duplicate records)"):
            merged["clinvar"] = f"Conflicting (duplicate records): {first}; {second}"
            merged["clinvar_review"] = "duplicate ClinVar records disagree"
        elif first.startswith("Conflicting (duplicate records)") and second not in first:
            merged["clinvar"] = f"{first}; {second}"
        if old.get("gene") != new.get("gene"):
            merged.pop("gene", None)  # different genes named: leave the gene to other sources
    return merged


def apply(variants, build):
    paths = indexes()
    if not build or not paths:
        return 0
    from contextlib import ExitStack

    hits = 0
    with ExitStack() as stack:
        databases = [(path, stack.enter_context(closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True))))
                     for path in paths]
        # Keep one read snapshot per database instead of reopening a transaction per allele.
        for _, db in databases:
            db.execute("BEGIN")
        for v in variants:
            additions = {}
            sources = []
            current = v.annotation
            params = (build, v.key)
            for path, db in databases:
                if path.name == "annotations.sqlite" and current is not None:
                    continue
                match = db.execute("SELECT data FROM annotations WHERE build=? AND key=?", params).fetchone()
                if not match:
                    continue
                values = json.loads(match[0])
                name = values.pop("source")
                new = {k: x for k, x in values.items() if x != "" and k not in additions
                       and (current is None or getattr(current, k) in (None, ""))}
                if new:
                    additions.update(new)
                    sources.append(name)
            if additions:
                if current and current.source:
                    sources.insert(0, current.source)
                additions["source"] = " + ".join(dict.fromkeys(sources))
                v.annotation = replace(current, **additions) if current else Annotation(**additions)
                hits += 1
    return hits
