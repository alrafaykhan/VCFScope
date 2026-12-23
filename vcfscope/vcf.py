"""Reading VCF and gVCF files (plain or gzip/bgzip compressed), without outside libraries.

Every ALT allele of a record becomes its own Variant (multi-allelic records are
split), with the representation trimmed to its minimal form (shared leading and
trailing bases removed, keeping one anchor base for indels). Left-alignment
needs the reference genome and is not done; callers such as GATK and DeepVariant
already write left-aligned indels.

For every sample the genotype is read from GT, and the depth, genotype quality
and allele depths from DP, GQ and AD when present. Reference blocks of a gVCF
(ALT <NON_REF> or <*> only, with END=) are kept per sample, so that a position
can be reported as "read, reference base only" rather than just "no variant".
"""

from __future__ import annotations

from functools import lru_cache
import gzip
import io
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Iterator

SYMBOLIC_REF_ALTS = {"<NON_REF>", "<*>"}

# length of chromosome 1 in each build, as written in ##contig lines
CHR1_LENGTHS = {248956422: "GRCh38", 249250621: "GRCh37"}
BUILD_WORDS = (
    (re.compile(r"grch38|hg38|hs38|gca_000001405\.15", re.I), "GRCh38"),
    (re.compile(r"grch37|hg19|hs37|b37|human_g1k_v37|gca_000001405\.1\b", re.I), "GRCh37"),
)
TRANSITIONS = {("A", "G"), ("G", "A"), ("C", "T"), ("T", "C")}


class VcfError(Exception):
    """The file cannot be read as a VCF; the message is meant for the user."""


def norm_chrom(chrom: str) -> str:
    """Chromosome name without a "chr" prefix; chrM/M become MT."""
    c = chrom[3:] if chrom.lower().startswith("chr") else chrom
    return "MT" if c.upper() in ("M", "MT") else c


@dataclass(slots=True)
class Call:
    """One sample's genotype for one ALT allele.

    `alleles` holds the allele numbers after splitting: 0 reference, 1 this ALT,
    2 another ALT of the same record; None for a missing allele ("." in GT).
    """

    alleles: tuple = ()
    phased: bool = False
    dp: int | None = None
    gq: int | None = None
    ref_reads: int | None = None
    alt_reads: int | None = None
    af: float | None = None      # FORMAT/AF (e.g. Mutect2, DRAGEN), used when there are no read counts
    strands: tuple | None = None  # (ref forward, ref reverse, variant forward, variant reverse) reads
    gq_from_pl: bool = False      # GQ worked out from the genotype likelihoods (PL), as bcftools writes none

    @property
    def called(self) -> bool:
        return bool(self.alleles) and all(a is not None for a in self.alleles)

    @property
    def alt_copies(self) -> int:
        return sum(1 for a in self.alleles if a == 1)

    @property
    def zygosity(self) -> str:
        """Heterozygous, Homozygous, Hemizygous, Reference, Other allele, Partial call or No call."""
        if not self.alleles or all(a is None for a in self.alleles):
            return "No call"
        if not self.called:
            return "Partial call"
        n = self.alt_copies
        if n == 0:
            return "Other allele" if any(a == 2 for a in self.alleles) else "Reference"
        if len(self.alleles) == 1:
            return "Hemizygous"
        if n == len(self.alleles):
            return "Homozygous"
        return "Heterozygous"

    @property
    def allele_fraction(self) -> float | None:
        if self.alt_reads is None or self.ref_reads is None:
            return self.af
        total = self.ref_reads + self.alt_reads
        return self.alt_reads / total if total else self.af

    @property
    def gt_text(self) -> str:
        sep = "|" if self.phased else "/"
        return sep.join("." if a is None else str(a) for a in self.alleles) or "."


@dataclass(slots=True)
class Variant:
    chrom: str          # normalised: no "chr"
    pos: int            # 1-based, of the trimmed representation
    ref: str
    alt: str
    id: str = "."
    qual: float | None = None
    filters: tuple = ()
    info_text: str = ""                         # only the CSQ/ANN annotations of INFO are kept
    calls: list = field(default_factory=list)  # one Call per sample, in VcfFile.samples order
    multiallelic: bool = False
    line: int = 0
    annotation: object = None                  # filled by annotate.py
    _info: dict | None = None

    @property
    def key(self) -> str:
        return f"{self.chrom}-{self.pos}-{self.ref}-{self.alt}"

    @property
    def is_snv(self) -> bool:
        return len(self.ref) == 1 and len(self.alt) == 1

    @property
    def kind(self) -> str:
        if self.is_snv:
            return "SNV"
        if len(self.ref) == len(self.alt):
            return "MNV"
        if len(self.ref) == 1 and self.alt[0] == self.ref[0]:
            return "Insertion"
        if len(self.alt) == 1 and self.ref[0] == self.alt[0]:
            return "Deletion"
        return "Delins"

    @property
    def is_transition(self) -> bool:
        return self.is_snv and (self.ref, self.alt) in TRANSITIONS

    @property
    def passed(self) -> bool:
        return not self.filters or self.filters in (("PASS",), (".",))

    @property
    def info(self) -> dict:
        if self._info is None:
            out = {}
            if self.info_text and self.info_text != ".":
                for part in self.info_text.split(";"):
                    if "=" in part:
                        k, v = part.split("=", 1)
                        out[k] = v
                    elif part:
                        out[part] = True
            self._info = out
        return self._info

    def end(self) -> int:
        return self.pos + len(self.ref) - 1


@dataclass
class RefBlock:
    start: int
    end: int
    dp: int | None
    gq: int | None


@dataclass
class VcfFile:
    name: str = ""
    samples: list = field(default_factory=list)
    variants: list = field(default_factory=list)
    meta: list = field(default_factory=list)              # the ## lines
    build: str = ""                                       # GRCh37, GRCh38 or ""
    build_reason: str = ""
    csq_fields: list = field(default_factory=list)         # VEP CSQ sub-fields
    ann_fields: list = field(default_factory=list)         # snpEff ANN sub-fields
    is_gvcf: bool = False
    ref_blocks: dict = field(default_factory=dict)         # sample index -> chrom -> list[RefBlock]
    records: int = 0
    skipped_symbolic: int = 0
    skipped_outside: int = 0
    skipped_filtered: int = 0
    warnings: list = field(default_factory=list)
    source: str = ""                                       # the caller, from ##source
    qc: object = None                                      # quality.QCAccumulator filled while reading
    partial: bool = False                                  # only some regions of a large file were kept
    blocks_dropped: bool = False                           # too many reference blocks to keep: read again when needed
    n_blocks: int = 0                                      # reference blocks kept

    def sample_index(self, sample: str | int | None) -> int:
        if sample is None or sample == "":
            return 0
        if isinstance(sample, int):
            return sample
        if sample not in self.samples:
            raise VcfError(f"sample {sample!r} is not in the file; samples: {', '.join(self.samples[:20])}"
                           + (" …" if len(self.samples) > 20 else ""))
        return self.samples.index(sample)

    def reference_call(self, sample: int, chrom: str, pos: int) -> RefBlock | None:
        """The gVCF reference block covering a position for one sample, if any."""
        for block in self.ref_blocks.get(sample, {}).get(norm_chrom(chrom), []):
            if block.start <= pos <= block.end:
                return block
        return None

    def contigs(self) -> dict[str, int]:
        out = {}
        for line in self.meta:
            if line.startswith("##contig="):
                m_id = re.search(r"ID=([^,>]+)", line)
                m_len = re.search(r"length=(\d+)", line)
                if m_id:
                    out[m_id.group(1)] = int(m_len.group(1)) if m_len else 0
        return out


def _open_text(data) -> tuple[io.TextIOBase, bool]:
    """A text stream over the file, decompressed on the fly (nothing is decompressed in one piece), and whether
    the stream may be closed afterwards (False for a file object given by the caller, such as an upload).

    `data` is the file's bytes, a text string, a path, or an open binary file."""
    if isinstance(data, str) and ("\n" in data or data.startswith("##")):
        return io.StringIO(data), True
    owned = True
    if isinstance(data, (str, Path)):
        with open(data, "rb") as probe:
            compressed = probe.read(2) == b"\x1f\x8b"
        handle = gzip.open(data, "rb") if compressed else open(data, "rb")
        return io.TextIOWrapper(handle, encoding="utf-8", errors="replace", newline=""), True
    elif isinstance(data, (bytes, bytearray, memoryview)):
        handle = io.BytesIO(data)
    else:
        handle, owned = data, False
        handle.seek(0)
    start = handle.read(2)
    handle.seek(0)
    if start == b"\x1f\x8b":
        handle = gzip.GzipFile(fileobj=handle, mode="rb")
    return io.TextIOWrapper(handle, encoding="utf-8", errors="replace", newline=""), owned


def _trim(pos: int, ref: str, alt: str) -> tuple[int, str, str]:
    """Minimal representation: shared trailing bases, then shared leading bases, removed (one kept for indels)."""
    while len(ref) > 1 and len(alt) > 1 and ref[-1] == alt[-1]:
        ref, alt = ref[:-1], alt[:-1]
    while len(ref) > 1 and len(alt) > 1 and ref[0] == alt[0]:
        ref, alt, pos = ref[1:], alt[1:], pos + 1
    return pos, ref, alt


def _int(value: str) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        try:
            return int(float(value))
        except (TypeError, ValueError):
            return None


def detect_build(meta: Iterable[str]) -> tuple[str, str]:
    meta = list(meta)
    for line in meta:
        if line.startswith("##contig="):
            m_id = re.search(r"ID=([^,>]+)", line)
            m_len = re.search(r"length=(\d+)", line)
            if m_id and m_len and norm_chrom(m_id.group(1)) == "1" and int(m_len.group(1)) in CHR1_LENGTHS:
                return CHR1_LENGTHS[int(m_len.group(1))], f"length of chromosome 1 in the header ({m_len.group(1)})"
    for line in meta:
        if line.lower().startswith(("##reference", "##assembly", "##contig")):
            for pattern, build in BUILD_WORDS:
                if pattern.search(line):
                    return build, f"header line {line[:80]}"
    return "", ""


def _parse_header_fields(line: str) -> list[str]:
    m = re.search(r'Format: ?([^">]+)', line)
    if not m:
        return []
    return [f.strip() for f in m.group(1).split("|")]


class _Interner:
    """Shares identical small values (chromosome names, IDs, filters, genotypes) between variants."""

    def __init__(self):
        self.strings: dict = {}
        self.tuples: dict = {}

    def s(self, text: str) -> str:
        return self.strings.setdefault(text, text) if len(text) <= 12 else text

    def t(self, value: tuple) -> tuple:
        return self.tuples.setdefault(value, value)


def read_header(data, name: str = "") -> VcfFile:
    """Only the header: samples, build, annotation fields. Fast, whatever the size of the file."""
    return read(data, name, keep=lambda c, s, e: False, header_only=True)


def read(
    data,
    name: str = "",
    keep: Callable[[str, int, int], bool] | None = None,
    pass_only: bool = False,
    max_variants: int | None = None,
    on_variant: Callable[[Variant], None] | None = None,
    header_only: bool = False,
    progress: Callable[[int], None] | None = None,
    keep_ids: set | None = None,
    samples: list | None = None,
    keep_blocks: Callable[[str, int, int], bool] | None = None,
    max_kept: int | None = None,
    max_blocks: int | None = None,
    stop_when_full: bool = False,
) -> VcfFile:
    """Read a VCF/gVCF, streaming it line by line.

    `keep(chrom, start, end)` restricts the variants (and gVCF reference blocks) that are kept, for example to a
    gene panel (variants whose ID is in `keep_ids`, such as rs numbers, are kept too); `on_variant(variant)` is called for every variant of the file, kept or not (used to compute the
    sample QC of the whole file in the same pass). `progress(records)` is called every 10,000 records.
    `samples` (column numbers, from 0) reads only those people of a file that holds many.
    `keep_blocks` restricts the reference blocks alone (the default is `keep`): they are needed only where a known
    variant is checked. A file with more than `max_kept` variants is a genome: none is kept and `partial` is set
    (`stop_when_full` also stops reading there). With more than `max_blocks` reference blocks, as in a large exome
    gVCF, the variants are kept, the blocks are not, and `blocks_dropped` is set.
    """
    vcf = VcfFile(name=name)
    stream, owned = _open_text(data)
    header_seen = False
    n_samples = 0
    interner = _Interner()
    keep_blocks = keep_blocks or keep
    try:
        for line_no, line in enumerate(stream, 1):
            if line.startswith("##"):
                line = line.rstrip("\r\n")
                vcf.meta.append(line)
                if line.startswith("##INFO=<ID=CSQ,"):
                    vcf.csq_fields = _parse_header_fields(line)
                elif line.startswith("##INFO=<ID=ANN,"):
                    vcf.ann_fields = _parse_header_fields(line)
                elif line.startswith("##source="):
                    vcf.source = vcf.source or line[9:]
                continue
            if line.startswith("#CHROM"):
                columns = line.rstrip("\r\n")[1:].split("\t")
                if len(columns) < 8:
                    raise VcfError("the #CHROM header line has fewer than 8 columns; is the file tab-separated?")
                vcf.samples = columns[9:]
                if len(set(vcf.samples)) != len(vcf.samples) or any(not s.strip() for s in vcf.samples):
                    raise VcfError("sample names must be unique and non-empty")
                if samples is not None:
                    vcf.samples = [vcf.samples[i] for i in samples]
                n_samples = len(vcf.samples)
                header_seen = True
                vcf.build, vcf.build_reason = detect_build(vcf.meta)
                if header_only:
                    break
                continue
            if not header_seen:
                if line_no == 1 and not line.startswith("#"):
                    raise VcfError("this does not look like a VCF file: it should start with ##fileformat=VCF")
                continue
            if (keep_blocks is not None or vcf.partial or vcf.blocks_dropped) and ("\t<NON_REF>\t" in line or "\t<*>\t" in line):
                # A genome gVCF has tens of millions of reference blocks: those outside `keep` are passed over quickly
                head = line.split("\t", 8)
                if len(head) == 9 and head[4] in SYMBOLIC_REF_ALTS and head[1].isdecimal() \
                        and head[8].count("\t") == len(columns) - 9:
                    if vcf.partial or vcf.blocks_dropped or not keep_blocks(
                            norm_chrom(head[0]), int(head[1]), _block_end(head[7], int(head[1]))):
                        vcf.is_gvcf = True
                        vcf.records += 1
                        if progress and vcf.records % 10000 == 0:
                            progress(vcf.records)
                        continue
            line = line.rstrip("\r\n")
            if not line:
                continue
            parts = line.split("\t")
            if len(parts) < 8:
                if len(vcf.warnings) < 20:
                    vcf.warnings.append(f"line {line_no}: fewer than 8 columns, skipped")
                continue
            if len(parts) != len(columns):
                raise VcfError(f"line {line_no}: expected {len(columns)} columns from #CHROM, got {len(parts)}")
            if samples is not None:
                parts = parts[:9] + [parts[9 + i] for i in samples]
            vcf.records += 1
            if progress and vcf.records % 10000 == 0:
                progress(vcf.records)
            _read_record(vcf, parts, line_no, n_samples, keep, pass_only, on_variant, interner, keep_ids, keep_blocks)
            if max_blocks and vcf.n_blocks > max_blocks:
                vcf.ref_blocks, vcf.n_blocks, vcf.blocks_dropped = {}, 0, True
            if max_kept and len(vcf.variants) > max_kept:
                vcf.variants, vcf.ref_blocks, vcf.partial = [], {}, True
                if stop_when_full:
                    break
            if max_variants and len(vcf.variants) >= max_variants:
                vcf.warnings.append(f"only the first {max_variants:,} variants were read")
                break
    except (OSError, EOFError, gzip.BadGzipFile) as ex:
        raise VcfError("the compressed file is damaged or incomplete") from ex
    except UnicodeDecodeError as ex:
        raise VcfError("this is not a text VCF file") from ex
    finally:
        if owned:
            stream.close()
        elif isinstance(stream, io.TextIOWrapper):
            stream.detach()  # leave the caller's file open, so that it can be read again
    if not header_seen:
        raise VcfError("no #CHROM header line was found: this does not look like a VCF file")
    if vcf.ref_blocks:
        vcf.is_gvcf = True
        for per_sample in vcf.ref_blocks.values():
            for blocks in per_sample.values():
                blocks.sort(key=lambda b: b.start)
    return vcf


def _annotation_part(info: str) -> str:
    """Only the CSQ= and ANN= entries of INFO, which are all VCFScope needs later."""
    if "CSQ=" not in info and "ANN=" not in info:
        return ""
    return ";".join(p for p in info.split(";") if p.startswith(("CSQ=", "ANN=")))


def _block_end(info: str, pos: int) -> int:
    """The last position of a gVCF reference block (INFO/END)."""
    if "END=" in info:
        for part in info.split(";"):
            if part.startswith("END="):
                return _int(part[4:]) or pos
    return pos


def _read_record(vcf: VcfFile, parts: list, line_no: int, n_samples: int, keep, pass_only: bool,
                 on_variant, interner: _Interner, keep_ids: set | None = None, keep_blocks=None) -> None:
    raw_chrom, raw_pos, vid, ref, alt_text, qual, filt, info = parts[:8]
    chrom = interner.s(norm_chrom(raw_chrom))
    try:
        pos = int(raw_pos)
    except ValueError:
        if len(vcf.warnings) < 20:
            vcf.warnings.append(f"line {line_no}: position {raw_pos!r} is not a number, skipped")
        return
    ref = ref.upper()
    alts = alt_text.split(",") if alt_text not in ("", ".") else []
    fmt = parts[8].split(":") if len(parts) > 8 else []
    sample_cols = parts[9 : 9 + n_samples]

    real_alts = [a for a in alts if a not in SYMBOLIC_REF_ALTS]
    if not real_alts:
        # gVCF reference block (or a site with no ALT): remember it per sample, inside the kept regions
        # The header does not tell: a VCF genotyped from gVCFs keeps their header lines but has no such records.
        vcf.is_gvcf = True
        end = _block_end(info, pos)
        if vcf.partial or vcf.blocks_dropped or (keep_blocks is not None and not keep_blocks(chrom, pos, end)):
            return
        for s, col in enumerate(sample_cols):
            values = dict(zip(fmt, col.split(":")))
            dp = _int(values.get("MIN_DP", values.get("DP", "")))
            gq = _int(values.get("GQ", ""))
            gt = values.get("GT", "")
            if not re.fullmatch(r"0(?:[/|]0)*", gt):
                continue
            vcf.ref_blocks.setdefault(s, {}).setdefault(chrom, []).append(RefBlock(pos, end, dp, gq))
            vcf.n_blocks += 1
        return
    filters = interner.t(tuple(filt.split(";"))) if filt else ()
    if pass_only and filters not in ((), ("PASS",), (".",)):
        vcf.skipped_filtered += len(real_alts)
        return
    try:
        qual_value = float(qual) if qual not in (".", "") else None
    except ValueError:
        qual_value = None
    vid = interner.s(vid)
    annotation_text = None

    # per-sample values shared by all ALTs
    sample_values = [dict(zip(fmt, col.split(":"))) for col in sample_cols]
    if n_samples == 1 and ("DP4=" in info or ("DP" not in fmt and "DP=" in info)):
        # bcftools writes the depth and the reads per strand in INFO; with one sample they are that sample's
        info_values = {k: x for k, _, x in (part.partition("=") for part in info.split(";")) if k in ("DP", "DP4")}
        for values in sample_values:
            for key in ("DP", "DP4"):
                if key in info_values and key not in values:
                    values["_INFO_" + key] = info_values[key]
    for alt_number, alt in enumerate(alts, 1):
        if alt in SYMBOLIC_REF_ALTS:
            continue
        alt = alt.upper()
        if alt.startswith("<") or alt == "*" or "[" in alt or "]" in alt or not _BASES.fullmatch(alt):
            vcf.skipped_symbolic += 1
            continue
        tpos, tref, talt = _trim(pos, ref, alt)
        kept = not vcf.partial and (keep is None or keep(chrom, tpos, tpos + len(tref) - 1) or bool(
            keep_ids and any(i in keep_ids for i in vid.lower().split(";"))))
        if not kept and on_variant is None:
            vcf.skipped_outside += 1
            continue
        if annotation_text is None:
            annotation_text = _annotation_part(info)
        calls = [_call(values, alt_number, len(alts)) for values in sample_values]
        variant = Variant(chrom=chrom, pos=tpos, ref=interner.s(tref), alt=interner.s(talt), id=vid, qual=qual_value,
                          filters=filters, info_text=annotation_text, calls=calls,
                          multiallelic=len(real_alts) > 1, line=line_no)
        if on_variant is not None:
            on_variant(variant)
        if kept:
            vcf.variants.append(variant)
        else:
            vcf.skipped_outside += 1


_BASES = re.compile(r"[ACGTN]+")


@lru_cache(maxsize=512)
def _alleles(gt: str, alt_number: int, n_alts: int) -> tuple:
    """Reuse common genotype encodings across samples without caching sample data."""
    alleles = []
    for a in re.split(r"[/|]", gt) if gt else []:
        if a in (".", ""):
            alleles.append(None)
        else:
            try:
                n = int(a)
            except ValueError:
                n = -1
            if not a.isdecimal() or n > n_alts or n < 0:
                raise VcfError(f"invalid genotype {gt!r} for {n_alts} alternate allele(s)")
            alleles.append(0 if n == 0 else (1 if n == alt_number else 2))
    return tuple(alleles)


def _call(values: dict, alt_number: int, n_alts: int) -> Call:
    gt = values.get("GT", "")
    phased = "|" in gt
    alleles = _alleles(gt, alt_number, n_alts)
    call = Call(alleles=alleles, phased=phased, dp=_int(values.get("DP", values.get("_INFO_DP", ""))),
                gq=_int(values.get("GQ", "")))
    if call.gq is None and values.get("PL", ".") != ".":
        # genotype quality = difference between the two most likely genotypes (as GATK computes GQ), at most 99
        pls = sorted(x for x in (_int(p) for p in values["PL"].split(",")) if x is not None)
        if len(pls) >= 2:
            call.gq, call.gq_from_pl = min(99, pls[1] - pls[0]), True
    strands = None
    if "SB" in values:  # GATK: ref forward, ref reverse, alt forward, alt reverse
        sb = [_int(x) for x in values["SB"].split(",")]
        if len(sb) == 4 and n_alts == 1 and None not in sb:
            strands = tuple(sb)
    elif "ADF" in values and "ADR" in values:  # bcftools -a ADF,ADR: per allele
        f = [_int(x) for x in values["ADF"].split(",")]
        r = [_int(x) for x in values["ADR"].split(",")]
        if len(f) == len(r) == n_alts + 1 and None not in f + r:
            strands = (f[0], r[0], f[alt_number], r[alt_number])
    elif "_INFO_DP4" in values and n_alts == 1:  # bcftools INFO/DP4: ref fwd, ref rev, alt fwd, alt rev
        d4 = [_int(x) for x in values["_INFO_DP4"].split(",")]
        if len(d4) == 4 and None not in d4:
            strands = tuple(d4)
    call.strands = strands
    ad = values.get("AD", "")
    if ad and ad != ".":
        depths = [_int(x) for x in ad.split(",")]
        if len(depths) == n_alts + 1:
            call.ref_reads, call.alt_reads = depths[0], depths[alt_number]
    elif "AO" in values and "RO" in values:  # FreeBayes
        ao = [_int(x) for x in values["AO"].split(",")]
        if len(ao) >= alt_number:
            call.ref_reads, call.alt_reads = _int(values["RO"]), ao[alt_number - 1]
    if call.alt_reads is None and strands is not None:
        call.ref_reads, call.alt_reads = strands[0] + strands[1], strands[2] + strands[3]
    if "AF" in values and (call.alt_reads is None or call.ref_reads is None):
        try:
            af = float(values["AF"].split(",")[alt_number - 1])
            if 0 <= af <= 1:
                call.af = af
        except (ValueError, IndexError):
            pass
    if call.dp is None and call.ref_reads is not None and call.alt_reads is not None:
        call.dp = call.ref_reads + call.alt_reads
    return call


def iter_sample(vcf: VcfFile, sample: int, include_reference: bool = False) -> Iterator[tuple[Variant, Call]]:
    """(variant, call) of one sample, skipping reference and missing calls unless asked."""
    for v in vcf.variants:
        call = v.calls[sample] if sample < len(v.calls) else Call()
        if not include_reference and call.alt_copies == 0 and v.calls:
            continue
        yield v, call
