"""Review sessions, privacy controls, offline annotations and export integration."""

import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from vcfscope import analysis, cases, cli, family, history, labsettings, offline, quality, report

APP = Path(__file__).resolve().parents[1] / "vcfscope" / "app.py"
EXAMPLE = APP.parent / "examples" / "trio_GRCh38.vcf"
ADMIN = cases.User("owner", "admin")
REVIEWER = cases.User("reviewer", "reviewer")
VIEWER = cases.User("reader", "viewer")


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("VCFSCOPE_HOME", str(tmp_path))
    for name in ("VCFSCOPE_ROLES", "VCFSCOPE_CASE_KEY_FILE"):
        monkeypatch.delenv(name, raising=False)
    quality.reset_lab_thresholds()
    monkeypatch.setattr("urllib.request.urlopen", lambda *a, **kw: pytest.fail("unexpected request"))
    yield
    quality.reset_lab_thresholds()


def snapshot(user=REVIEWER):
    v = quality.load(EXAMPLE)
    rows = analysis.build_rows(v, 0)[:2]
    family.annotate(rows, v, family.Trio(0, 1, 2))
    info = report.info_from(v, 0, filters=analysis.Filters(pass_only=False))
    return cases.save(user, "Sensitive sample", "Patient label", info, rows, quality.sample_qc(v, 0), [])


def test_encrypted_case_and_audit(tmp_path):
    uid = snapshot()
    assert b"Sensitive sample" not in (tmp_path / "cases.sqlite").read_bytes()
    assert cases.listing(VIEWER)[uid]["patient"] == "Patient label"
    cases.update(REVIEWER, uid, 1, status="Reviewed")
    with pytest.raises(ValueError, match="changed"):
        cases.update(REVIEWER, uid, 1, status="Archived")
    data, events = cases.open_case(VIEWER, uid)
    assert [e["status"] for e in events] == ["Open", "Reviewed"]
    assert events[-1]["actor"] == REVIEWER.name
    info, rows, qc, known = cases.restore(data)
    assert info.sample == "PROBAND" and len(rows) == 2 and qc.variants == 255
    assert not rows[0].variant.calls and len(rows[0].family) == 2
    assert report.pdf_report(rows, info, qc, known).startswith(b"%PDF")
    with pytest.raises(PermissionError):
        cases.update(VIEWER, uid, 2, status="Archived")
    with pytest.raises(PermissionError):
        cases.remove(REVIEWER, uid)
    cases.remove(ADMIN, uid)
    assert not cases.listing(ADMIN)


def test_roles_and_external_key(tmp_path, monkeypatch):
    config = '{"test":"viewer","bad":"operator"}'
    assert cases.identity("test", config).role == "viewer"
    for name in ("bad", "unknown", ""):
        with pytest.raises(PermissionError):
            cases.identity(name, config)
    monkeypatch.setenv("VCFSCOPE_ROLES", config)
    with pytest.raises(ValueError, match="separate key"):
        snapshot()
    key = tmp_path / "vault.key"
    key.write_bytes(cases.Fernet.generate_key())
    monkeypatch.setenv("VCFSCOPE_CASE_KEY_FILE", str(key))
    snapshot()
    uid = snapshot()
    key.write_bytes(cases.Fernet.generate_key())
    # a wrong key is detected: the case is reported as unreadable instead of breaking the whole list
    assert cases.listing(ADMIN) == {} and uid in cases.UNREADABLE
    with pytest.raises(cases.InvalidToken):
        cases.open_case(ADMIN, uid)


def test_shared_login_required(monkeypatch):
    monkeypatch.setenv("VCFSCOPE_ROLES", "{}")
    app = AppTest.from_file(str(APP)).run()
    assert not app.exception and not app.file_uploader and not app.radio
    assert any(b.label == "Sign in" for b in app.button)


def test_history_and_retention(tmp_path, monkeypatch):
    labsettings.save({"keep_history": True})
    uid = snapshot()
    rec = history.add("sample", ["demo"], "ref", "note", {"patient.pdf": b"hidden contents"})
    assert history.records()[0].id == rec.id
    assert history.read_file(rec, "patient.pdf") == b"hidden contents"
    assert all(b"hidden contents" not in path.read_bytes() and "patient" not in path.name
               for path in rec.folder.iterdir())
    with cases.database() as db:
        db.execute("UPDATE cases SET updated=0")
    cases.expire(0)
    assert uid in cases.listing(ADMIN)
    cases.expire(1)
    assert not cases.listing(ADMIN)
    monkeypatch.setattr(history.time, "time", lambda: 9999999999)
    history.expire(10)
    assert not history.records()


def test_local_index_and_bad_replacement(tmp_path):
    table = tmp_path / "index.tsv"
    header = "build\tchrom\tpos\tref\talt\tgene\tgnomad_af\n"
    line = "GRCh38\tchr17\t7674220\tC\tT\tTP53\t0.001\n"
    table.write_text(header + line)
    args = ["index", str(table), "--source", "Fixture v1"]
    assert cli.main(args) == 0
    table.write_text(header + line + line)
    assert cli.main(args + ["--replace"]) == 2
    v = quality.load(EXAMPLE)
    assert offline.apply(v.variants, "GRCh37") == 0
    assert offline.apply(v.variants, "GRCh38") == 1
    assert offline.apply(v.variants, "GRCh38") == 0
    out = tmp_path / "results.json"
    assert cli.main(["run", str(EXAMPLE), "--search", "tp53", "--format", "json", "--out", str(out)]) == 0
    data = json.loads(out.read_text())
    assert len(data["variants"]) == 1 and data["variants"][0]["gnomad_af"] == 0.001
    assert data["variants"][0]["annotation_source"] == "Local · Fixture v1"


def test_save_reopen_and_edit():
    app = AppTest.from_file(str(APP), default_timeout=60).run()

    def click(label):
        next(b for b in app.button if b.label == label).click().run()
        assert not app.exception and not app.error

    click("Try the example")
    click("Analyse")
    app.text_input(key="variant_search").set_value("chr17:7674220").run()
    next(c for c in app.checkbox if c.label == "Bookmark variant").check()
    next(c for c in app.text_area if c.label == "Reviewer notes").set_value("Verify read counts")
    click("Save review")
    app.checkbox(key="f_bookmarks").check().run()
    assert len(app.dataframe[0].value) == 1
    next(c for c in app.text_input if c.label == "Case reference").set_value("DEMO").run()
    click("Save case")
    app = AppTest.from_file(str(APP), default_timeout=60).run()
    app.radio(key="mode").set_value("Cases").run()
    assert not app.exception and not app.error
    assert next(c for c in app.text_area if c.label == "Reviewer notes").value == "Verify read counts"
    next(c for c in app.selectbox if c.label == "Manual classification").select("Uncertain significance")
    next(c for c in app.text_area if c.label == "Evidence and references").set_value("Synthetic example")
    click("Save review")
    click("Prepare case exports")
    assert len(app.get("download_button")) == 2
    uid, = cases.listing(ADMIN)
    assert cases.open_case(ADMIN, uid)[1][-1]["review"]["evidence"] == "Synthetic example"


def test_shared_launch_preflight(tmp_path, monkeypatch, capsys):
    def refuse_server(*args, **kwargs):
        pytest.fail("Invalid configuration must not start a listener")

    monkeypatch.setattr(cli.subprocess, "Popen", refuse_server)
    options = ["app", "--no-browser", "--address", "0.0.0.0"]
    assert cli.main(options) == 2
    for config in ("{", "{}", '{"private":["admin"]}', '{"private":"unknown"}', '{" ":"viewer"}'):
        monkeypatch.setenv("VCFSCOPE_ROLES", config)
        assert cli.main(options) == 2
    monkeypatch.setenv("VCFSCOPE_ROLES", '{"private":"viewer"}')
    assert cli.main(options) == 2
    key = tmp_path / "deployment.key"
    key.write_bytes(b"invalid")
    monkeypatch.setenv("VCFSCOPE_CASE_KEY_FILE", str(key))
    assert cli.main(options) == 2
    assert "private" not in capsys.readouterr().err
    key.write_bytes(cases.Fernet.generate_key())
    cases.check_shared_config()
    assert not (tmp_path / "review.key").exists()


def test_index_trim_and_duplicate_replacement(tmp_path):
    table = tmp_path / "padded.tsv"
    args = ["index", str(table), "--source", "fixture", "--replace"]
    header = "build\tchrom\tpos\tref\talt\tgene\n"
    first = "GRCh38\tchr17\t7674219\tACA\tATA\tTEST\n"
    table.write_text(header + first)
    assert cli.main(args) == 0
    for ref, alt in [("C", "T"), ("C", "C"), ("C", "T,A"), ("C", ".")]:
        table.write_text(header + first + f"GRCh38\t17\t7674220\t{ref}\t{alt}\tINVALID\n")
        assert cli.main(args) == 2
    variants = quality.load(EXAMPLE).variants
    assert offline.apply(variants, "GRCh38") == 1
    assert next(v for v in variants if v.annotation).annotation.gene == "TEST"


def test_direct_network_launch_requires_login(monkeypatch):
    import streamlit as st

    original = st.get_option
    monkeypatch.setattr(st, "get_option", lambda key: "0.0.0.0" if key == "server.address" else original(key))
    app = AppTest.from_file(str(APP)).run()
    assert not app.exception and not app.file_uploader and not app.radio
    assert any("configure shared access" in error.value for error in app.error)


def test_one_undecryptable_record_does_not_block_history_or_cases(tmp_path):
    labsettings.save({"keep_history": True})
    good = history.add("sample", ["demo"], "ref", "kept", {"a.pdf": b"one"})
    bad = history.add("sample", ["demo"], "ref", "damaged", {"b.pdf": b"two"})
    (bad.folder / "record.enc").write_bytes(b"not a valid token")
    assert [r.id for r in history.records()] == [good.id]
    assert history.UNREADABLE == [bad.id]
    history.expire(10)  # must not raise because of the damaged record
    assert [r.id for r in history.records()] == [good.id]

    uid = snapshot()
    with cases.database() as db:
        db.execute("INSERT INTO cases VALUES(?,?,?,?)", ("broken", 0.0, b"garbage", b"garbage"))
    listed = cases.listing(REVIEWER)
    assert uid in listed and "broken" not in listed and cases.UNREADABLE == ["broken"]


def test_import_merges_duplicate_alleles(tmp_path, capsys):
    from types import SimpleNamespace

    path = tmp_path / "db.vcf"
    path.write_text(
        "##reference=GRCh38\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n"
        "1\t100\t.\tATT\tAT\t.\tPASS\tAF=0.01;CLNSIG=Pathogenic\n"   # trims to AT>A at 100
        "1\t100\t.\tAT\tA\t.\tPASS\tAF=0.2;CLNSIG=Benign\n"          # the same allele
        "1\t200\t.\tC\tT\t.\tPASS\tAF=0.5;CLNSIG=Pathogenic\n")
    for kind in ("gnomad", "clinvar"):
        args = SimpleNamespace(database=kind, path=path, build="GRCh38", source="test", replace=False)
        assert offline.import_vcf(args) == 0
        assert "merged 1 duplicate" in capsys.readouterr().out
    from vcfscope import vcf

    merged, other = vcf.Variant("1", 100, "AT", "A"), vcf.Variant("1", 200, "C", "T")
    assert offline.apply([merged, other], "GRCh38") == 2
    assert merged.annotation.gnomad_af == 0.2
    assert merged.annotation.clinvar.startswith("Conflicting (duplicate records)")
    assert not analysis.clinvar_plp(merged.annotation) and analysis.clinvar_plp(other.annotation)
