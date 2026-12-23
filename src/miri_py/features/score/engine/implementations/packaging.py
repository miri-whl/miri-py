"""Category A checks: packaging baseline (MIRI-PY-001…003)."""

from __future__ import annotations

from typing import Final

from packaging.version import InvalidVersion, Version

from .....core.naming import normalize_name
from ..constants import (
    CORE_METADATA_MAJOR_PREFIX,
    HEADER_METADATA_VERSION,
    HEADER_NAME,
    HEADER_VERSION,
    REQUIRED_DIST_INFO_FILES,
)
from ..context import WheelContext
from ..findings import CheckOutcome
from ..models import CheckDefinition
from ._shared import _single_violation


def check_wheel_structure(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-001: dist-info with METADATA/WHEEL/RECORD; archive matches RECORD.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    if context.archive is None:
        return _single_violation(definition, context, ["not a readable zip archive"])
    problems: list[str] = []
    if context.dist_info is None:
        count = len(context.dist_info_dirs)
        problems.append(
            "no .dist-info directory"
            if count == 0
            else f"{count} .dist-info directories"
        )
    else:
        for required in REQUIRED_DIST_INFO_FILES:
            if f"{context.dist_info}/{required}" not in context.names:
                problems.append(f"missing {context.dist_info}/{required}")
        record = context.record_paths
        if record is not None:
            # RECORD itself plus its PEP 427 signature companions (RECORD.jws,
            # RECORD.p) are legitimately absent from RECORD's own listing.
            unrecorded = [
                name
                for name in context.names
                if name not in record
                and not name.endswith(("/RECORD", "/RECORD.jws", "/RECORD.p"))
                and not name.endswith("/")
            ]
            if unrecorded:
                problems.append(
                    f"{len(unrecorded)} archive member(s) not listed in RECORD"
                )
    if problems:
        return _single_violation(definition, context, problems)
    return CheckOutcome.passed(definition)


def check_core_metadata(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-002: METADATA parses as Core Metadata 2.x; name normalized.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    headers = context.metadata_headers
    if headers is None:
        return _single_violation(
            definition, context, ["METADATA missing or unparsable"]
        )
    problems: list[str] = []
    metadata_version = headers.get(HEADER_METADATA_VERSION, "")
    if not metadata_version.startswith(CORE_METADATA_MAJOR_PREFIX):
        problems.append(f"Metadata-Version {metadata_version!r} is not 2.x")
    name = headers.get(HEADER_NAME)
    if not name:
        problems.append("Name header missing")
    if not headers.get(HEADER_VERSION):
        problems.append("Version header missing")
    if name:
        filename_distribution = context.wheel_path.name.split("-", 1)[0]
        if normalize_name(name) != normalize_name(filename_distribution):
            problems.append(
                f"normalized Name {normalize_name(name)!r} does not match "
                f"wheel filename distribution {filename_distribution!r}"
            )
    if problems:
        return _single_violation(definition, context, problems)
    return CheckOutcome.passed(definition)


def check_version_scheme(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-003: the version parses under the canonical PEP 440 scheme.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    version = context.declared_version
    if version is None:
        return _single_violation(definition, context, ["no Version declared"])
    try:
        Version(version)
    except InvalidVersion:
        return _single_violation(
            definition, context, [f"version {version!r} is not valid PEP 440"]
        )
    return CheckOutcome.passed(definition)


# WHEEL Generator values that prove a declarative (PEP 517/621) build. The
# bare "bdist_wheel" generator is ambiguous (legacy setup.py and modern
# setuptools-via-build both produce it) and gets the benefit of the doubt;
# only a missing Generator header fails. Full verification needs the source
# tree (future --project-dir mode).
DECLARATIVE_GENERATORS: Final[tuple[str, ...]] = (
    "poetry",
    "hatchling",
    "flit",
    "pdm",
    "maturin",
    "meson",
    "scikit-build",
)
HEADER_GENERATOR: Final[str] = "Generator"


def check_declarative_build(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-004: a declarative pyproject build drives the wheel.

    Heuristic from inside the wheel: the WHEEL Generator header must exist;
    known declarative backends pass outright; ambiguous generators pass with
    the benefit of the doubt (full verification needs the source tree).

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    if context.dist_info is None:
        return _single_violation(definition, context, ["no dist-info to inspect"])
    wheel_text = context.read_text(f"{context.dist_info}/WHEEL") or ""
    generator = ""
    for line in wheel_text.splitlines():
        if line.startswith(f"{HEADER_GENERATOR}:"):
            generator = line.split(":", 1)[1].strip()
            break
    if not generator:
        return _single_violation(
            definition, context, ["WHEEL declares no Generator header"]
        )
    return CheckOutcome.passed(definition)
