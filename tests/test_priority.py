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
    assert f"all {len(sent):,} that are" in message and "not looked up, not benign" in message
    positions = {s["pos"] for s in sent}
    skipped = [v for v in items if v.pos not in positions]
    assert skipped and {v.annotation.gene for v in skipped if v.annotation} == {"MTHFR"}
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
