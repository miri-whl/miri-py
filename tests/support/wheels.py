"""Build a minimal, real wheel on disk for tests that need one.

`test_external_tools_integration` guarded its wheel-dependent tests on
``test-data/wheels/setuptools-40.0.0-py2.py3-none-any.whl``, a path that
exists nowhere in this repository — so those tests skipped on every run
and had never executed. A vendored third-party wheel is the wrong fix
anyway: it is a binary in git, it pins someone else's packaging choices,
and it makes the suite depend on a download.

This builds a PEP 427 wheel from scratch instead: real zip, real
`.dist-info`, real RECORD. Small enough to read, valid enough that the
linter's structural layers have something true to say about it.
"""

from __future__ import annotations

import base64
import csv
import hashlib
import io
import zipfile
from pathlib import Path
from typing import Final

DISTRIBUTION: Final[str] = "sample_pkg"
VERSION: Final[str] = "1.0.0"

_INIT_SOURCE: Final[str] = '''"""A sample package with one documented callable."""


def greet(name: str) -> str:
    """Return a greeting for a name.

    Args:
        name: Who to greet.

    Returns:
        The greeting.
    """
    return f"Hello, {name}!"
'''

_METADATA: Final[str] = f"""Metadata-Version: 2.1
Name: {DISTRIBUTION}
Version: {VERSION}
Summary: A sample package used to exercise the linter's wheel layers.
Author: miri-py tests
License: MIT
Requires-Python: >=3.11
Description-Content-Type: text/markdown

# sample_pkg

A minimal wheel built by the test suite.
"""

_WHEEL: Final[str] = """Wheel-Version: 1.0
Generator: miri-py-tests (1.0)
Root-Is-Purelib: true
Tag: py3-none-any
"""


def _record_line(name: str, payload: bytes) -> tuple[str, str, int]:
    """One RECORD row for a file already written to the archive.

    Args:
        name: Archive-relative name.
        payload: The file's bytes.

    Returns:
        (name, hash, size) as RECORD spells it.
    """
    digest = base64.urlsafe_b64encode(hashlib.sha256(payload).digest())
    return name, f"sha256={digest.rstrip(b'=').decode()}", len(payload)


def build_sample_wheel(destination: Path) -> Path:
    """Write a minimal valid wheel into a directory.

    Args:
        destination: Directory to write into; created if absent.

    Returns:
        Path to the wheel.
    """
    destination.mkdir(parents=True, exist_ok=True)
    wheel_path = destination / f"{DISTRIBUTION}-{VERSION}-py3-none-any.whl"
    dist_info = f"{DISTRIBUTION}-{VERSION}.dist-info"

    entries: list[tuple[str, bytes]] = [
        (f"{DISTRIBUTION}/__init__.py", _INIT_SOURCE.encode()),
        (f"{dist_info}/METADATA", _METADATA.encode()),
        (f"{dist_info}/WHEEL", _WHEEL.encode()),
    ]

    record = io.StringIO()
    writer = csv.writer(record, lineterminator="\n")
    for name, payload in entries:
        writer.writerow(_record_line(name, payload))
    # RECORD lists itself with neither hash nor size — it cannot contain
    # its own digest, and the spec says to leave both fields empty.
    writer.writerow([f"{dist_info}/RECORD", "", ""])

    with zipfile.ZipFile(wheel_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, payload in entries:
            archive.writestr(name, payload)
        archive.writestr(f"{dist_info}/RECORD", record.getvalue())

    return wheel_path
