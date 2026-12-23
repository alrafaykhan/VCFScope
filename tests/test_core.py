"""Offline tests: reading, quality, filters, family analysis, known variants, reports."""

import gzip
from pathlib import Path

import pytest

from vcfscope import analysis, annotate, family, known, quality, regions, report
from vcfscope import vcf as vcfmod
from vcfscope.annotate import Annotation

EXAMPLE = Path(__file__).resolve().parent.parent / "vcfscope" / "examples" / "trio_GRCh38.vcf"

HEADER = """##fileformat=VCFv4.2
##contig=<ID=chr1,length=248956422>
##FORMAT=<ID=GT,Number=1,Type=String,Description="Genotype">
#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tS1
"""


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("VCFSCOPE_HOME", str(tmp_path / "home"))
    quality.reset_lab_thresholds()  # each test starts from the default call-quality rules
    yield
    quality.reset_lab_thresholds()


def make(lines: str, header: str = HEADER) -> vcfmod.VcfFile:
    return vcfmod.read(header + lines)


# ----------------------------------------------------------------------------- reading


def test_build_from_contig_length():
    assert make("").build == "GRCh38"
    hg19 = HEADER.replace("248956422", "249250621")
    assert make("", hg19).build == "GRCh37"
    assert make("", HEADER.replace("##contig=<ID=chr1,length=248956422>\n", "")).build == ""


def test_multiallelic_split_and_trim():
    v = make("chr1\t100\t.\tACT\tA,ACTCT\t50\tPASS\t.\tGT:AD:DP:GQ\t1/2:2,10,12:24:60\n")
    assert [(x.pos, x.ref, x.alt, x.kind) for x in v.variants] == [(100, "ACT", "A", "Deletion"),
                                                                      (100, "A", "ACT", "Insertion")]
    first, second = v.variants
    assert first.multiallelic and first.calls[0].alleles == (1, 2)
    assert first.calls[0].zygosity == "Heterozygous"
    assert (first.calls[0].ref_reads, first.calls[0].alt_reads) == (2, 10)
    assert second.calls[0].alt_reads == 12


def test_trim_shared_suffix():
    v = make("chr1\t200\t.\tCAG\tTAG\t50\tPASS\t.\tGT\t0/1\n")
    assert (v.variants[0].pos, v.variants[0].ref, v.variants[0].alt) == (200, "C", "T")


def test_gzip_and_symbolic_and_gvcf_blocks():
    text = HEADER + (
        "chr1\t10\t.\tA\t<NON_REF>\t.\t.\tEND=500\tGT:DP:GQ:MIN_DP\t0/0:40:99:35\n"
        "chr1\t501\t.\tG\tA,<NON_REF>\t90\tPASS\t.\tGT:AD:DP:GQ\t0/1:20,18,0:38:99\n"
        "chr1\t600\t.\tN\t<DEL>\t90\tPASS\tSVTYPE=DEL\tGT\t0/1\n"
    )
    v = vcfmod.read(gzip.compress(text.encode()))
    assert v.is_gvcf and len(v.variants) == 1 and v.skipped_symbolic == 1
    block = v.reference_call(0, "1", 250)
    assert block is not None and block.dp == 35
    assert v.variants[0].calls[0].alt_reads == 18


def test_not_a_vcf():
    with pytest.raises(vcfmod.VcfError):
        vcfmod.read("hello\nworld\n")


def test_haploid_and_nocall():
    v = make("chr1\t5\t.\tA\tG\t50\tPASS\t.\tGT\t1\nchr1\t6\t.\tA\tG\t50\tPASS\t.\tGT\t./.\n")
    assert v.variants[0].calls[0].zygosity == "Hemizygous"
    assert v.variants[1].calls[0].zygosity == "No call"


# ----------------------------------------------------------------------------- quality


def test_rating():
    v = make("chr1\t5\t.\tA\tG\t50\tPASS\t.\tGT:AD:DP:GQ\t0/1:20,20:40:99\n"
             "chr1\t6\t.\tA\tG\t50\tPASS\t.\tGT:AD:DP:GQ\t0/1:5,1:6:12\n"
             "chr1\t7\t.\tA\tG\t50\tLowQual\t.\tGT:AD:DP:GQ\t0/1:20,20:40:99\n"
             "chr1\t8\t.\tA\tG\t50\tPASS\t.\tGT:AD:DP:GQ\t1/1:10,20:30:99\n")
    levels = [quality.rate(x, x.calls[0]).level for x in v.variants]
    assert levels == ["Good", "Poor", "Poor", "Check"]


def test_example_sample_qc():
    v = vcfmod.read(EXAMPLE.read_bytes(), EXAMPLE.name)
    assert v.build == "GRCh38" and v.samples == ["PROBAND", "MOTHER", "FATHER"]
    proband, father = quality.sample_qc(v, 0), quality.sample_qc(v, 2)
    assert proband.sex.startswith("Female") and father.sex.startswith("Male")
    assert 1.8 < proband.titv < 2.6
    assert proband.poor >= 3


# ----------------------------------------------------------------------------- annotation from the file


def test_vep_csq():
    header = HEADER.replace("#CHROM", '##INFO=<ID=CSQ,Number=.,Type=String,Description="Consequence annotations from '
                            'Ensembl VEP. Format: Allele|Consequence|IMPACT|SYMBOL|Feature|HGVSc|HGVSp|MANE_SELECT">\n#CHROM')
    v = make("chr1\t100\t.\tCA\tC\t50\tPASS\tCSQ=-|intron_variant|MODIFIER|GENE1|ENST1|ENST1:c.1-5del||,"
             "-|frameshift_variant|HIGH|GENE1|ENST2|ENST2:c.10del|ENSP2:p.Lys4fs|NM_1.1\tGT\t0/1\n", header)
    assert annotate.from_file(v) == 1
    a = v.variants[0].annotation
    assert (a.gene, a.transcript, a.hgvs_c, a.consequence, a.effect) == (
        "GENE1", "ENST2", "c.10del", "frameshift_variant", "frameshift")


def test_genebe_row_parsing():
    v = make("chr17\t7674220\t.\tC\tT\t50\tPASS\t.\tGT\t0/1\n")
    row = {"ref": "C", "alt": "T", "gene_symbol": "TP53", "frequency_reference_population": None,
           "clinvar_classification": "pathogenic", "acmg_by_gene": [
               {"transcript": "NM_000546.6", "gene_symbol": "TP53", "verdict": "Pathogenic", "score": 25,
                "criteria": ["PS3", "PM1"], "inheritance_mode": "AD"}],
           "consequences": [
               {"transcript": "ENST1", "consequences": ["missense_variant"], "hgvs_c": "c.1A>G"},
               {"transcript": "NM_000546.6", "mane_select": "MANE_Select", "consequences": ["missense_variant"],
                "hgvs_c": "c.743G>A", "hgvs_p": "p.Arg248Gln", "exon_rank": 7, "exon_count": 11,
                "gene_symbol": "TP53"}]}
    a = annotate.from_genebe_row(row, "GRCh38", v.variants[0])
    assert (a.transcript, a.hgvs_c, a.exon, a.acmg_label, a.clinvar, a.gnomad_af) == (
        "NM_000546.6", "c.743G>A", "7/11", "Pathogenic (25)", "Pathogenic", 0.0)


def test_genebe_mocked(monkeypatch):
    v = make("chr1\t5\t.\tA\tG\t50\tPASS\t.\tGT\t0/1\nchr1\t6\t.\tA\tG\t50\tPASS\t.\tGT\t0/1\n")
    monkeypatch.setattr(annotate, "_post", lambda url, body, timeout=120: {"variants": [
        {"ref": "A", "alt": "G", "consequences": [{"gene_symbol": "X1", "consequences": ["missense_variant"]}]},
        {"ref": "C", "alt": "G"}]})  # second answer has another reference base: must be ignored
    annotate.genebe(v.variants, "GRCh38")
    assert v.variants[0].annotation.gene == "X1"
    assert v.variants[1].annotation.acmg_text == "No GeneBe result" and not v.variants[1].annotation.gene


# ----------------------------------------------------------------------------- filters and family


def _annotated_example():
    v = vcfmod.read(EXAMPLE.read_bytes(), EXAMPLE.name)
    clinical = {
        ("17", 7674220): Annotation(source="t", gene="TP53", consequence="missense_variant", gnomad_af=7e-6,
                                    clinvar="Pathogenic", acmg_class="Pathogenic", acmg_score=25),
        ("7", 117559590): Annotation(source="t", gene="CFTR", consequence="inframe_deletion", gnomad_af=0.012,
                                     clinvar="Pathogenic", acmg_class="Pathogenic"),
        ("7", 117587778): Annotation(source="t", gene="CFTR", consequence="stop_gained", gnomad_af=0.0004,
                                     clinvar="Pathogenic", acmg_class="Pathogenic"),
        ("1", 11796321): Annotation(source="t", gene="MTHFR", consequence="missense_variant", gnomad_af=0.32,
                                    acmg_class="Benign"),
    }
    for x in v.variants:
        x.annotation = clinical.get((x.chrom, x.pos), Annotation(source="t", consequence="intron_variant",
                                                                 gnomad_af=0.2))
    return v


def test_family_patterns():
    v = _annotated_example()
    rows = analysis.build_rows(v, 0)
    family.annotate(rows, v, family.Trio(0, 1, 2))
    fits = {(r.variant.chrom, r.variant.pos): r.inheritance for r in rows}
    assert family.DE_NOVO in fits[("17", 7674220)]
    assert family.COMPOUND_HET in fits[("7", 117559590)] and family.COMPOUND_HET in fits[("7", 117587778)]
    assert family.HOM_RECESSIVE in fits[("1", 11796321)]
    assert family.guess_trio(v).proband == 0


def test_filters_keep_clinvar_pathogenic():
    v = _annotated_example()
    rows = analysis.build_rows(v, 0)
    shown = analysis.apply(rows, analysis.Filters(max_af=0.01, effects="Protein-altering and splice"))
    genes = sorted(r.gene for r in shown)
    assert genes == ["CFTR", "CFTR", "TP53"]  # CFTR p.Phe508del (1.2%) kept as ClinVar pathogenic
    assert analysis.sort_key(shown[0]) <= analysis.sort_key(shown[-1])
    assert not analysis.apply(rows, analysis.Filters(max_af=0.01, effects="Protein-altering only",
                                                     keep_clinvar_plp=False, clinvar_plp=True, genes=["MTHFR"]))


# ----------------------------------------------------------------------------- known variants and regions


def test_known_variants():
    text = HEADER + (
        "chr1\t10\t.\tA\t<NON_REF>\t.\t.\tEND=500\tGT:DP:GQ:MIN_DP\t0/0:40:99:35\n"
        "chr1\t501\t rs1\tG\tA,<NON_REF>\t90\tPASS\t.\tGT:AD:DP:GQ\t1/1:0,30,0:30:99\n"
    ).replace(" rs1", "rs1")
    v = vcfmod.read(text)
    calls = known.genotype(v, 0, ["1-501-G-A", "chr1:300 A>G", "1-9000-C-T", "rs1", "1-501-T-A", "nonsense"])
    assert [c.result for c in calls] == ["Homozygous", "Not present", "Not called", "Homozygous", "Check",
                                         "Not checked"]


def test_bed_and_regionset():
    rs = regions.parse_bed("chr1\t99\t200\tG1\nchr1\t150\t300\tG2\nchr2\t0\t10\tG3\n")
    assert rs.contains("1", 100) and not rs.contains("1", 99)
    assert sorted(rs.names_at("chr1", 160)) == ["G1", "G2"]
    assert rs.names_at("1", 250) == ["G2"] and rs.names_at("2", 10) == ["G3"]
    assert regions.parse_gene_list("brca1, BRCA2;tp53\nBRCA1") == ["BRCA1", "BRCA2", "TP53"]


def test_gene_positions_from_summary():
    doc = {"locationhist": [
        {"assemblyaccver": "GCF_000001405.40", "chraccver": "NC_000017.11", "chrstart": 43170326, "chrstop": 43044294},
        {"assemblyaccver": "GCF_000001405.25", "chraccver": "NC_000017.10", "chrstart": 41277499, "chrstop": 41196311},
    ]}
    pos = regions._positions_from_summary(doc)
    assert pos["GRCh38"] == ["17", 43044295, 43170327] and pos["GRCh37"][0] == "17"


# ----------------------------------------------------------------------------- reports and command line


def test_reports(tmp_path):
    v = _annotated_example()
    rows = analysis.build_rows(v, 0)
    family.annotate(rows, v, family.Trio(0, 1, 2))
    shown = analysis.apply(rows, analysis.Filters(max_af=0.01))
    info = report.info_from(v, 0, filters=analysis.Filters(max_af=0.01), family="mother: MOTHER, father: FATHER")
    qc = quality.sample_qc(v, 0)
    pdf = report.pdf_report(shown, info, qc, known.genotype(v, 0, ["17-7674220-C-T"]))
    assert pdf[:4] == b"%PDF" and len(pdf) > 3000
    assert report.to_delimited(shown).count("\n") == len(shown) + 1
    assert report.to_excel(shown, qc)[:2] == b"PK"
    assert '"variants"' in report.to_json(shown, info, qc)


def test_cli_offline(tmp_path, capsys):
    from vcfscope.cli import main

    out = tmp_path / "out.tsv"
    pdf = tmp_path / "r.pdf"
    assert main(["run", str(EXAMPLE), "--no-annotate", "--mother", "MOTHER", "--father", "FATHER",
                 "--out", str(out), "--report", str(pdf), "--known", "17-7674220-C-T"]) == 0
    assert pdf.read_bytes()[:4] == b"%PDF"
    assert "De novo" in out.read_text()
    assert main(["qc", str(EXAMPLE)]) == 0
    assert "Female (likely)" in capsys.readouterr().out
    assert main(["batch", str(EXAMPLE), "--no-annotate", "--out", str(tmp_path / "all.tsv")]) == 0
    assert {"PROBAND", "MOTHER", "FATHER"} <= set(l.split("\t")[1] for l in (tmp_path / "all.tsv").read_text().splitlines()[1:])


# ----------------------------------------------------------------------------- large files


def test_streaming_sources_and_upload_left_open(tmp_path):
    import io as _io

    gz = tmp_path / "x.vcf.gz"
    gz.write_bytes(gzip.compress(EXAMPLE.read_bytes()))
    from_path = vcfmod.read(gz)
    from_bytes = vcfmod.read(EXAMPLE.read_bytes())
    upload = _io.BytesIO(gzip.compress(EXAMPLE.read_bytes()))
    from_upload = vcfmod.read(upload)
    assert len(from_path.variants) == len(from_bytes.variants) == len(from_upload.variants) == 344
    assert not upload.closed and len(vcfmod.read(upload).variants) == 344  # the app reads an upload twice
    assert vcfmod.read_header(EXAMPLE).samples == ["PROBAND", "MOTHER", "FATHER"]


def test_load_keeps_panel_but_counts_whole_file():
    full = quality.sample_qc(vcfmod.read(EXAMPLE), 0)
    panel = regions.parse_bed("chr17\t7600000\t7700000\tTP53\n")
    part = quality.load(EXAMPLE, keep=panel.contains)
    assert 0 < len(part.variants) < 60 and part.skipped_outside > 250
    qc = quality.sample_qc(part, 0)
    assert (qc.variants, qc.het, qc.hom, qc.sex) == (full.variants, full.het, full.hom, full.sex)
    assert qc.median_dp == full.median_dp and sum(qc.ab_histogram) > 100 and qc.per_chromosome["17"] > 0
    scanned = quality.scan(EXAMPLE)
    assert scanned.variants == [] and quality.sample_qc(scanned, 2).sex.startswith("Male")


def test_known_targets_kept_outside_panel():
    spots, ids = known.targets(["7-117559590-ATCT-A", "rs123", "nonsense"], "GRCh38")
    assert ids == {"rs123"} and spots.contains("7", 117559590)
    panel = regions.parse_bed("chr17\t7600000\t7700000\tTP53\n")
    v = vcfmod.read(EXAMPLE, keep=lambda c, a, b: panel.contains(c, a, b) or spots.contains(c, a, b))
    assert known.genotype(v, 0, ["7-117559590-ATCT-A"])[0].result == "Heterozygous"


def test_median_from_counts():
    from collections import Counter

    assert quality._median(Counter({1: 1, 2: 1, 10: 1})) == 2
    assert quality._median(Counter({1: 2, 3: 2})) == 2
    assert quality._median(Counter()) is None


def test_compact_variants():
    v = vcfmod.read(EXAMPLE)
    a, b = v.variants[0], v.variants[1]
    assert a.chrom is b.chrom and a.filters is b.filters  # shared, not copied
    assert a.info_text == ""  # only VEP/snpEff annotations of INFO are kept


# ----------------------------------------------------------------------------- bcftools output


BCFTOOLS = """##fileformat=VCFv4.2
##contig=<ID=chr2,length=243199373>
##contig=<ID=chr1,length=249250621>
#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tbam/s1.bam
chr2\t100\t.\tT\tG\t5.7\t.\tDP=2;AC=2;AN=2;DP4=0,0,0,2;MQ=60\tGT:PL\t1/1:34,6,0
chr2\t200\t.\tCGGG\tCGGGG\t142\t.\tINDEL;IDV=74;DP=155;AC=1;AN=2;DP4=34,47,74,0;MQ=59\tGT:PL\t0/1:176,0,88
chr2\t300\t.\tT\tC\t228\t.\tDP=319;AC=2;AN=2;DP4=0,1,222,95;MQ=59\tGT:PL\t1/1:255,255,0
"""


def test_bcftools_info_depth_pl_and_strand_bias():
    v = vcfmod.read(BCFTOOLS)
    assert v.build == "GRCh37"
    low, dup, good = v.variants
    assert (dup.pos, dup.ref, dup.alt) == (200, "C", "CG")
    assert (good.calls[0].dp, good.calls[0].alt_reads, good.calls[0].ref_reads, good.calls[0].gq) == (319, 317, 1, 99)
    assert good.calls[0].strands == (0, 1, 222, 95) and good.calls[0].gq_from_pl
    levels = {x.pos: quality.rate(x, x.calls[0]) for x in v.variants}
    assert levels[300].level == "Good"
    assert levels[200].level == "Check" and "strand bias" in levels[200].notes[0]
    assert levels[100].level == "Poor"  # 2 reads, GQ 6 from PL


def test_strand_bias_needs_both_strands_in_reference():
    # amplicon data: all reads on one strand, reference too: not flagged
    text = BCFTOOLS.splitlines()[:4] + ["chr2\t400\t.\tA\tG\t200\t.\tDP=100;DP4=50,0,50,0\tGT:PL\t0/1:200,0,200"]
    v = vcfmod.read("\n".join(text) + "\n")
    assert quality.rate(v.variants[0], v.variants[0].calls[0]).level == "Good"


# ----------------------------------------------------------------------------- batch and lab quality rules


def test_batch_many_files_and_samples(tmp_path, monkeypatch):
    from vcfscope import batch

    (tmp_path / "b.vcf").write_text(BCFTOOLS)
    calls = []

    def fake_genebe(variants, build, limit=0, progress=None):
        calls.append(len(variants))
        for x in variants:
            x.annotation = Annotation(source="GeneBe", gene="G", consequence="missense_variant", gnomad_af=0.0)
        return ""

    monkeypatch.setattr(annotate, "genebe", fake_genebe)
    res = batch.run([("trio.vcf", EXAMPLE), ("b.vcf", tmp_path / "b.vcf"), ("bad.vcf", b"hello\nworld\n")],
                    do_annotate=True, known_queries=["17-7674220-C-T"])
    assert calls
    assert [s.label for s in res.samples] == ["PROBAND", "MOTHER", "FATHER", "bam/s1.bam"]
    assert res.skipped and res.skipped[0][0] == "bad.vcf"
    f = analysis.Filters(pass_only=False)
    summary = batch.summary_rows(res, f)
    assert summary[3]["Build"] == "GRCh37" and summary[0]["Sex"] == "Female"
    assert batch.known_matrix(res)[0]["17-7674220-C-T"] == "Heterozygous"
    assert batch.variants_table(res, f).count("\n") == sum(len(s.rows) for s in res.samples) + 1
    import io
    import zipfile

    names = zipfile.ZipFile(io.BytesIO(batch.reports_zip(res, f))).namelist()
    assert len(names) == 4 and names[3] == "bam_s1.bam_report.pdf"
    assert batch.excel(res, f)[:2] == b"PK"


def test_lab_quality_rules(tmp_path):
    from vcfscope import labsettings

    v = vcfmod.read(BCFTOOLS)
    good = v.variants[2]  # 319 reads, GQ 99
    assert quality.rate(good, good.calls[0]).level == "Good"
    settings = labsettings.load()
    settings["quality"] = {"min_dp_check": 400}
    labsettings.save(settings)
    quality.reset_lab_thresholds()
    try:
        r = quality.rate(good, good.calls[0])
        assert r.level == "Check" and "read depth 319 < 400" in r.notes[0]
        assert not quality.lab_thresholds().is_default()
        assert "below 400" in " ".join(quality.lab_thresholds().describe())
    finally:
        quality.reset_lab_thresholds()


def test_quality_filter():
    v = vcfmod.read(BCFTOOLS)
    rows = analysis.build_rows(v, 0)
    assert [r.variant.pos for r in analysis.apply(rows, analysis.Filters(pass_only=False, quality=["Good"]))] == [300]


def test_header_of_a_gvcf_does_not_make_a_gvcf():
    """A VCF genotyped from gVCFs keeps their header lines, but does not say which positions are reference."""
    text = ("##fileformat=VCFv4.2\n##GVCFBlock0-1=minGQ=0(inclusive),maxGQ=1(exclusive)\n"
            "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tS\nchr1\t5\t.\tA\tG\t50\tPASS\t.\tGT\t0/1\n")
    assert not vcfmod.read(text.encode()).is_gvcf


def test_only_the_chosen_people_are_read():
    names = [f"P{i}" for i in range(50)]
    calls = ["0/1" if i in (7, 30) else "0/0" for i in range(50)]
    calls[30] = "1/1"
    text = ("##fileformat=VCFv4.2\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\t" + "\t".join(names)
            + "\nchr1\t5\t.\tA\tG\t50\tPASS\t.\tGT\t" + "\t".join(calls) + "\n")
    v = quality.load(text.encode(), samples=[30, 7])
    assert v.samples == ["P30", "P7"] and [c.zygosity for c in v.variants[0].calls] == ["Homozygous", "Heterozygous"]
    assert quality.sample_qc(v, 0).variants == 1


def test_weak_calls_do_not_hide_the_sex():
    """DeepVariant keeps weak heterozygous calls on a male's chromosome X."""
    head = "##fileformat=VCFv4.2\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tS\n"
    good = [f"chrX\t{50_000_000 + i}\t.\tA\tG\t60\tPASS\t.\tGT:GQ:DP:AD\t1/1:60:40:0,40\n" for i in range(40)]
    weak = [f"chrX\t{60_000_000 + i}\t.\tA\tG\t3\tPASS\t.\tGT:GQ:DP:AD\t0/1:3:6:4,2\n" for i in range(30)]
    qc = quality.sample_qc(quality.load((head + "".join(good + weak)).encode()), 0)
    assert qc.sex.startswith("Male") and qc.x_het == 0


def test_reference_blocks_outside_the_regions_are_counted_but_not_kept():
    head = "##fileformat=VCFv4.2\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tS\n"
    body = "".join(f"chr1\t{p}\t.\tA\t{alt}\t.\tPASS\tEND={p + 99}\tGT:DP:GQ\t0/0:30:60\n"
                   for p, alt in ((1, "<NON_REF>"), (101, "<*>"), (901, "<NON_REF>")))
    v = vcfmod.read((head + body).encode(), keep=lambda c, a, b: c == "1" and a <= 150 <= b)
    assert v.records == 3 and v.is_gvcf and len(v.ref_blocks[0]["1"]) == 1
    assert v.reference_call(0, "chr1", 150).gq == 60 and v.reference_call(0, "chr1", 950) is None


def _gvcf(n_variants: int, blocks_each: int) -> bytes:
    lines = ["##fileformat=VCFv4.2\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tS\n"]
    pos = 1000
    for _ in range(n_variants):
        for _ in range(blocks_each):
            lines.append(f"chr1\t{pos}\t.\tA\t<NON_REF>\t.\tPASS\tEND={pos + 9}\tGT:DP:GQ\t0/0:30:60\n")
            pos += 10
        lines.append(f"chr1\t{pos}\t.\tA\tG,<NON_REF>\t60\tPASS\t.\tGT:AD:DP:GQ\t0/1:15,15,0:30:99\n")
        pos += 10
    return "".join(lines).encode()


def test_reference_blocks_do_not_make_an_exome_a_genome():
    """An exome gVCF has far more reference blocks than variants: only the variants decide."""
    v = quality.load(_gvcf(20, 10), max_kept=50, max_blocks=100)
    assert len(v.variants) == 20 and not v.partial and v.is_gvcf and v.records == 220
    assert v.blocks_dropped and not v.ref_blocks
    v = quality.load(_gvcf(20, 10), max_kept=50, max_blocks=200)     # exactly at the limit: all kept
    assert not v.blocks_dropped and v.n_blocks == 200


def test_more_variants_than_the_limit_is_a_genome():
    data = _gvcf(60, 2)
    v = quality.load(data, max_kept=50, max_blocks=1000)
    assert v.partial and v.variants == [] and v.ref_blocks == {} and v.records == 180
    assert quality.sample_qc(v, 0).variants == 60                    # the quality figures cover the whole file
    assert quality.load(data, max_kept=50, stop_when_full=True).records < 180


def test_blocks_kept_only_at_the_known_variants():
    spots, _ = known.targets(["1-1015-A-T"], "GRCh38")
    v = quality.load(_gvcf(20, 10), keep_blocks=spots.contains)
    assert len(v.variants) == 20 and v.n_blocks == 1
    assert known.genotype(v, 0, ["1-1015-A-T"])[0].result == "Not present"
