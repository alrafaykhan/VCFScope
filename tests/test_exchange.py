"""Integration checks that use synthetic local files only."""
import gzip
import io
import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from vcfscope import analysis, annotate, cli, exchange, offline, report, vcf


def test_reference_indexes_merge_and_reject_wrong_build(tmp_path, monkeypatch):
    monkeypatch.setenv("VCFSCOPE_HOME", str(tmp_path))
    header = "##reference=GRCh38\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n"
    file = tmp_path / "source.vcf.gz"

    def install(kind, line, build="GRCh38"):
        file.write_bytes(gzip.compress((header + line + "\n").encode()))
        return cli.main(["import-vcf", kind, str(file), "--build", build, "--source", "demo", "--replace"])

    assert install("clinvar", "1\t5\t.\tA\tC\t.\tPASS\tCLNSIG=Likely_benign;GENEINFO=DEMO:1") == 0
    row = "chr1\t5\t.\tA\tC,G\t.\tPASS\tAF=0,0.3"
    assert install("gnomad", row) == 0
    assert install("gnomad", row, "GRCh37") == 2
    assert install("gnomad", row.replace("0.3", "1.3")) == 2
    variants = vcf.read(header + row + "\n").variants
    assert offline.apply(variants, "GRCh37") == 0
    assert offline.apply(variants, "GRCh38") == 2
    first, second = (v.annotation for v in variants)
    assert first.clinvar == "Likely benign" and first.gene == "DEMO" and first.gnomad_af == 0
    assert second.gnomad_af == 0.3 and not second.clinvar


def test_hpo_overlap():
    text = "gene_symbol\thpo_id\nDEMO\tHP:0001250\nDEMO\tHP:0001250\nEXTRA\tHP:0001250\n"
    assert exchange.phenotype_matches(io.StringIO(text), "HP:0001250", {"DEMO"}) == [
        {"Gene": "DEMO", "Matched terms": 1, "HPO IDs": "HP:0001250"}]
    with pytest.raises(ValueError):
        exchange.phenotype_matches(io.StringIO(text), "HP:123", {"DEMO"})


def test_sam_pileup():
    sam = "r1\t16\tchr1\t50\t40\t1S2M1I1M1D1M\t*\t0\t0\tACGTAC\t*\n"
    assert exchange.pileup(io.StringIO(sam), "1", 50, 54) == [("-", 40, ["C", "G+T", "A", "-", "C"])]
    assert exchange.pileup(io.StringIO(sam), "1", 50, 54, 45) == []
    with pytest.raises(ValueError):
        exchange.aligned_sequence(1, "10M", "A", 1, 10)


def test_handoffs():
    example = Path(__file__).resolve().parents[1] / "vcfscope/examples/trio_GRCh38.vcf"
    rows = analysis.build_rows(vcf.read(example), 0)
    rows[0].variant.annotation = annotate.Annotation(transcript="NM_1", hgvs_c="c.10A>G")
    assert exchange.sanger_queries(rows) == {"NM_1": ["c.10A>G"]}
    info = report.ReportInfo(sample="S", patient="PRIVATE")
    accession = exchange.accession(io.StringIO("sample,accession\nS,X-2\n"), "S")
    payload = exchange.lims_payload(info, rows[:1], accession)
    assert "PRIVATE" not in payload and json.loads(payload)["accession"] == "X-2"
    with pytest.raises(ValueError):
        exchange.accession(io.StringIO("sample,accession\nS,X\nS,Y\n"), "S")


@pytest.mark.parametrize("role,count", [("viewer", 1), ("reviewer", 3), ("admin", 5), ("unknown", 0)])
def test_role_navigation(monkeypatch, tmp_path, role, count):
    class Identity(dict):
        is_logged_in = True
    monkeypatch.setattr("streamlit.user", Identity(sub="alice"))
    monkeypatch.setenv("VCFSCOPE_ROLES", json.dumps({"alice": role}))
    monkeypatch.setenv("VCFSCOPE_HOME", str(tmp_path))
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "vcfscope/app.py"), default_timeout=30).run()
    assert not app.exception
    if count:
        assert len(app.radio(key="mode").options) == count
    else:
        assert app.error and not app.radio
