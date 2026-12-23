"""Category E static checks: deprecation coherence (MIRI-PY-028…033).

The previous-release checks (030, 034) live behind the requirements field
and are not implemented here.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from packaging.version import InvalidVersion, Version
from pydantic import JsonValue

from ..constants import (
    FIELD_API_INDEX,
    FIELD_DEPRECATED,
    FIELD_DEPRECATIONS,
    FIELD_NAME,
    FIELD_QUICK_REFERENCE,
    FIELD_REMOVAL_VERSION,
    FIELD_REPLACEMENT,
    FILE_EXT_PY,
    FILE_MIGRATION_GUIDE,
    FILE_SDK_MANIFEST,
    SUPPORT_STATUSES,
    SUPPORT_STATUSES_NEEDING_REPLACEMENT,
)
from ..context import DIST_INFO_SUFFIX, WheelContext
from ..findings import CheckOutcome, SkipReason, Violation
from ..models import CheckDefinition
from ._shared import _lifecycle_document, _single_violation

if TYPE_CHECKING:
    from miri_py.core.deprecation_scanner import DeprecationMarker


def _wheel_deprecation_markers(context: WheelContext) -> list[DeprecationMarker]:
    """PEP 702 markers found in the wheel's Python sources.

    Args:
        context: The wheel under analysis.

    Returns:
        DeprecationMarker objects from every .py member outside dist-info,
        with module names derived from member paths.
    """
    from miri_py.core.deprecation_scanner import DeprecationScanner

    scanner = DeprecationScanner()
    markers: list[DeprecationMarker] = []
    for member in context.names:
        if not member.endswith(FILE_EXT_PY) or DIST_INFO_SUFFIX in member.split("/")[0]:
            continue
        source = context.read_text(member)
        if source is None:
            continue
        module = member[: -len(FILE_EXT_PY)].replace("/", ".").removesuffix(".__init__")
        markers.extend(scanner.scan_source(source, module, member))
    return markers


def _names_match(listed: str, qualified: str) -> bool:
    """Whether a listed interface name refers to a marker's qualified name.

    Args:
        listed: Name from a migration-guide deprecations entry.
        qualified: A marker's fully qualified dotted name.

    Returns:
        True on exact match or dotted-suffix match in either direction.
    """
    if listed == qualified:
        return True
    return qualified.endswith(f".{listed}") or listed.endswith(f".{qualified}")


def _migration_deprecations(context: WheelContext) -> list:
    """The migration guide's deprecations entries, when present.

    Args:
        context: The wheel under analysis.

    Returns:
        The entries list; empty when the guide or the array is absent.
    """
    document, _error = context.agent_metadata_json(FILE_MIGRATION_GUIDE)
    if not isinstance(document, dict):
        return []
    entries = document.get(FIELD_DEPRECATIONS)
    return entries if isinstance(entries, list) else []


def check_pep702_markers(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-028: every listed deprecated interface carries a full marker.

    Every migration-guide deprecations entry must correspond to a PEP 702
    marker in source, and each marker's message must name a replacement and
    a removal version.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    markers = _wheel_deprecation_markers(context)
    entries = _migration_deprecations(context)
    if not markers and not entries:
        # The standard marks this check conditional: a wheel that
        # declares no deprecations and carries no markers has nothing
        # for it to examine. It used to fall through both loops and
        # report `pass`, which reads as "we checked the markers and they
        # were fine" about a wheel with no markers.
        return CheckOutcome.skipped(definition, SkipReason.CONDITION_NOT_APPLICABLE)
    violations: list[Violation] = []
    for entry in entries:
        listed = str(entry.get(FIELD_DEPRECATED, ""))
        matching = [
            marker for marker in markers if _names_match(listed, marker.qualified_name)
        ]
        if not matching:
            violations.append(
                Violation.for_check(
                    definition,
                    f"listed deprecated interface {listed!r} carries no "
                    "@deprecated marker in source",
                    location=FILE_MIGRATION_GUIDE,
                )
            )
    for marker in markers:
        problems = []
        if marker.replacement is None:
            problems.append("no replacement")
        if marker.removal_version is None:
            problems.append("no removal version")
        if problems:
            violations.append(
                Violation.for_check(
                    definition,
                    f"@deprecated message on {marker.qualified_name!r} names "
                    + " or ".join(problems),
                    location=f"{marker.file}:{marker.line}",
                )
            )
    if violations:
        return CheckOutcome.failed(definition, violations)
    return CheckOutcome.passed(definition)


def check_inventory_derived(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-029: every PEP 702 marker appears in the migration guide.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    markers = _wheel_deprecation_markers(context)
    if not markers:
        # Conditional: nothing in source is marked deprecated, so there
        # is no inventory to derive. Reported as not applicable rather
        # than as a pass, which claimed an inventory had been checked.
        return CheckOutcome.skipped(definition, SkipReason.CONDITION_NOT_APPLICABLE)
    listed_names = [
        str(entry.get(FIELD_DEPRECATED, ""))
        for entry in _migration_deprecations(context)
    ]
    violations = [
        Violation.for_check(
            definition,
            f"marker {marker.qualified_name!r} missing from "
            f"{FILE_MIGRATION_GUIDE} deprecations",
            location=f"{marker.file}:{marker.line}",
        )
        for marker in markers
        if not any(
            _names_match(listed, marker.qualified_name) for listed in listed_names
        )
    ]
    if violations:
        return CheckOutcome.failed(definition, violations)
    return CheckOutcome.passed(definition)


def _manifest_names(context: WheelContext) -> set[str]:
    """All interface names discoverable in sdk-manifest.json's api_index.

    Args:
        context: The wheel under analysis.

    Returns:
        Every string key and 'name' value found recursively.
    """
    document, _error = context.agent_metadata_json(FILE_SDK_MANIFEST)
    names: set[str] = set()

    def collect(node: JsonValue) -> None:
        """Gather keys and name values recursively."""
        if isinstance(node, dict):
            for key, value in node.items():
                names.add(key)
                if key == FIELD_NAME and isinstance(value, str):
                    names.add(value)
                collect(value)
        elif isinstance(node, list):
            for item in node:
                collect(item)

    if isinstance(document, dict):
        collect(document.get(FIELD_API_INDEX, {}))
        collect(document.get(FIELD_QUICK_REFERENCE, {}))
    return names


def check_replacements_resolve(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-031: every deprecations replacement exists in sdk-manifest.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    entries = _migration_deprecations(context)
    if not entries:
        # Conditional: no deprecation declares a replacement, so there
        # is nothing to resolve.
        return CheckOutcome.skipped(definition, SkipReason.CONDITION_NOT_APPLICABLE)
    known = _manifest_names(context)
    violations: list[Violation] = []
    for entry in entries:
        replacement = str(entry.get(FIELD_REPLACEMENT, ""))
        tail = replacement.rsplit(".", 1)[-1]
        if not replacement or (replacement not in known and tail not in known):
            violations.append(
                Violation.for_check(
                    definition,
                    f"replacement {replacement or '(empty)'!r} for "
                    f"{entry.get(FIELD_DEPRECATED)!r} not found in "
                    f"{FILE_SDK_MANIFEST}",
                    location=FILE_MIGRATION_GUIDE,
                )
            )
    if violations:
        return CheckOutcome.failed(definition, violations)
    return CheckOutcome.passed(definition)


def check_removal_versions(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-032: every removal_version is greater than the current release.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    entries = _migration_deprecations(context)
    if not entries:
        # Conditional, and tested before the version is read: with no
        # deprecations there is no removal version to compare, so a
        # wheel whose METADATA declares no version failed this check
        # for a reason it is not about — MIRI-PY-002 and 003 already
        # answer a missing version.
        return CheckOutcome.skipped(definition, SkipReason.CONDITION_NOT_APPLICABLE)
    current_raw = context.declared_version
    if current_raw is None:
        return _single_violation(definition, context, ["no wheel version to compare"])
    try:
        current = Version(current_raw)
    except InvalidVersion:
        return _single_violation(
            definition, context, [f"wheel version {current_raw!r} unparsable"]
        )
    violations: list[Violation] = []
    for entry in entries:
        raw = entry.get(FIELD_REMOVAL_VERSION)
        if raw is None:
            continue
        try:
            removal = Version(str(raw))
        except InvalidVersion:
            violations.append(
                Violation.for_check(
                    definition,
                    f"removal_version {raw!r} for {entry.get(FIELD_DEPRECATED)!r} "
                    "is not valid PEP 440",
                    location=FILE_MIGRATION_GUIDE,
                )
            )
            continue
        if removal <= current:
            violations.append(
                Violation.for_check(
                    definition,
                    f"removal_version {raw!r} for {entry.get(FIELD_DEPRECATED)!r} "
                    f"is not greater than the current release {current_raw!r}",
                    location=FILE_MIGRATION_GUIDE,
                )
            )
    if violations:
        return CheckOutcome.failed(definition, violations)
    return CheckOutcome.passed(definition)


def check_support_status(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-033: support.status in enum; deprecated/eol carry replacement.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    document = _lifecycle_document(context)
    if document is None:
        return _single_violation(
            definition, context, ["lifecycle.json missing or unparsable"]
        )
    support = document.support
    problems: list[str] = []
    status = support.status
    if status not in SUPPORT_STATUSES:
        problems.append(f"support.status {status!r} not in {sorted(SUPPORT_STATUSES)}")
    elif status in SUPPORT_STATUSES_NEEDING_REPLACEMENT and not support.replacement:
        problems.append(
            f"support.status {status!r} requires support.replacement (successor purl)"
        )
    if problems:
        return _single_violation(definition, context, problems)
    return CheckOutcome.passed(definition)
