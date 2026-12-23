"""Offline regression tests for review, consent and reporting."""

import io
import json
from pathlib import Path

import pytest
from openpyxl import load_workbook
from streamlit.testing.v1 import AppTest

from vcfscope import SOURCE_ID, analysis, annotate, batch, cli, family, history, known, labsettings, quality, regions, report, variant_table, vcf

APP = Path(__file__).resolve().parents[1] / "vcfscope" / "app.py"
EXAMPLE = APP.parent / "examples" / "trio_GRCh38.vcf"
HEADER = "##fileformat=VCFv4.2\n##reference=GRCh38\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO"


@pytest.fixture(autouse=True)
def local(tmp_path, monkeypatch):
    monkeypatch.setenv("VCFSCOPE_HOME", str(tmp_path))
    quality.reset_lab_thresholds()
    monkeypatch.setattr("urllib.request.urlopen", lambda *a, **kw: pytest.fail("unexpected network request"))
    yield
    quality.reset_lab_thresholds()


def single(gt, depths="12,8", af="."):
    return vcf.read(f"{HEADER}\tFORMAT\tS1\n1\t10\trs42\tA\tC\t60\tPASS\t.\tGT:AD:AF\t{gt}:{depths}:{af}\n")


@pytest.mark.parametrize("gt", ["0/.", "1/.", ".|1", "./0"])
def test_partial_calls(gt):
    v = single(gt)
    c = v.variants[0].calls[0]
    assert not c.called and c.zygosity == "Partial call"
    assert quality.rate(v.variants[0], c).level == "Check"
    assert known.genotype(v, 0, ["rs42"])[0].result == "Check"
    assert quality.sample_qc(v, 0).het == 0
    assert len(analysis.build_rows(v, 0)) == int("1" in gt)


def test_partial_family_and_reference_block():
    v = vcf.read(f"{HEADER}\tFORMAT\tP\tM\tF\n"
                 "1\t10\t.\tA\tC\t60\tPASS\t.\tGT\t1/.\t0/1\t0/0\n"
                 "1\t11\t.\tG\t<NON_REF>\t.\t.\tEND=30\tGT:DP\t0/.:50\t./.:50\t0|0:50\n")
    rows = analysis.build_rows(v, 0)
    family.annotate(rows, v, family.Trio(0, 1, 2))
    assert not rows[0].inheritance
    assert [known.genotype(v, i, ["1-20-A-G"])[0].result for i in range(3)] == [
        "Not called", "Not called", "Not present"]


@pytest.mark.parametrize("depths,af,expected", [
    (".,8", ".", None), ("8,.", ".", None), ("0,8", ".", 1), ("8,0", ".", 0),
    (".,8", "0.2", 0.2), ("0,0", ".", None), (".", "nan", None), (".", "1.5", None),
])
def test_incomplete_counts(depths, af, expected):
    row = analysis.build_rows(single("0/1", depths, af), 0)[0]
    assert row.call.allele_fraction == expected
    assert row.to_dict()["allele_fraction"] == expected


def test_site_only_and_invalid_sample_data():
    site = "1\t10\t.\tA\tC\t60\tPASS\t."
    v = vcf.read(f"{HEADER}\n{site}\n")
    assert analysis.build_rows(v, 0)[0].call.zygosity == "No call"
    q = quality.sample_qc(v, 0)
    assert q.check == 1 and q.hom == 0
    with pytest.raises(vcf.VcfError, match="columns"):
        vcf.read(f"{HEADER}\tFORMAT\tS1\tS2\n{site}\tGT\t0/1\n")
    with pytest.raises(vcf.VcfError, match="unique"):
        vcf.read(f"{HEADER}\tFORMAT\tS1\tS1\n{site}\tGT\t0/1\t0/0\n")
    with pytest.raises(vcf.VcfError, match="invalid genotype"):
        single("0/2")


def test_cli_offline_search_and_metadata(tmp_path):
    out = tmp_path / "result.json"
    args = ["run", str(EXAMPLE), "--search", "CHR17:7674220", "--format", "json", "--out", str(out)]
    assert cli.main(args) == 0
    data = json.loads(out.read_text())
    assert data["reported_variants"] == len(data["variants"]) == 1
    assert data["source_id"] == SOURCE_ID
    assert data["filter_settings"]["search"] == "CHR17:7674220"
    assert data["quality_thresholds"]["min_dp_check"] == 15
    assert data["annotation_sources"] == {"Unannotated": 1}
    for option in (["--known", "NM_000546.6:c.743G>A"], ["--genes", "TP53"]):
        with pytest.raises(SystemExit) as error:
            cli.main(args + option)
        assert error.value.code == 2


def test_history_opt_in_and_report_consistency():
    assert not history.enabled()
    labsettings.save({"keep_history": True})
    assert history.enabled()
    v = single("1/.")
    rows = analysis.apply(analysis.build_rows(v, 0), analysis.PRESETS["Needs review"])
    assert len(rows) == 1
    info = report.info_from(v, 0, filters=analysis.PRESETS["Needs review"])
    book = load_workbook(io.BytesIO(report.to_excel(rows, info=info)))
    metadata = dict(book["Analysis"].values)
    assert metadata["source_id"] == SOURCE_ID and metadata["date"] == info.generated_at
    assert json.loads(metadata["filter_settings"])["quality"] == ["Check", "Poor"]
    assert book["Variants"].max_row == 2


def test_batch_offline_build_guard():
    panel = regions.parse_bed("chr17\t7674219\t7674220\tA\n")
    sources = [(EXAMPLE.name, EXAMPLE)]
    result = batch.run(sources, panel=panel, build="GRCh37")
    assert not result.samples and "GRCh38" in result.skipped[0][1]
    result = batch.run(sources, panel=panel, build="GRCh38")
    assert len(result.samples) == 3
    assert result.samples[0].rows[0].a.source == ""


def test_review_session(monkeypatch):
    calls = []

    def fake_gene_be(variants, build, **kwargs):
        calls.append(build)
        variants[0].annotation = annotate.Annotation(source="GeneBe", gene="TEST")
        return ""

    monkeypatch.setattr(annotate, "genebe", fake_gene_be)
    app = AppTest.from_file(str(APP), default_timeout=60).run()

    def click(label):
        next(button for button in app.button if button.label == label).click().run()
        assert not app.exception

    click("Try the example")
    assert not any('GeneBe' in t.label for t in app.toggle)  # GeneBe annotation is always on: no switch
    click("Analyse")
    assert len(app.get("download_button")) == 4 and calls == ["GRCh38"]
    app.text_input(key="variant_search").set_value("chr17:7674220").run()
    assert len(app.dataframe[0].value) == 1
    app.text_area(key="single_known").set_value("NM_000546.6:c.743G>A").run()
    assert not app.get("download_button") and app.warning
    assert next(b for b in app.button if b.label == "Analyse").disabled
    app.text_area(key="single_known").set_value("rs42").run()
    click("Analyse")
    assert calls == ["GRCh38", "GRCh38"] and app.session_state["result"]["rows"][0].gene == "TEST"
    app.radio(key="genome_build").set_value("GRCh37").run()
    assert not app.exception and not app.get("download_button")
    click("Analyse")
    assert app.session_state["result"]["vcf"].build == "GRCh37"
    next(r for r in app.radio if r.label == "Regions").set_value("BED file").run()
    assert not app.get("download_button") and next(b for b in app.button if b.label == "Analyse").disabled


def test_missing_depth_and_short_blocks_require_review():
    v = vcf.read(f"{HEADER}\tFORMAT\tS\n"
                 "1\t10\t.\tA\tC\t50\tPASS\t.\tGT\t0/0\n"
                 "1\t11\t.\tA\t<NON_REF>\t.\t.\tEND=15\tGT\t0/0\n"
                 "1\t16\t.\tA\t<NON_REF>\t.\t.\tEND=20\tGT:DP\t0/0:40\n")
    assert [k.result for k in known.genotype(v, 0, ["1-10-A-C", "1-12-G-T", "1-20-AT-A"])] == ["Check"] * 3


def test_family_missing_parent_depth():
    v = vcf.read(f"{HEADER}\tFORMAT\tP\tM\tF\n"
                 "1\t10\t.\tA\tC\t60\tPASS\t.\tGT:DP\t0/1:30\t0/0:.\t0/0:40\n")
    rows = analysis.build_rows(v, 0)
    family.annotate(rows, v, family.Trio(0, 1, 2))
    assert rows[0].inheritance == [family.DE_NOVO_POSSIBLE]


def test_cli_batch_preserves_existing_reports(tmp_path):
    v = tmp_path / "file.vcf"
    v.write_text(f"{HEADER}\tFORMAT\tS\n1\t10\t.\tA\tC\t50\tPASS\t.\tGT\t0/1\n")
    (tmp_path / "S.pdf").write_bytes(b"previous report")
    assert cli.main(["batch", str(v), str(v), "--out", str(tmp_path / "all.tsv"), "--report-dir", str(tmp_path)]) == 0
    assert (tmp_path / "S.pdf").read_bytes() == b"previous report"
    assert all((tmp_path / name).read_bytes().startswith(b"%PDF") for name in ("S_2.pdf", "S_3.pdf"))


def test_exome_is_on_one_page(monkeypatch):
    original = analysis.build_rows
    monkeypatch.setattr(analysis, "build_rows", lambda *a, **kw: original(*a, **kw) * 20)
    app = AppTest.from_file(str(APP), default_timeout=60).run()
    next(b for b in app.button if b.label == "Try the example").click().run()
    next(b for b in app.button if b.label == "Analyse").click().run()
    assert not app.exception and len(app.dataframe[0].value) == 5100
    assert not any(n.key == "review_page" for n in app.number_input)
    app.text_input(key="variant_search").set_value("chr17:7674220").run()   # the kept table follows the filters
    assert len(app.dataframe[0].value) == 20


def test_pagination_keeps_all_filtered_rows(monkeypatch):
    monkeypatch.setattr(variant_table, "PAGE_ROWS", 5000)
    original = analysis.build_rows
    monkeypatch.setattr(analysis, "build_rows", lambda *a, **kw: original(*a, **kw) * 20)
    app = AppTest.from_file(str(APP), default_timeout=60).run()
    next(b for b in app.button if b.label == "Try the example").click().run()
    next(b for b in app.button if b.label == "Analyse").click().run()
    assert not app.exception
    assert len(app.dataframe[0].value) == 5000 and not app.get("download_button")
    app.number_input(key="review_page").set_value(2).run()
    assert len(app.dataframe[0].value) == 100
    app.selectbox(key="grid_order").select("Depth").run()
    assert len(app.dataframe[0].value) == 5000 and app.number_input(key="review_page").value == 1
    app.multiselect(key="grid_fields").set_value(["Position"]).run()
    app.text_input(key="grid_Position_text").set_value("chr17:7674220").run()
    assert len(app.dataframe[0].value) == 20 and not app.get("download_button")
    assert any("5,100 variants in this report" in m.value for m in app.markdown)
    app.text_input(key="variant_search").set_value("chr17:7674220").run()
    assert len(app.dataframe[0].value) == 20 and len(app.get("download_button")) == 4


def test_batch_permissions_and_search():
    app = AppTest.from_file(str(APP), default_timeout=60).run()
    app.radio(key="mode").set_value("Many samples (batch)").run()
    assert not any('GeneBe' in t.label for t in app.toggle)  # GeneBe annotation is always on: no switch
    app.file_uploader[0].set_value([(EXAMPLE.name, EXAMPLE.read_bytes(), "text/plain")]).run()
    next(button for button in app.button if button.label == "Analyse all samples").click().run()
    assert not app.exception and len(app.get("download_button")) == 2
    app.text_input(key="batch_variant_search").set_value("chr17:7674220").run()
    assert app.dataframe[0].value["Shown"].sum() == 1
    app.checkbox(key="batch_excel_custom").check().run()
    assert "depth" in app.multiselect(key="batch_excel_fields").options
    assert "sample" not in app.multiselect(key="batch_excel_fields").options
    app.selectbox(key="batch_column_view").select("Read quality").run()
    row = app.dataframe[1].value.iloc[0]
    assert row["Sample"] and row["Build"] == "GRCh38" and row["File"] == EXAMPLE.name
    assert row["Depth"] == 32 and len(app.get("download_button")) == 2
    app.multiselect(key="batch_grid_fields").set_value(["Sample"]).run()
    app.text_input(key="batch_grid_Sample_text").set_value("no-such-sample").run()
    assert any("Table only · 0 of 1" in c.value for c in app.caption) and not app.exception
    app.radio(key="batch_scope").set_value("Gene panel").run()
    assert not app.get("download_button") and not app.exception


def test_table_views_and_custom_columns():
    app = AppTest.from_file(str(APP), default_timeout=60).run()
    for label in ("Try the example", "Analyse"):
        next(b for b in app.button if b.label == label).click().run()
    app.text_input(key="variant_search").set_value("chr17:7674220").run()
    app.selectbox(key="column_view").select("Family").run()
    row = app.dataframe[0].value.iloc[0]
    assert row["Mother depth"] == 41 and row["Father depth"] == 45 and row["GT"] == "0/1"
    app.selectbox(key="column_view").select("Read quality").run()
    frame = app.dataframe[0].value
    assert frame["Allele fraction"].tolist() == [0.5] and frame["GQ"].tolist() == [99]
    app.multiselect(key="columns_Read quality").set_value(["GQ", "Transcript"]).run()
    assert list(app.dataframe[0].value) == ["Gene", "Variant", "GQ", "Transcript"]
    app.button(key="restore_columns").click().run()
    assert app.dataframe[0].value.equals(frame)
    assert len(app.get("download_button")) == 4 and not app.exception


def test_table_filters_links_and_layouts(tmp_path):
    app = AppTest.from_file(str(APP), default_timeout=60).run()
    for label in ("Try the example", "Analyse"):
        next(b for b in app.button if b.label == label).click().run()
    app.selectbox(key="column_view").select("Read quality").run()
    original = len(app.dataframe[0].value)
    app.selectbox(key="grid_order").select("Depth").run()
    assert app.dataframe[0].value["Depth"].dropna().is_monotonic_increasing
    app.checkbox(key="grid_desc").check().run()
    assert app.dataframe[0].value["Depth"].dropna().is_monotonic_decreasing
    app.multiselect(key="grid_fields").set_value(["Depth", "Position"]).run()
    app.number_input(key="grid_Depth_min").set_value(31.5).run()
    app.text_input(key="grid_Position_text").set_value("CHR17:7674220").run()
    assert app.dataframe[0].value["Depth"].tolist() == [32]
    cols = ["ClinVar search", "gnomAD link", "PubMed", "Call quality"]
    app.multiselect(key="columns_Read quality").set_value(cols).run()
    app.button(key="layout_save").click().run()
    assert json.loads(next((tmp_path / "layouts").glob("*.json")).read_text()) == cols
    app.button(key="restore_columns").click().run()
    app.button(key="layout_load").click().run()
    row = app.dataframe[0].value.iloc[0]
    assert "gnomad_r4" in row["gnomAD link"] and "7674220" in row["ClinVar search"]
    assert row["PubMed"].startswith("https://pubmed.ncbi.nlm.nih.gov/") and "🟢" in row["Call quality"]
    app.number_input(key="grid_Depth_min").set_value(33.0).run()
    assert len(app.get("download_button")) == 4 and not app.exception
    app.button(key="grid_clear").click().run()
    assert len(app.dataframe[0].value) == original
    app.button(key="layout_delete").click().run()
    assert not list((tmp_path / "layouts").glob("*.json")) and not app.exception


def test_table_labels_and_account_boundaries():
    from vcfscope.variant_table import flag, layout_path, matches

    assert flag("Likely_pathogenic").startswith("🔴")
    assert flag("Conflicting classifications of pathogenicity").startswith("🟠")
    assert flag("Benign/Likely benign").startswith("🟢")
    assert flag("Pathogenic/Benign") == "Pathogenic/Benign"
    assert matches(None, ("Missing", None)) and not matches(0, ("Missing", None))
    assert matches(0, ("Range", (None, 0)))
    assert layout_path("alice", "", "Review", 1) != layout_path("bob", "", "Review", 1)


def test_bulk_actions_preserve_evidence_and_are_atomic():
    from vcfscope import cases, workbench

    user = cases.User("editor", "reviewer")
    first, last = analysis.build_rows(vcf.read(EXAMPLE), 0)[:2]
    first.review = dict(author="original", time="then", evidence="source", notes="first", bookmarked=False,
                        classification="Likely pathogenic")
    with pytest.raises(PermissionError):
        workbench.apply_bulk([first], cases.User("reader", "viewer"), "Bookmark")
    assert workbench.apply_bulk([first, last], user, "Bookmark") == 2
    assert first.review["author"] == "original" and last.review["author"] == "editor"
    workbench.apply_bulk([first, last], user, "Append note", "second")
    assert first.review["notes"].startswith("first\n") and first.review["notes"].endswith("editor] second")
    assert first.review["classification"] == "Likely pathogenic" and first.review["evidence"] == "source"
    before = first.review.copy()
    last.review["notes"] = "x" * 4000
    with pytest.raises(ValueError):
        workbench.apply_bulk([first, last], user, "Append note", "third")
    assert first.review == before
    assert workbench.apply_bulk([first, last], user, "Remove bookmark") == 2
    assert not first.review["bookmarked"]


def test_excel_field_order_and_literal_notes():
    v = single("0/1")
    rows = analysis.build_rows(v, 0)
    rows[0].review = {"notes": "=1+1"}
    columns = ["chrom", "pos", "ref", "alt", "review_notes", "genotype"]
    data = report.to_excel(rows, info=report.info_from(v, 0), columns=columns)
    book = load_workbook(io.BytesIO(data))
    sheet = book["Variants"]
    assert list(next(sheet.values)) == columns and "Analysis" in book.sheetnames
    assert sheet["E2"].value == "=1+1" and sheet["E2"].data_type == "s"
    assert sheet.freeze_panes == "B2" and sheet.auto_filter.ref == "A1:F2"
    result = batch.run([(EXAMPLE.name, EXAMPLE)], build="GRCh38")
    columns = ["sample", "file", "chrom", "pos", "ref", "alt", "gene"]
    book = load_workbook(io.BytesIO(batch.excel(result, analysis.Filters(), columns=columns)))
    assert list(next(book["Variants"].values)) == columns
    assert {"Samples", "Analysis", "Filters"} <= set(book.sheetnames)


def test_review_tools():
    app = AppTest.from_file(str(APP), default_timeout=60).run()
    for label in ("Try the example", "Analyse"):
        next(b for b in app.button if b.label == label).click().run()
    selection = app.multiselect(key="compare_rows")
    selection.set_value(selection.options[:2]).run()
    assert list(app.dataframe[1].value) == ["Field", "Row 1", "Row 2"]
    next(b for b in app.button if b.label == "Apply to 2 selected").click().run()
    app.checkbox(key="f_bookmarks").check().run()
    assert len(app.dataframe[0].value) == 2
    app.button(key="toggle_charts").click().run()
    assert app.session_state["show_charts"] and not app.exception
    app.radio(key="chart").set_value("Against depth").run()
    app.checkbox(key="excel_custom").check().run()
    assert "review_notes" in app.multiselect(key="excel_fields").options
    app.text_input(key="variant_search").set_value("no-rows-here").run()
    app.button(key="recent_previous").click().run()
    assert app.text_input(key="variant_search").value == "" and len(app.dataframe[0].value) == 2
    app.button(key="recent_clear").click().run()
    assert app.button(key="recent_previous").disabled and not app.exception
