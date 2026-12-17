"""History of finished analyses, kept on this computer, with who ran them and when.

Every finished analysis (one sample, a family, a batch of samples) can be saved as a record with its date and time, the user
account of the computer, the analyst named on the report, the sample names,
the reference or database, a one-line summary and the files produced (PDF
reports, tables). Records are only added, never changed; deleting one is a
deliberate action. Kept in the "history" folder of the VCFScope folder of
the user; the laboratory settings can switch it off.
"""

from __future__ import annotations

import getpass
import time
import json
import re
import shutil
import zlib
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from . import SOURCE_ID, __version__, cases
from .labsettings import home_dir, load as load_settings

KINDS = {"sample": "One sample", "family": "Family (trio)", "batch": "Many samples (batch)"}


@dataclass
class Record:
    id: str
    kind: str
    time: str                 # ISO date and time
    user: str                 # account on this computer
    analyst: str
    samples: list[str]
    reference: str            # reference, database or guide
    summary: str
    files: list[str] = field(default_factory=list)
    software: str = f"VCFScope {__version__} ({SOURCE_ID})"

    @property
    def folder(self) -> Path:
        return history_dir() / self.id


def history_dir() -> Path:
    return home_dir() / "history"


def enabled() -> bool:
    return bool(load_settings().get("keep_history", False))


def _user() -> str:
    try:
        return getpass.getuser()
    except Exception:
        return ""


def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._ -]+", "_", name).strip() or "file"


def add(kind: str, samples: list[str], reference: str, summary: str, files: dict[str, bytes | str],
        analyst: str = "") -> Record | None:
    """Save a finished analysis; returns None when the history is switched off."""
    if not enabled():
        return None
    now = datetime.now()
    record = Record(f"{now:%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}", kind, now.isoformat(timespec="seconds"), _user(),
                    analyst, list(samples), reference, summary)
    key = cases.cipher()
    record.folder.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        name = _safe(name)
        data = content.encode("utf-8") if isinstance(content, str) else content
        (record.folder / f"{len(record.files)}.enc").write_bytes(key.encrypt(data))
        record.files.append(name)
    (record.folder / "record.enc").write_bytes(cases.encrypt(asdict(record), record.id))
    return record


UNREADABLE = []  # folders whose record could not be decrypted or parsed at the last records() call


def records() -> list[Record]:
    """All saved records, newest first. Records that cannot be decrypted (for example after a key change) are
    skipped and listed in UNREADABLE, so that one damaged record never blocks the others."""
    out = []
    UNREADABLE.clear()
    folder = history_dir()
    if not folder.is_dir():
        return out
    for path in [*folder.glob("*/record.json"), *folder.glob("*/record.enc")]:
        try:
            data = (cases.decrypt(path.read_bytes(), path.parent.name) if path.suffix == ".enc"
                    else json.loads(path.read_text(encoding="utf-8")))
            if data.get("id") != path.parent.name:
                continue
            out.append(Record(**{k: v for k, v in data.items() if k in Record.__dataclass_fields__}))
        except (OSError, ValueError, TypeError, zlib.error, cases.InvalidToken):
            UNREADABLE.append(path.parent.name)
            continue
    return sorted(out, key=lambda r: r.time, reverse=True)


def search(text: str = "", kind: str = "") -> list[Record]:
    words = text.lower().split()
    found = []
    for record in records():
        if kind and record.kind != kind:
            continue
        haystack = " ".join([record.summary, record.reference, record.analyst, record.user, " ".join(record.samples),
                             record.time]).lower()
        if all(w in haystack for w in words):
            found.append(record)
    return found


def read_file(record: Record, name: str) -> bytes:
    if (record.folder / "record.enc").exists():
        return cases.cipher().decrypt((record.folder / f"{record.files.index(name)}.enc").read_bytes())
    return (record.folder / _safe(name)).read_bytes()


def expire(days):
    if days > 0:
        cutoff = time.time() - days * 86400
        for r in records():
            if datetime.fromisoformat(r.time).timestamp() < cutoff:
                delete(r)


def delete(record: Record) -> None:
    if record.folder.is_dir() and record.folder.parent == history_dir():
        shutil.rmtree(record.folder)
