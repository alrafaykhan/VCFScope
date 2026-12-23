"""Large files: the variants worth annotating are chosen automatically (vcfscope/priority.py)."""
import json

import pytest

from vcfscope import annotate, priority
from vcfscope.vcf import Variant


def variant(chrom, pos, ref, alt):
    return Variant(chrom=chrom, pos=pos, ref=ref, alt=alt)


@pytest.mark.parametrize("build,tp53,cftr_del,mthfr", [
    ("GRCh38", ("17", 7674220, "C", "T"), ("7", 117559590, "ATCT", "A"), ("1", 11796321, "G", "A")),
    ("GRCh37", ("17", 7577538, "C", "T"), ("7", 117199644, "ATCT", "A"), ("1", 11856378, "G", "A")),
])
def test_tiers(build, tp53, cftr_del, mthfr):
    intron = (tp53[0], tp53[1] + 200, "A", "G")
    items = [variant("1", 5, "A", "G"), variant(*mthfr), variant(*intron), variant(*cftr_del), variant(*tp53),
             variant("MT", 3243, "A", "C")]
    tiers, genes = priority.assess(items, build)
    assert tiers == [priority.OTHER, priority.COMMON, priority.OTHER, priority.CLINVAR, priority.CLINVAR,
                     priority.CODING]
    assert genes[0] == "" and genes[1] == "MTHFR" and genes[2:5] == ["TP53", "CFTR", "TP53"]


def exome():
    """Many intronic variants on chromosome 1, and the one that matters at the end of the file."""
    return [variant("1", 11_790_000 + i, "A", "G") for i in range(300)] + [variant("17", 7674220, "C", "T")]


def test_large_file_sends_what_matters(monkeypatch):
    sent = []

    def post(url, body, timeout=120):
        sent.extend(json.loads(body))
        return {"variants": []}

    monkeypatch.setattr(annotate, "_post", post)
    items = exome()
    message = annotate.genebe(items, "GRCh38", limit=200)
    assert sent[0] == {"chr": "17", "pos": 7674220, "ref": "C", "alt": "T"} and len(sent) < 200
    assert f"all {len(sent):,} that are" in message and "does not mean benign" in message
    positions = {s["pos"] for s in sent}
    skipped = [v for v in items if v.pos not in positions]
    assert skipped and {v.annotation.gene for v in skipped if v.annotation} == {"MTHFR"}
    assert {v.annotation.acmg_text for v in skipped} == {"Not checked (non-coding)"}
    assert not any(v.annotation.clinvar or v.annotation.acmg_class for v in skipped if v.annotation)


def test_relevant_variants_above_the_limit_are_reported(monkeypatch):
    monkeypatch.setattr(annotate, "_post", lambda url, body, timeout=120: {"variants": []})
    message = annotate.genebe([variant("1", 11796321, "G", "A")] + exome(), "GRCh38", limit=1)
    assert "1 of the 2 coding" in message and "1 were NOT" in message and "gene panel" in message


def test_small_file_is_sent_whole(monkeypatch):
    sent = []
    monkeypatch.setattr(annotate, "_post", lambda url, body, timeout=120: sent.extend(json.loads(body)) or {})
    assert annotate.genebe(exome(), "GRCh38") == "" and len(sent) == 301


def test_common_coding_variants_are_sent_last(monkeypatch):
    """A common missense must not be left without ACMG, but the rare variants go first."""
    sent = []
    monkeypatch.setattr(annotate, "_post", lambda url, body, timeout=120: sent.extend(json.loads(body)) or {})
    annotate.genebe([variant("1", 11796321, "G", "A")] + exome(), "GRCh38", limit=200)
    assert sent[0]["pos"] == 7674220 and sent[-1]["pos"] == 11796321


def test_passing_failure_is_retried(monkeypatch):
    calls = []

    def post(url, body, timeout=120):
        calls.append(1)
        if len(calls) == 1:
            raise annotate.AnnotationError("busy")
        return {"variants": []}

    monkeypatch.setattr(annotate, "_post", post)
    monkeypatch.setattr(annotate.time, "sleep", lambda s: None)
    annotate.genebe([variant("17", 7674220, "C", "T")], "GRCh38")
    assert len(calls) == 2
    monkeypatch.setattr(annotate, "_post", lambda *a, **k: (_ for _ in ()).throw(annotate.LimitReached("limit")))
    with pytest.raises(annotate.LimitReached):
        annotate.genebe([variant("17", 7674220, "C", "T")], "GRCh38")


def test_the_rest_can_be_annotated_and_a_stop_is_marked(monkeypatch):
    items = exome()
    annotate.genebe(items, "GRCh38", limit=200)
    rest = annotate.unchecked(items)
    assert rest and all(v.annotation.not_checked == annotate.NON_CODING for v in rest)

    def post(url, body, timeout=120):
        return {"variants": [{"ref": v["ref"], "alt": v["alt"], "acmg_classification": "Benign", "acmg_score": -8}
                             for v in json.loads(body)]}

    monkeypatch.setattr(annotate, "_post", post)
    annotate.genebe(rest, "GRCh38", everything=True)
    assert not annotate.unchecked(items) and all(v.annotation.acmg_text == "Benign (-8)" for v in rest)
    assert rest[0].annotation.clinvar_text == "No record"
    monkeypatch.setattr(annotate, "_post", lambda *a, **k: (_ for _ in ()).throw(annotate.LimitReached("limit")))
    more = exome()
    with pytest.raises(annotate.LimitReached):
        annotate.genebe(more, "GRCh38")
    assert {v.annotation.acmg_text for v in more} == {"Not checked (GeneBe stopped)"}
    assert len(annotate.unchecked(more)) == len(more)


def test_non_coding_variants_do_not_make_a_compound_heterozygote():
    from vcfscope import family
    from vcfscope.analysis import Row
    from vcfscope.quality import rate
    from vcfscope.vcf import Call
    v = variant("1", 11_790_000, "A", "G")
    v.annotation = annotate.Annotation(gene="MTHFR", not_checked=annotate.NON_CODING)
    call = Call(alleles=(0, 1))
    assert not family._candidate(Row(v, call, rate(v, call)))


def test_not_checked_variants_come_last():
    from vcfscope.analysis import Row, sort_key
    from vcfscope.quality import rate
    from vcfscope.vcf import Call
    rows = []
    for a in (annotate.Annotation(not_checked=annotate.NON_CODING), annotate.Annotation(acmg_class="Benign")):
        v = variant("1", 100, "A", "G")
        v.annotation = a
        call = Call(alleles=(0, 1))
        rows.append(Row(v, call, rate(v, call)))
    assert sorted(rows, key=sort_key)[0].a.acmg_class == "Benign"


def test_base_corrected_in_grch38_is_named(monkeypatch):
    monkeypatch.setattr(annotate, "_post", lambda *a, **k: {"variants": [{"ref": "T", "alt": "T"}]})
    v = variant("1", 5935162, "A", "T")
    annotate.genebe([v], "GRCh37")
    assert v.annotation.acmg_text == "Normal base in GRCh38" and not v.annotation.acmg_class
    assert not annotate.unchecked([v])
