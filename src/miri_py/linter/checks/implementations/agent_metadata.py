"""Category B checks: agent metadata core (MIRI-PY-006…013)."""

from __future__ import annotations

from ..constants import (
    BUILD_WINDOW_TOLERANCE_SECONDS,
    FIELD_GENERATED_AT,
    FIELD_SDK_VERSION,
    FILE_API_GRAPH,
    FILE_EXT_JSON,
    FILE_MIGRATION_GUIDE,
    FILE_SDK_MANIFEST,
    FILE_USAGE_PATTERNS,
)
from ..context import WheelContext
from ..findings import CheckOutcome, OutcomeStatus, SkipReason, Violation
from ..models import CheckDefinition
from ._shared import _schema_check, _single_violation


def check_agent_metadata_present(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-006: the agent-metadata/ directory exists in the package.

    Args:
        context: The wheel under analysis.
        definition: The committee definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    if context.has_agent_metadata_dir:
        return CheckOutcome.passed(definition)
    return _single_violation(definition, context, ["no agent-metadata/ directory"])


def check_sdk_manifest(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-007: sdk-manifest.json present and schema-valid.

    Args:
        context: The wheel under analysis.
        definition: The committee definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    return _schema_check(context, definition, FILE_SDK_MANIFEST, required=True)


def check_usage_patterns(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-008: usage-patterns.json present and schema-valid.

    Args:
        context: The wheel under analysis.
        definition: The committee definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    return _schema_check(context, definition, FILE_USAGE_PATTERNS, required=True)


def check_migration_guide(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-009: migration-guide.json for non-initial releases (conditional).

    Whether this release is non-initial cannot be determined offline; when the
    file is absent the condition is treated as not applicable (full weight,
    normative per the check-requirements response §2), and when present it
    must validate.

    Args:
        context: The wheel under analysis.
        definition: The committee definition of this check.

    Returns:
        The check outcome (validated, or condition-not-applicable skip).
    """
    if FILE_MIGRATION_GUIDE not in context.agent_metadata_files:
        return CheckOutcome.skipped(definition, SkipReason.CONDITION_NOT_APPLICABLE)
    return _schema_check(context, definition, FILE_MIGRATION_GUIDE, required=False)


def check_api_graph(context: WheelContext, definition: CheckDefinition) -> CheckOutcome:
    """MIRI-PY-010: api-graph.json, if present, validates against its schema.

    Args:
        context: The wheel under analysis.
        definition: The committee definition of this check.

    Returns:
        The check outcome (absent counts as a pass for this SHOULD check).
    """
    return _schema_check(context, definition, FILE_API_GRAPH, required=False)


def check_version_coherence(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-012: sdk_version in every metadata file equals the wheel version.

    Args:
        context: The wheel under analysis.
        definition: The committee definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    wheel_version = context.declared_version
    if wheel_version is None:
        return _single_violation(definition, context, ["no wheel version to compare"])
    violations: list[Violation] = []
    for basename in sorted(context.agent_metadata_files):
        if not basename.endswith(FILE_EXT_JSON):
            continue
        document, _error = context.agent_metadata_json(basename)
        if not isinstance(document, dict):
            continue
        declared = document.get(FIELD_SDK_VERSION)
        if declared is not None and str(declared) != wheel_version:
            violations.append(
                Violation.for_check(
                    definition,
                    f"sdk_version {declared!r} != wheel version {wheel_version!r}",
                    location=basename,
                )
            )
    if violations:
        return CheckOutcome.failed(definition, violations)
    return CheckOutcome.passed(definition)


def check_json_hygiene(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-013: all metadata files parse as strict UTF-8 RFC 8259 JSON.

    Args:
        context: The wheel under analysis.
        definition: The committee definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    json_files = [
        basename
        for basename in sorted(context.agent_metadata_files)
        if basename.endswith(FILE_EXT_JSON)
    ]
    violations: list[Violation] = []
    for basename in json_files:
        _document, error = context.agent_metadata_json(basename)
        if error is not None:
            violations.append(Violation.for_check(definition, error, location=basename))
    population = (
        len(json_files) if definition.severity.population_unit is not None else None
    )
    if violations:
        return CheckOutcome.failed(definition, violations, population=population)
    return CheckOutcome(
        check_id=definition.id,
        status=OutcomeStatus.PASSED,
        population=population,
    )


def check_build_time_generation(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-011: generated_at timestamps sit within the build window.

    Offline determination: every metadata document's generated_at must parse
    and must not postdate the newest archive member beyond clock-skew
    tolerance — metadata edited after packaging cannot predate its archive.

    Args:
        context: The wheel under analysis.
        definition: The committee definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    import datetime as _datetime

    newest = context.newest_member_timestamp
    if newest is None and context.archive is None:
        return _single_violation(definition, context, ["unreadable archive"])
    if newest is None:
        # Reproducible build: archive timestamps are fixed, so only sanity
        # applies — generated_at must parse and not sit in the future.
        newest = _datetime.datetime.now(_datetime.timezone.utc).replace(tzinfo=None)
    violations: list[Violation] = []
    for basename in sorted(context.agent_metadata_files):
        if not basename.endswith(FILE_EXT_JSON):
            continue
        document, _error = context.agent_metadata_json(basename)
        if not isinstance(document, dict) or FIELD_GENERATED_AT not in document:
            continue
        raw = str(document[FIELD_GENERATED_AT])
        try:
            stamp = _datetime.datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            violations.append(
                Violation.for_check(
                    definition,
                    f"generated_at {raw!r} is not an ISO timestamp",
                    location=basename,
                )
            )
            continue
        naive = stamp.replace(tzinfo=None)
        skew = (naive - newest).total_seconds()
        if skew > BUILD_WINDOW_TOLERANCE_SECONDS:
            violations.append(
                Violation.for_check(
                    definition,
                    f"generated_at {raw!r} postdates packaging by {skew:.0f}s",
                    location=basename,
                )
            )
    if violations:
        return CheckOutcome.failed(definition, violations)
    return CheckOutcome.passed(definition)
