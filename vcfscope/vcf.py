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

import gzip
import io
import re
from dataclasses import dataclass, field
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
    fields: dict = field(default_factory=dict)

    @property
    def called(self) -> bool:
        return bool(self.alleles) and all(a is not None for a in self.alleles)

    @property
    def alt_copies(self) -> int:
        return sum(1 for a in self.alleles if a == 1)

    @property
    def zygosity(self) -> str:
        """Heterozygous, Homozygous, Hemizygous, Reference, Other allele or No call."""
        if not self.alleles or all(a is None for a in self.alleles):
            return "No call"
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
        if self.alt_reads is None:
            return None
        total = (self.ref_reads or 0) + self.alt_reads
        if "AF" in self.fields and total == 0:
            try:
                return float(self.fields["AF"].split(",")[0])
            except ValueError:
                return None
        return self.alt_reads / total if total else None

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
    info_text: str = ""
    calls: list = field(default_factory=list)  # one Call per sample, in VcfFile.samples order
    raw_chrom: str = ""
    raw_pos: int = 0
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

    def sample_index(self, sample: str | int | None) -> int:
        if sample is None or sample == "":
            return 0
        if isinstance(sample, int):
            return sample
        if sample not in self.samples:
            raise VcfError(f"sample {sample!r} is not in the file; samples: {', '.join(self.samples)}")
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


def _open_text(data: bytes | str) -> io.TextIOBase:
    if isinstance(data, str):
        return io.StringIO(data)
    if data[:2] == b"\x1f\x8b":
        try:
            data = gzip.decompress(data)
        except (OSError, EOFError) as ex:
            raise VcfError("the compressed file is damaged or incomplete") from ex
    return io.StringIO(data.decode("utf-8", errors="replace"))


def _trim(pos: int, ref: str, alt: str) -> tuple[int, str, str]:
    """Minimal representation: shared trailing bases, then shared leading bases, removed (one kept for indels)."""
    while len(ref) > 1 and len(alt) > 1 and ref[-1] == alt[-1]:
        ref, alt = ref[:-1], alt[:-1]
    while len(ref) > 1 and len(alt) > 1 and ref[0] == alt[0]:
        ref, alt, pos = ref[1:], alt[1:], pos + 1
    return pos, ref, alt


def _int(value: str) -> int | None:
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


def read(
    data: bytes | str,
    name: str = "",
    keep: Callable[[str, int, int], bool] | None = None,
    pass_only: bool = False,
    max_variants: int | None = None,
) -> VcfFile:
    """Read a VCF/gVCF. `keep(chrom, start, end)` restricts the variants kept (e.g. to a gene panel)."""
    vcf = VcfFile(name=name)
    stream = _open_text(data)
    header_seen = False
    n_samples = 0
    for line_no, line in enumerate(stream, 1):
        line = line.rstrip("\r\n")
        if not line:
            continue
        if line.startswith("##"):
            vcf.meta.append(line)
            if line.startswith("##INFO=<ID=CSQ,"):
                vcf.csq_fields = _parse_header_fields(line)
            elif line.startswith("##INFO=<ID=ANN,"):
                vcf.ann_fields = _parse_header_fields(line)
            elif line.startswith("##source="):
                vcf.source = vcf.source or line[9:]
            elif line.startswith("##GVCFBlock") or "<NON_REF>" in line:
                vcf.is_gvcf = True
            continue
        if line.startswith("#CHROM"):
            columns = line[1:].split("\t")
            if len(columns) < 8:
                raise VcfError("the #CHROM header line has fewer than 8 columns; is the file tab-separated?")
            vcf.samples = columns[9:]
            n_samples = len(vcf.samples)
            header_seen = True
            continue
        if not header_seen:
            if line_no == 1 and not line.startswith("#"):
                raise VcfError("this does not look like a VCF file: it should start with ##fileformat=VCF")
            continue
        parts = line.split("\t")
        if len(parts) < 8:
            vcf.warnings.append(f"line {line_no}: fewer than 8 columns, skipped")
            continue
        vcf.records += 1
        _read_record(vcf, parts, line_no, n_samples, keep, pass_only)
        if max_variants and len(vcf.variants) >= max_variants:
            vcf.warnings.append(f"only the first {max_variants:,} variants were read")
            break
    if not header_seen:
        raise VcfError("no #CHROM header line was found: this does not look like a VCF file")
    vcf.build, vcf.build_reason = detect_build(vcf.meta)
    if vcf.ref_blocks:
        vcf.is_gvcf = True
        for per_sample in vcf.ref_blocks.values():
            for blocks in per_sample.values():
                blocks.sort(key=lambda b: b.start)
    return vcf


def _read_record(vcf: VcfFile, parts: list, line_no: int, n_samples: int, keep, pass_only: bool) -> None:
    raw_chrom, raw_pos, vid, ref, alt_text, qual, filt, info = parts[:8]
    chrom = norm_chrom(raw_chrom)
    try:
        pos = int(raw_pos)
    except ValueError:
        vcf.warnings.append(f"line {line_no}: position {raw_pos!r} is not a number, skipped")
        return
    ref = ref.upper()
    alts = alt_text.split(",") if alt_text not in ("", ".") else []
    filters = tuple(filt.split(";")) if filt not in ("",) else ()
    fmt = parts[8].split(":") if len(parts) > 8 else []
    sample_cols = parts[9 : 9 + n_samples]

    real_alts = [a for a in alts if a not in SYMBOLIC_REF_ALTS]
    if not real_alts:
        # gVCF reference block (or a site with no ALT): remember it per sample
        end = pos
        for part in info.split(";"):
            if part.startswith("END="):
                end = _int(part[4:]) or pos
        for s, col in enumerate(sample_cols):
            values = dict(zip(fmt, col.split(":")))
            dp = _int(values.get("MIN_DP", values.get("DP", "")))
            gq = _int(values.get("GQ", ""))
            gt = values.get("GT", "")
            if gt and any(ch not in "0/|." for ch in gt):
                continue
            vcf.ref_blocks.setdefault(s, {}).setdefault(chrom, []).append(RefBlock(pos, end, dp, gq))
        return
    if pass_only and filters not in ((), ("PASS",), (".",)):
        vcf.skipped_filtered += len(real_alts)
        return
    try:
        qual_value = float(qual) if qual not in (".", "") else None
    except ValueError:
        qual_value = None

    # per-sample values shared by all ALTs
    sample_values = [dict(zip(fmt, col.split(":"))) for col in sample_cols]
    for alt_number, alt in enumerate(alts, 1):
        if alt in SYMBOLIC_REF_ALTS:
            continue
        alt = alt.upper()
        if alt.startswith("<") or alt == "*" or "[" in alt or "]" in alt or not re.fullmatch(r"[ACGTN]+", alt):
            vcf.skipped_symbolic += 1
            continue
        tpos, tref, talt = _trim(pos, ref, alt)
        if keep is not None and not keep(chrom, tpos, tpos + len(tref) - 1):
            vcf.skipped_outside += 1
            continue
        calls = [_call(values, alt_number, len(alts)) for values in sample_values]
        vcf.variants.append(Variant(
            chrom=chrom, pos=tpos, ref=tref, alt=talt, id=vid, qual=qual_value, filters=filters, info_text=info,
            calls=calls, raw_chrom=raw_chrom, raw_pos=pos, multiallelic=len(real_alts) > 1, line=line_no,
        ))


def _call(values: dict, alt_number: int, n_alts: int) -> Call:
    gt = values.get("GT", "")
    phased = "|" in gt
    alleles = []
    for a in re.split(r"[/|]", gt) if gt else []:
        if a in (".", ""):
            alleles.append(None)
        else:
            n = _int(a)
            alleles.append(0 if n == 0 else (1 if n == alt_number else 2))
    call = Call(alleles=tuple(alleles), phased=phased, dp=_int(values.get("DP", "")), gq=_int(values.get("GQ", "")),
                fields=values)
    ad = values.get("AD", "")
    if ad and ad != ".":
        depths = [_int(x) for x in ad.split(",")]
        if len(depths) == n_alts + 1 and all(d is not None for d in depths):
            call.ref_reads, call.alt_reads = depths[0], depths[alt_number]
        elif len(depths) == 2 and n_alts == 1:
            call.ref_reads, call.alt_reads = depths
    elif "AO" in values and "RO" in values:  # FreeBayes
        ao = [_int(x) for x in values["AO"].split(",")]
        if len(ao) >= alt_number:
            call.ref_reads, call.alt_reads = _int(values["RO"]), ao[alt_number - 1]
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
