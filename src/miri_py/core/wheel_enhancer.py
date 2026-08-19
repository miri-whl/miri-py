"""Post-build wheel enhancement: inject Miri dist-info metadata.

The MIRI Standard places the example index (``AGENT_EXAMPLES.json``) in the
wheel's ``.dist-info`` directory — a location that only exists after the build
backend has produced the archive. This module opens a built wheel, derives the
index from the package's ``examples/`` directory, injects it, and appends the
matching ``RECORD`` entries so the archive stays PEP 427-coherent (check
MIRI-PY-001 verifies exactly that).
"""

from __future__ import annotations

import base64
import hashlib
import json
import shutil
import tempfile
import zipfile
from pathlib import Path
from typing import Final

AGENT_EXAMPLES_FILENAME: Final[str] = "AGENT_EXAMPLES.json"
EXAMPLES_DIR_NAME: Final[str] = "examples"
DIST_INFO_SUFFIX: Final[str] = ".dist-info"
RECORD_FILENAME: Final[str] = "RECORD"


class WheelEnhanceError(Exception):
    """The wheel could not be enhanced (missing dist-info or RECORD)."""


def _record_digest(payload: bytes) -> str:
    """RECORD-style sha256 digest for a member payload.

    Args:
        payload: The member's bytes.

    Returns:
        The ``sha256=<urlsafe-b64-nopad>`` digest PEP 376 RECORDs use.
    """
    digest = hashlib.sha256(payload).digest()
    encoded = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return f"sha256={encoded}"


def build_examples_index(wheel_members: list) -> dict:
    """Derive the AGENT_EXAMPLES index from a wheel's example members.

    Args:
        wheel_members: All member names in the wheel archive.

    Returns:
        An index document whose entries carry the basename ``file`` keys the
        standard's coherence check (MIRI-PY-016) matches against.
    """
    examples = []
    for name in sorted(wheel_members):
        parts = name.split("/")
        if (
            EXAMPLES_DIR_NAME in parts[:-1]
            and parts[-1].endswith(".py")
            and parts[-1] != "__init__.py"
        ):
            examples.append({"file": parts[-1], "path": name})
    return {"version": "1.0", "examples": examples}


def enhance_wheel(wheel_path: Path) -> Path:
    """Inject AGENT_EXAMPLES.json (and RECORD entries) into a built wheel.

    Args:
        wheel_path: The wheel to enhance in place.

    Returns:
        The same path, now enhanced.

    Raises:
        WheelEnhanceError: When the wheel has no dist-info RECORD to extend.
    """
    with zipfile.ZipFile(wheel_path) as archive:
        members = archive.namelist()
        dist_info_dirs = sorted(
            {
                name.split("/", 1)[0]
                for name in members
                if name.split("/", 1)[0].endswith(DIST_INFO_SUFFIX)
            }
        )
        if len(dist_info_dirs) != 1:
            raise WheelEnhanceError(
                f"expected exactly one dist-info directory, found {dist_info_dirs}"
            )
        dist_info = dist_info_dirs[0]
        record_member = f"{dist_info}/{RECORD_FILENAME}"
        if record_member not in members:
            raise WheelEnhanceError(f"wheel has no {record_member}")
        index_member = f"{dist_info}/{AGENT_EXAMPLES_FILENAME}"
        if index_member in members:
            return wheel_path  # already enhanced

        index_payload = (
            json.dumps(build_examples_index(members), indent=2) + "\n"
        ).encode("utf-8")

        with tempfile.TemporaryDirectory(prefix="miri-enhance-") as staging:
            staged = Path(staging) / wheel_path.name
            with zipfile.ZipFile(staged, "w", zipfile.ZIP_DEFLATED) as target:
                for member in members:
                    if member == record_member:
                        continue  # rewritten last, with the new entry
                    target.writestr(archive.getinfo(member), archive.read(member))
                target.writestr(index_member, index_payload)
                record_text = archive.read(record_member).decode("utf-8")
                new_entry = (
                    f"{index_member},{_record_digest(index_payload)},"
                    f"{len(index_payload)}"
                )
                record_lines = [
                    line for line in record_text.splitlines() if line.strip()
                ]
                # RECORD's own line stays last, per convention.
                record_lines.insert(max(len(record_lines) - 1, 0), new_entry)
                target.writestr(record_member, "\n".join(record_lines) + "\n")
            shutil.move(str(staged), wheel_path)
    return wheel_path
