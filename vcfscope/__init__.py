"""VCFScope: clinical review of human variant call files (VCF, GRCh37/GRCh38)."""

from hashlib import sha256
from pathlib import Path


def _source_id() -> str:
    """Identify the shipped Python sources independently of the rolling installer version."""
    digest = sha256()
    for path in sorted(Path(__file__).parent.glob("*.py")):
        digest.update(path.name.encode() + b"\0")
        digest.update(path.read_text(encoding="utf-8").encode() + b"\0")
    return digest.hexdigest()[:12]


SOURCE_ID = _source_id()

# The version stays 1.0.0 on purpose: every build replaces the files of the one release, v1.0.0, on GitHub
# (see .github/workflows/windows-installer.yml). Do not raise it.
__version__ = "1.0.0"
CONTACT = "alrafaykhan@gmail.com"   # bug reports and suggestions
COPYRIGHT = "Copyright 2026. Rafay Khan. All rights reserved."
