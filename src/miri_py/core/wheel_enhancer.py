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
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import IO, Final

from pydantic import BaseModel, ConfigDict, Field

from miri_framework.reporting.lint_report import LintReport

from ..constants.files import DistInfoFile, ProjectDirectory
from ..constants.metadata import DIST_INFO_SUFFIX as _DIST_INFO_SUFFIX
from ..constants.metadata import FIELD_DEPENDENCIES, FIELD_EXAMPLES
from .example_imports import external_imports
from .json_types import JsonObject

AGENT_EXAMPLES_FILENAME: Final[str] = "AGENT_EXAMPLES.json"

# Which AGENT_EXAMPLES format this project writes.
EXAMPLES_INDEX_VERSION: Final[str] = "1.0"

# What counts as an example module inside the archive.
PYTHON_SUFFIX: Final[str] = ".py"
PACKAGE_MARKER: Final[str] = "__init__.py"
EXAMPLES_DIR_NAME: Final[str] = ProjectDirectory.EXAMPLES
# Canonical declaration lives in constants.metadata; kept as an alias
# so this module's existing references stay put.
DIST_INFO_SUFFIX: Final[str] = _DIST_INFO_SUFFIX
RECORD_FILENAME: Final[str] = DistInfoFile.RECORD.value

# PEP 427 signature companions of RECORD. Rewriting a signed archive would
# silently invalidate the very provenance MIRI-PY-005 rewards, so their
# presence refuses enhancement — enhancement must precede signing.
RECORD_SIGNATURE_FILENAMES: Final[tuple[str, ...]] = ("RECORD.jws", "RECORD.p")

# Decompression budget for rewriting a wheel. A hostile archive can declare
# small compressed members that inflate enormously; both the declared sizes
# and the actual streamed bytes are held under this cap.
MAX_TOTAL_UNCOMPRESSED_BYTES: Final[int] = 512 * 1024 * 1024
COPY_CHUNK_BYTES: Final[int] = 1024 * 1024


class WheelEnhanceError(Exception):
    """The wheel could not be enhanced (missing dist-info, RECORD, a
    signature that enhancement would invalidate, or an oversized archive)."""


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


class ExampleEntry(BaseModel):
    """One example in the AGENT_EXAMPLES index.

    Attributes:
        file: The basename. MIRI-PY-016's coherence check matches on
            this, not on the path.
        path: Where the example lives inside the archive.
        dependencies: The IMPORT names the example needs beyond the
            stdlib and the package — `yaml`, never `PyYAML>=6`.
            MIRI-PY-015's third clause reads this field, and until
            0.8.0 it had no schema, no producer emitted it, and no
            linter read it, so the clause could not be implemented.
            Omitted when empty, which the schema reads the same way.
    """

    model_config = ConfigDict(frozen=True)

    file: str = Field(default="")
    path: str = Field(default="")
    dependencies: tuple[str, ...] = Field(default=())


class ExamplesIndex(BaseModel):
    """The AGENT_EXAMPLES.json document this project injects.

    Attributes:
        version: Which index format this is.
        examples: One entry per example module in the archive.
    """

    model_config = ConfigDict(frozen=True)

    version: str = Field(default=EXAMPLES_INDEX_VERSION)
    examples: list[ExampleEntry] = Field(default_factory=list)

    @classmethod
    def of(
        cls,
        wheel_members: Sequence[str],
        sources: Mapping[str, str] | None = None,
    ) -> ExamplesIndex:
        """The index a wheel's members imply.

        Args:
            wheel_members: All member names in the wheel archive.
            sources: Each example member's text, where it could be
                read. Without it no `dependencies` are declared, which
                is the pre-0.8.0 document and still valid — the field
                is optional, and an absent one says the example needs
                nothing beyond the package.

        Returns:
            The index, entries in archive order.
        """
        texts = sources or {}
        return cls(
            examples=[
                ExampleEntry(
                    file=name.rsplit("/", 1)[-1],
                    path=name,
                    dependencies=external_imports(
                        texts.get(name, ""), name.split("/", 1)[0]
                    ),
                )
                for name in sorted(wheel_members)
                if _is_example_member(name)
            ]
        )

    def as_document(self) -> JsonObject:
        """This index as the wheel carries it.

        An example needing nothing beyond the package leaves
        `dependencies` out rather than writing an empty array. Both
        mean the same thing to a consumer, and the shorter one does not
        put a key on every entry in order to say nothing.

        Returns:
            The document.
        """
        document: JsonObject = self.model_dump(mode="json")
        entries = document.get(FIELD_EXAMPLES)
        if isinstance(entries, list):
            for entry in entries:
                if isinstance(entry, dict) and not entry.get(FIELD_DEPENDENCIES):
                    entry.pop(FIELD_DEPENDENCIES, None)
        return document


def _is_example_member(name: str) -> bool:
    """Whether an archive member is an example module.

    Args:
        name: The member's archive name.

    Returns:
        True for a `.py` file under an examples directory, excluding the
        package marker.
    """
    parts = name.split("/")
    return (
        EXAMPLES_DIR_NAME in parts[:-1]
        and parts[-1].endswith(PYTHON_SUFFIX)
        and parts[-1] != PACKAGE_MARKER
    )


def build_examples_index(
    wheel_members: list, sources: Mapping[str, str] | None = None
) -> dict:
    """Derive the AGENT_EXAMPLES index from a wheel's example members.

    Args:
        wheel_members: All member names in the wheel archive.
        sources: Each example member's text, so the entries can declare
            the import names they need.

    Returns:
        An index document whose entries carry the basename ``file`` keys the
        standard's coherence check (MIRI-PY-016) matches against.
    """
    return ExamplesIndex.of(wheel_members, sources).as_document()


def _stamped_info(name: str, reference: zipfile.ZipInfo) -> zipfile.ZipInfo:
    """A ZipInfo for a new member, stamped like an existing one.

    New members inherit the reference member's timestamp instead of
    wall-clock time, so enhancing a SOURCE_DATE_EPOCH-reproducible wheel
    keeps every member on the fixed stamp (MIRI-PY-011 measures exactly
    this build-window coherence).

    Args:
        name: Archive name of the new member.
        reference: An existing member to copy the timestamp from.

    Returns:
        The ZipInfo to write the new member with.
    """
    info = zipfile.ZipInfo(name, date_time=reference.date_time)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = reference.external_attr
    return info


def _dist_info_of(members: list[str]) -> str:
    """The wheel's single dist-info directory.

    Args:
        members: Every name in the archive.

    Returns:
        The directory name.

    Raises:
        WheelEnhanceError: When there is not exactly one.
    """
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
    return dist_info_dirs[0]


def _refuse_unenhanceable(
    archive: zipfile.ZipFile, members: list[str], dist_info: str
) -> None:
    """Reject a wheel that must not be rewritten.

    Args:
        archive: The open wheel.
        members: Every name in it.
        dist_info: Its dist-info directory.

    Raises:
        WheelEnhanceError: When the wheel has no RECORD, carries RECORD
            signatures a rewrite would invalidate, or declares more
            uncompressed bytes than the budget allows.
    """
    record_member = f"{dist_info}/{RECORD_FILENAME}"
    if record_member not in members:
        raise WheelEnhanceError(f"wheel has no {record_member}")

    signatures = [
        f"{dist_info}/{signature_name}"
        for signature_name in RECORD_SIGNATURE_FILENAMES
        if f"{dist_info}/{signature_name}" in members
    ]
    if signatures:
        raise WheelEnhanceError(
            f"wheel carries RECORD signature(s) {signatures}; rewriting "
            "the archive would invalidate them — enhance BEFORE signing, "
            "or re-sign after enhancement"
        )

    declared_total = sum(info.file_size for info in archive.infolist())
    if declared_total > MAX_TOTAL_UNCOMPRESSED_BYTES:
        raise WheelEnhanceError(
            f"wheel declares {declared_total} uncompressed bytes, over "
            f"the {MAX_TOTAL_UNCOMPRESSED_BYTES}-byte enhancement budget"
        )


def _copy_within_budget(
    archive: zipfile.ZipFile,
    target: zipfile.ZipFile,
    members: list[str],
    skip: str,
) -> None:
    """Stream every member across, counting the bytes that arrive.

    Declared sizes can lie, so the actual inflated bytes are counted
    rather than trusted.

    Args:
        archive: The wheel being read.
        target: The wheel being written.
        members: Every name to copy.
        skip: The one member to leave out — RECORD, rewritten last.

    Raises:
        WheelEnhanceError: When the archive inflates past the budget.
    """
    budget = MAX_TOTAL_UNCOMPRESSED_BYTES

    for member in members:
        if member == skip:
            continue

        info = archive.getinfo(member)
        with (
            archive.open(member) as source,
            target.open(info, "w") as destination,
        ):
            budget = _stream(source, destination, budget)


def _stream(source: IO[bytes], destination: IO[bytes], budget: int) -> int:
    """Copy one member, spending from the shared budget.

    Args:
        source: The member being read.
        destination: Where it is written.
        budget: Bytes still allowed.

    Returns:
        What remains of the budget.

    Raises:
        WheelEnhanceError: When the budget runs out.
    """
    while chunk := source.read(COPY_CHUNK_BYTES):
        budget -= len(chunk)
        if budget < 0:
            raise WheelEnhanceError(
                "archive inflates past the "
                f"{MAX_TOTAL_UNCOMPRESSED_BYTES}-byte "
                "enhancement budget (decompression bomb?)"
            )
        destination.write(chunk)
    return budget


def _record_with(record_text: str, entry: str) -> str:
    """The RECORD text with one entry added.

    Args:
        record_text: The RECORD as it stands.
        entry: The line to add.

    Returns:
        The new RECORD text. RECORD's own line stays last, per
        convention.
    """
    lines = [line for line in record_text.splitlines() if line.strip()]
    lines.insert(max(len(lines) - 1, 0), entry)
    return "\n".join(lines) + "\n"


def enhance_wheel(wheel_path: Path) -> Path:
    """Inject AGENT_EXAMPLES.json (and RECORD entries) into a built wheel.

    Args:
        wheel_path: The wheel to enhance in place.

    Returns:
        The same path, now enhanced.

    Raises:
        WheelEnhanceError: When the wheel has no dist-info RECORD to
            extend, carries RECORD signatures that a rewrite would
            invalidate, or exceeds the decompression budget.
    """
    with zipfile.ZipFile(wheel_path) as archive:
        members = archive.namelist()
        dist_info = _dist_info_of(members)
        _refuse_unenhanceable(archive, members, dist_info)

        record_member = f"{dist_info}/{RECORD_FILENAME}"
        index_member = f"{dist_info}/{AGENT_EXAMPLES_FILENAME}"
        if index_member in members:
            return wheel_path  # already enhanced

        example_sources = {
            name: archive.read(name).decode("utf-8", "replace")
            for name in members
            if _is_example_member(name)
        }
        index_payload = (
            json.dumps(build_examples_index(members, example_sources), indent=2) + "\n"
        ).encode("utf-8")
        record_info = archive.getinfo(record_member)
        new_entry = (
            f"{index_member},{_record_digest(index_payload)},{len(index_payload)}"
        )
        record_text = archive.read(record_member).decode("utf-8")

        with tempfile.TemporaryDirectory(prefix="miri-enhance-") as staging:
            staged = Path(staging) / wheel_path.name
            with zipfile.ZipFile(staged, "w", zipfile.ZIP_DEFLATED) as target:
                _copy_within_budget(archive, target, members, skip=record_member)
                target.writestr(_stamped_info(index_member, record_info), index_payload)
                target.writestr(
                    _stamped_info(record_member, record_info),
                    _record_with(record_text, new_entry),
                )
            shutil.move(str(staged), wheel_path)

    return wheel_path


def attest_wheel(wheel_path: Path, report: LintReport) -> Path:
    """Inject the conformance receipt (and its RECORD entry) into a wheel.

    Runs after `enhance_wheel`, because the receipt binds to everything
    the wheel ships and AGENT_EXAMPLES.json is part of that. Injecting
    in the other order would produce a receipt that stops matching the
    moment the index lands — which the verifier would correctly reject.

    Args:
        wheel_path: The wheel to attest in place.
        report: The lint-report-v1 result for this wheel.

    Returns:
        The same path, now carrying a receipt.

    Raises:
        WheelEnhanceError: When the wheel cannot be rewritten (see
            `enhance_wheel` for the conditions).
    """
    from .conformance_receipt import (
        RECEIPT_FILENAME,
        build_receipt,
        content_digest,
    )

    with zipfile.ZipFile(wheel_path) as archive:
        members = archive.namelist()
        dist_info = _dist_info_of(members)
        _refuse_unenhanceable(archive, members, dist_info)

        record_member = f"{dist_info}/{RECORD_FILENAME}"
        receipt_member = f"{dist_info}/{RECEIPT_FILENAME}"
        record_text = archive.read(record_member).decode("utf-8")
        # Exclude both files that cannot contain their own hash: the
        # receipt being written, and RECORD itself.
        digest = content_digest(
            record_text, excluding=frozenset({receipt_member, record_member})
        )
        payload = (json.dumps(build_receipt(report, digest), indent=2) + "\n").encode(
            "utf-8"
        )
        record_info = archive.getinfo(record_member)
        entry = f"{receipt_member},{_record_digest(payload)},{len(payload)}"

        with tempfile.TemporaryDirectory(prefix="miri-attest-") as staging:
            staged = Path(staging) / wheel_path.name
            with zipfile.ZipFile(staged, "w", zipfile.ZIP_DEFLATED) as target:
                _copy_within_budget(archive, target, members, skip=record_member)
                target.writestr(_stamped_info(receipt_member, record_info), payload)
                target.writestr(
                    _stamped_info(record_member, record_info),
                    _record_with(record_text, entry),
                )
            shutil.move(str(staged), wheel_path)

    return wheel_path
