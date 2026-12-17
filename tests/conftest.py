"""Shared test setup."""

import pytest

from vcfscope import annotate


@pytest.fixture(autouse=True)
def offline_genebe(monkeypatch):
    """GeneBe annotation is always on in the app: keep the tests offline. GeneBe's own code still runs, but its web
    request answers "no annotation". A test that needs annotations replaces annotate.genebe or annotate._post."""
    monkeypatch.setattr(annotate, "_post", lambda url, body, timeout=120: {"variants": []})
