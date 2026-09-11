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
    SPECIFIED_METADATA_FILES,
)
from ..context import WheelContext
from ..findings import CheckOutcome, OutcomeStatus, SkipReason, Violation
from ..models import CheckDefinition
from ._shared import (
    MigrationVersions,
    PublishedVersions,
    _schema_check,
    _single_violation,
)


def check_agent_metadata_present(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-006: the agent-metadata/ directory exists and holds files.

    One of three clauses was implemented. The definition also fires when
    "the directory exists but contains none of the files the
    specification defines" and when "the directory's files are present
    but unreadable (zero-byte or undecodable)" — so a wheel shipping an
    empty `agent-metadata/`, or one holding nothing but zero-byte files,
    passed the check that the whole cascade hangs off.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    if not context.has_agent_metadata_dir:
        return _single_violation(definition, context, ["no agent-metadata/ directory"])

    files = context.agent_metadata_files
    if not files:
        return _single_violation(
            definition, context, ["agent-metadata/ contains no files"]
        )

    if not set(files) & set(SPECIFIED_METADATA_FILES):
        return _single_violation(
            definition,
            context,
            [
                "agent-metadata/ contains none of the files the "
                f"specification defines ({', '.join(SPECIFIED_METADATA_FILES)})"
            ],
        )

    unreadable = [
        basename
        for basename, member in sorted(files.items())
        if not (context.read_text(member) or "").strip()
    ]
    if unreadable:
        return _single_violation(
            definition,
            context,
            [
                f"agent-metadata/{basename} is zero-byte or unreadable"
                for basename in unreadable
            ],
        )

    return CheckOutcome.passed(definition)


def check_sdk_manifest(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-007: sdk-manifest.json present and schema-valid.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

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
        definition: The standard definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    return _schema_check(context, definition, FILE_USAGE_PATTERNS, required=True)


def _offline_migration_outcome(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-009 without the network, per the standard's fallback.

    The registry is never contacted (check-requirements response §2): an
    absent guide is not applicable, and a present one is schema-checked.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The outcome.
    """
    if FILE_MIGRATION_GUIDE not in context.agent_metadata_files:
        return CheckOutcome.skipped(definition, SkipReason.CONDITION_NOT_APPLICABLE)
    return _schema_check(context, definition, FILE_MIGRATION_GUIDE, required=False)


def _missing_guide_outcome(
    context: WheelContext,
    definition: CheckDefinition,
    priors: tuple[str, ...],
) -> CheckOutcome:
    """The outcome for a wheel that ships no migration guide.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.
        priors: The published releases that came before this one.

    Returns:
        Not applicable for a first release; a violation for any wheel
        with published priors.
    """
    if not priors:
        return CheckOutcome.skipped(definition, SkipReason.CONDITION_NOT_APPLICABLE)
    return _single_violation(
        definition,
        context,
        [
            f"non-initial release ({len(priors)} published prior "
            "version(s)) ships no agent-metadata/migration-guide.json"
        ],
    )


def _guide_violations(
    definition: CheckDefinition,
    versions: MigrationVersions,
    release: str,
    priors: tuple[str, ...],
) -> list[Violation]:
    """What a present migration guide gets wrong about its versions.

    Args:
        definition: The standard definition of this check.
        versions: The guide's declared version pair.
        release: The wheel's declared version.
        priors: The published releases that came before it.

    Returns:
        One violation per mismatch, empty when the guide is coherent.
    """
    violations: list[Violation] = []
    if not versions.describes_release(release):
        violations.append(
            Violation.for_check(
                definition,
                f"to_version {versions.to_version!r} != wheel version {release!r}",
                location=FILE_MIGRATION_GUIDE,
            )
        )
    if (
        versions.from_version
        and priors
        and not versions.names_a_published_version(priors)
    ):
        violations.append(
            Violation.for_check(
                definition,
                f"from_version {versions.from_version!r} names no published "
                "prior release line",
                location=FILE_MIGRATION_GUIDE,
            )
        )
    return violations


def check_migration_guide(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-009: migration-guide.json for non-initial releases (network).

    The "non-initial release" trigger is resolved against the declared
    registry's PEP 691 versions list — the reason this check carries the
    network requirement. A release with published priors that ships no guide
    fails; a first release without one is condition-not-applicable. When the
    document is present it must validate, its to_version must equal the wheel
    version, and its from_version must name a published prior release line.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    from . import network as _network

    if not context.network_allowed:
        return _offline_migration_outcome(context, definition)

    published = _network.fetch_published_versions(context)
    if published is None:
        return CheckOutcome.skipped(definition, SkipReason.NETWORK_UNAVAILABLE)

    release = context.declared_version or ""
    priors = PublishedVersions(versions=tuple(published)).priors_of(release)

    if FILE_MIGRATION_GUIDE not in context.agent_metadata_files:
        return _missing_guide_outcome(context, definition, priors)

    outcome = _schema_check(context, definition, FILE_MIGRATION_GUIDE, required=False)
    if outcome.status is not OutcomeStatus.PASSED:
        return outcome

    document, _error = context.agent_metadata_json(FILE_MIGRATION_GUIDE)
    if not isinstance(document, dict):
        return outcome

    violations = _guide_violations(
        definition,
        MigrationVersions.model_validate(document),
        release,
        priors,
    )
    if violations:
        return CheckOutcome.failed(definition, violations)
    return outcome


def check_api_graph(context: WheelContext, definition: CheckDefinition) -> CheckOutcome:
    """MIRI-PY-010: api-graph.json, if present, validates against its schema.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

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
        definition: The standard definition of this check.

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
        definition: The standard definition of this check.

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

    Implements all four standard firing clauses: generated_at absent or
    unparsable in any metadata document; generated_at predating the build
    beyond tolerance (stale metadata copied into a fresh build); the stamps
    across files spreading wider than one build run's tolerance; and
    generated_at postdating the build (file edited after packaging). All
    comparisons are UTC-normalized. For reproducible builds (fixed archive
    timestamps) only the parse, spread, and not-in-the-future clauses apply.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    import datetime as _datetime

    def _to_naive_utc(stamp: _datetime.datetime) -> _datetime.datetime:
        if stamp.tzinfo is not None:
            return stamp.astimezone(_datetime.UTC).replace(tzinfo=None)
        return stamp

    if context.archive is None:
        return _single_violation(definition, context, ["unreadable archive"])
    newest = context.newest_member_timestamp
    reproducible = newest is None
    # Reproducible build: archive timestamps are fixed, so the build
    # moment is unknowable — sanity bound is "not in the future".
    build_reference = (
        newest
        if newest is not None
        else _datetime.datetime.now(_datetime.UTC).replace(tzinfo=None)
    )
    violations: list[Violation] = []
    parsed_stamps: dict[str, _datetime.datetime] = {}
    for basename in sorted(context.agent_metadata_files):
        if not basename.endswith(FILE_EXT_JSON):
            continue
        document, _error = context.agent_metadata_json(basename)
        if not isinstance(document, dict):
            continue
        if FIELD_GENERATED_AT not in document:
            violations.append(
                Violation.for_check(
                    definition,
                    "generated_at is absent",
                    location=basename,
                )
            )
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
        naive = _to_naive_utc(stamp)
        parsed_stamps[basename] = naive
        skew = (naive - build_reference).total_seconds()
        if skew > BUILD_WINDOW_TOLERANCE_SECONDS:
            violations.append(
                Violation.for_check(
                    definition,
                    f"generated_at {raw!r} postdates packaging by {skew:.0f}s",
                    location=basename,
                )
            )
        elif not reproducible and -skew > BUILD_WINDOW_TOLERANCE_SECONDS:
            violations.append(
                Violation.for_check(
                    definition,
                    f"generated_at {raw!r} predates packaging by {-skew:.0f}s "
                    "(stale metadata copied into this build)",
                    location=basename,
                )
            )
    if len(parsed_stamps) > 1:
        oldest = min(parsed_stamps, key=parsed_stamps.get)  # type: ignore[arg-type]
        newest_doc = max(parsed_stamps, key=parsed_stamps.get)  # type: ignore[arg-type]
        spread = (parsed_stamps[newest_doc] - parsed_stamps[oldest]).total_seconds()
        if spread > BUILD_WINDOW_TOLERANCE_SECONDS:
            violations.append(
                Violation.for_check(
                    definition,
                    f"generated_at stamps spread {spread:.0f}s across files "
                    f"({oldest} … {newest_doc}) — wider than one build run",
                    location=context.wheel_path.name,
                )
            )
    if violations:
        return CheckOutcome.failed(definition, violations)
    return CheckOutcome.passed(definition)
