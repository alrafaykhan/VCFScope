"""Encrypted review snapshots and append-only review events. No executable deserialization."""
from __future__ import annotations

import json
import os
import sqlite3
import time
import uuid
import zlib
from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from . import SOURCE_ID, analysis, labsettings

ROLES = ("viewer", "reviewer", "admin")
STATES = ("Open", "In review", "Reviewed", "Archived")


@dataclass(frozen=True)
class User:
    name: str
    role: str

    def require(self, role):
        if self.role not in ROLES or ROLES.index(self.role) < ROLES.index(role):
            raise PermissionError("Insufficient permissions")


def identity(subject: str, config: str) -> User:
    roles = json.loads(config)
    if not subject or not isinstance(roles, dict) or not isinstance(roles.get(subject), str) or roles[subject] not in ROLES:
        raise PermissionError("No assigned role")
    return User(subject, roles[subject])


def check_shared_config():
    """Fail before binding a network listener if shared access is misconfigured."""
    try:
        roles = json.loads(os.environ.get("VCFSCOPE_ROLES", ""))
    except ValueError:
        roles = None
    if not isinstance(roles, dict) or not roles or any(
            not subject.strip() or not isinstance(role, str) or role not in ROLES for subject, role in roles.items()):
        raise ValueError("Set VCFSCOPE_ROLES to a nonempty JSON mapping of subject IDs to viewer, reviewer or admin.")
    try:
        cipher()
    except (OSError, ValueError) as exc:
        raise ValueError("Set VCFSCOPE_CASE_KEY_FILE to a readable Fernet key file.") from exc


def cipher() -> Fernet:
    """Use a separately provisioned key if configured. Never regenerate a missing shared key."""
    external = os.environ.get("VCFSCOPE_CASE_KEY_FILE")
    if external:
        return Fernet(Path(external).read_bytes().strip())
    if "VCFSCOPE_ROLES" in os.environ:
        raise ValueError("A separate key file is required in shared mode")
    root = labsettings.home_dir()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    key = root / "review.key"
    if not key.exists():
        if (root / "cases.sqlite").exists() or any((root / "history").glob("*/record.enc")):
            raise ValueError("Restore the missing review.key")
        try:
            with os.fdopen(os.open(key, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as stream:
                stream.write(Fernet.generate_key())
        except FileExistsError:
            pass
    return Fernet(key.read_bytes().strip())


def encrypt(data: dict, context: str) -> bytes:
    raw = json.dumps([context, data], separators=(",", ":"), allow_nan=False).encode()
    return cipher().encrypt(zlib.compress(raw, 3))


def decrypt(token: bytes, context: str) -> dict:
    label, data = json.loads(zlib.decompress(cipher().decrypt(token)))
    if label != context:
        raise InvalidToken()
    return data


@contextmanager
def database():
    root = labsettings.home_dir()
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    with closing(sqlite3.connect(root / "cases.sqlite", timeout=10)) as db, db:
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("CREATE TABLE IF NOT EXISTS cases (id TEXT PRIMARY KEY, updated REAL, title BLOB, snapshot BLOB)")
        db.execute("CREATE TABLE IF NOT EXISTS events (id TEXT REFERENCES cases ON DELETE CASCADE, "
                   "rev INTEGER, data BLOB, PRIMARY KEY(id,rev))")
        yield db


def save(user, label, patient, info, rows, qc, known):
    user.require("reviewer")
    if not label.strip() or not rows:
        raise ValueError("Enter a case reference and select at least one variant")
    uid = uuid.uuid4().hex
    title = dict(case=label.strip(), patient=patient.strip(), sample=info.sample, build=info.build,
                 count=len(rows), saved=info.generated_at, source=SOURCE_ID)
    # Save only the selected sample and explicitly selected relatives, never the original upload.
    payload = dict(info=asdict(info), qc=asdict(qc), known=[asdict(k) for k in known], rows=[])
    for r in rows:
        # Avoid copying every relative's genotype from a large multi-sample file.
        selected = replace(r.variant, calls=[], info_text="", _info=None)
        payload["rows"].append(asdict(replace(r, variant=selected)))
    header, body = encrypt(title, uid), encrypt(payload, uid + "/snapshot")
    with database() as db:
        db.execute("INSERT INTO cases VALUES(?,?,?,?)", (uid, time.time(), header, body))
        _append(db, uid, user, 0, {"status": "Open"})
    return uid


def listing(user):
    user.require("viewer")
    if not (labsettings.home_dir() / "cases.sqlite").exists():
        return {}
    found, UNREADABLE[:] = {}, []
    with database() as db:
        for uid, blob in db.execute("SELECT id,title FROM cases ORDER BY updated DESC"):
            try:
                found[uid] = decrypt(blob, uid)
            except (InvalidToken, ValueError, TypeError, zlib.error):
                UNREADABLE.append(uid)  # one damaged case never hides the others
    return found


UNREADABLE = []  # cases whose title could not be decrypted at the last listing() call


def _append(db, uid, user, revision, change):
    event = dict(revision=revision + 1, actor=user.name,
                 time=datetime.now(timezone.utc).isoformat(timespec="seconds"), **change)
    blob = encrypt(event, f"{uid}/{revision + 1}")
    db.execute("INSERT INTO events VALUES(?,?,?)", (uid, revision + 1, blob))
    db.execute("UPDATE cases SET updated=? WHERE id=?", (time.time(), uid))


def update(user, uid, revision, *, status=None, variant=None, review=None):
    user.require("reviewer")
    if status is not None:
        if status not in STATES:
            raise ValueError("Unknown case status")
        change = dict(status=status)
    else:
        if not variant or not review:
            raise ValueError("Missing variant review")
        if review.get("classification") not in ["Unclassified", *analysis.ACMG_CLASSES]:
            raise ValueError("Invalid manual classification")
        if review["classification"] != "Unclassified" and not review.get("evidence", "").strip():
            raise ValueError("Evidence is required for a classification")
        change = dict(variant=variant, review={**review, "author": user.name})
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        current = db.execute("SELECT MAX(rev) FROM events WHERE id=?", (uid,)).fetchone()[0]
        if current != revision:
            raise ValueError("The case changed. Reload before saving.")
        _append(db, uid, user, revision, change)


def open_case(user, uid):
    user.require("viewer")
    with database() as db:
        row = db.execute("SELECT snapshot FROM cases WHERE id=?", (uid,)).fetchone()
        if row is None:
            raise ValueError("Case no longer available")
        events = [decrypt(data, f"{uid}/{rev}") for rev, data in
                  db.execute("SELECT rev,data FROM events WHERE id=? ORDER BY rev", (uid,))]
    return decrypt(row[0], uid + "/snapshot"), events


def restore(data):
    from . import annotate, known, quality, report, vcf

    fields = dict(data["info"])
    fields["thresholds"] = quality.Thresholds(**fields["thresholds"])
    if fields["filters"]:
        fields["filters"] = analysis.Filters(**fields["filters"])
    rows = []
    for item in data["rows"]:
        variant = vcf.Variant(**item["variant"])
        variant.filters = tuple(variant.filters)
        if variant.annotation:
            variant.annotation = annotate.Annotation(**variant.annotation)
        rows.append(analysis.Row(variant, vcf.Call(**item["call"]), quality.Rating(**item["rating"]),
                                 {k: vcf.Call(**v) for k, v in item["family"].items()},
                                 item["inheritance"], item["panel_genes"], item.get("review", {})))
    return report.ReportInfo(**fields), rows, quality.SampleQC(**data["qc"]), [
        known.KnownCall(**k) for k in data["known"]]


def remove(user, uid):
    user.require("admin")
    with database() as db:
        db.execute("DELETE FROM cases WHERE id=?", (uid,))


def expire(days):
    if days > 0 and (labsettings.home_dir() / "cases.sqlite").exists():
        with database() as db:
            db.execute("DELETE FROM cases WHERE updated < ?", (time.time() - days * 86400,))
