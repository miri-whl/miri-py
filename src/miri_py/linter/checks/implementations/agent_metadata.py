"""Category B checks: agent metadata core (MIRI-PY-006…013)."""

from __future__ import annotations

from miri_framework.json_types import JsonObject

from ..constants import (
    BUILD_WINDOW_TOLERANCE_SECONDS,
    CODE_INDEX_KEY_FORMAT,
    CODE_INDEX_KEY_PATH,
    CODE_INDEX_SUFFIXES,
    FIELD_API_INDEX,
    FIELD_BREAKING_CHANGES,
    FIELD_DEPRECATIONS,
    FIELD_GENERATED_AT,
    FIELD_SDK_VERSION,
    FIELD_SUMMARY,
    FILE_EXT_JSON,
    FILE_MIGRATION_GUIDE,
    FILE_SDK_MANIFEST,
    MANIFEST_KEY_CODE_INDEX,
    SPECIFIED_METADATA_FILES,
    CodeIndexFormat,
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
        # Absent and orphaned both leave the consumer with nothing, but
        # they need opposite remedies: one producer has to write these
        # documents, the other has already written them and has to move
        # them. Telling the second to write what they have is how a
        # report loses a reader.
        orphaned = context.archive_agent_metadata_files
        if orphaned:
            where = sorted(orphaned.values())[0].rsplit("/", 1)[0]
            return _single_violation(
                definition,
                context,
                [
                    f"agent-metadata/ ships at {where}, outside the import "
                    "package, so it installs detached from the code and no "
                    "consumer can read it"
                ],
            )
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


def _reports_nothing(document: JsonObject) -> bool:
    """Whether a migration guide describes no migration at all.

    An all-zeros guide validates against migration-guide-v1.json, so
    presence and schema validity are satisfied by a document that says
    nothing. That is the same defect MIRI-PY-008 was given an
    anti-vacuity clause for, in the other version-dependent document.

    Args:
        document: The parsed guide.

    Returns:
        True when both lists are empty and every summary count is zero.
    """
    for field in (FIELD_DEPRECATIONS, FIELD_BREAKING_CHANGES):
        entries = document.get(field)
        if isinstance(entries, list) and entries:
            return False
    summary = document.get(FIELD_SUMMARY)
    if isinstance(summary, dict):
        if any(
            value
            for value in summary.values()
            if isinstance(value, int | float) and not isinstance(value, bool)
        ):
            return False
    return True


def _surface_moved(context: WheelContext) -> bool:
    """Whether this release's api_index differs from the prior one's.

    The vacuity clause fires on a MEASURED delta rather than on
    emptiness alone, because the honest all-zeros case is a release that
    genuinely changed nothing. Without a prior release to compare
    against there is no measurement, so nothing is claimed.

    Args:
        context: The wheel under analysis.

    Returns:
        True only when both surfaces are readable and they differ.
    """
    previous = context.previous_wheel
    if previous is None:
        return False
    current_surface = _api_component_names(context)
    prior_surface = _api_component_names(previous)
    if current_surface is None or prior_surface is None:
        return False
    return current_surface != prior_surface


def _api_component_names(context: WheelContext) -> set[str] | None:
    """The top-level api_index names a wheel declares.

    Args:
        context: The wheel whose manifest to read.

    Returns:
        The names, or None when the manifest is absent or unusable.
    """
    document, _error = context.agent_metadata_json(FILE_SDK_MANIFEST)
    if not isinstance(document, dict):
        return None
    api_index = document.get(FIELD_API_INDEX)
    if not isinstance(api_index, dict):
        return None
    return set(api_index.keys())


def _vacuity_violation(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome | None:
    """The all-zeros-guide violation, when this release earns one.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The failing outcome, or None when the clause does not fire.
    """
    document, _error = context.agent_metadata_json(FILE_MIGRATION_GUIDE)
    if not isinstance(document, dict):
        return None
    if not _reports_nothing(document) or not _surface_moved(context):
        return None
    return _single_violation(
        definition,
        context,
        [
            "migration-guide.json reports no deprecations, no breaking "
            "changes and every summary count zero, while api_index "
            "differs from the previous release — it validates and "
            "describes no migration"
        ],
    )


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
    outcome = _schema_check(context, definition, FILE_MIGRATION_GUIDE, required=False)
    if outcome.status is not OutcomeStatus.PASSED:
        return outcome
    return _vacuity_violation(context, definition) or outcome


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
    return _vacuity_violation(context, definition) or outcome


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


def _declared_code_index(context: WheelContext) -> JsonObject | None:
    """The `code_index` object `sdk-manifest.json` declares, if any.

    Args:
        context: The wheel under analysis.

    Returns:
        The object, or None when no manifest ships or it declares none.
    """
    document, _ = context.agent_metadata_json(FILE_SDK_MANIFEST)
    if not isinstance(document, dict):
        return None
    declared = document.get(MANIFEST_KEY_CODE_INDEX)
    return declared if isinstance(declared, dict) else None


def _shipped_index_members(context: WheelContext) -> list[str]:
    """Index files carried under `.dist-info/`, by extension.

    Args:
        context: The wheel under analysis.

    Returns:
        Member paths, sorted.
    """
    if context.dist_info is None:
        return []
    prefix = f"{context.dist_info}/"
    return sorted(
        name
        for name in context.names
        if name.startswith(prefix) and name.endswith(CODE_INDEX_SUFFIXES)
    )


def check_code_index_declared(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-045: a precomputed code index ships and the manifest says where.

    Bidirectional, like `MIRI-PY-038` over `TEMPLATES.json`: a pointer
    with no file is a promise the consumer cannot keep, and a file with
    no pointer is an artifact the consumer cannot discover. Both are
    failures of the same property — that a consumer can decide whether
    it can read the index *before* opening it, and fall back to
    `api_index` when it cannot.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    declared = _declared_code_index(context)
    shipped = _shipped_index_members(context)

    if declared is None:
        if shipped:
            return _single_violation(
                definition,
                context,
                [
                    f"{shipped[0]} ships under .dist-info/ but "
                    f"{FILE_SDK_MANIFEST} declares no {MANIFEST_KEY_CODE_INDEX}, "
                    "so no consumer can discover it or learn its format"
                ],
            )
        return _single_violation(
            definition,
            context,
            [
                "no precomputed code index ships under .dist-info/ and "
                f"{FILE_SDK_MANIFEST} declares no {MANIFEST_KEY_CODE_INDEX}"
            ],
        )

    violations: list[Violation] = []
    path = declared.get(CODE_INDEX_KEY_PATH)
    declared_format = declared.get(CODE_INDEX_KEY_FORMAT)

    if not isinstance(path, str) or not path:
        violations.append(
            Violation.for_check(
                definition,
                f"{MANIFEST_KEY_CODE_INDEX} declares no {CODE_INDEX_KEY_PATH}",
                location=FILE_SDK_MANIFEST,
            )
        )
    else:
        if path not in context.names:
            violations.append(
                Violation.for_check(
                    definition,
                    f"{MANIFEST_KEY_CODE_INDEX}.{CODE_INDEX_KEY_PATH} names "
                    f"{path!r}, which the wheel does not carry",
                    location=FILE_SDK_MANIFEST,
                )
            )
        else:
            # A carried file absent from RECORD is uninstallable and
            # unverifiable: the installer neither writes it nor knows it
            # was meant to be there.
            recorded = context.record_paths
            if recorded is not None and path not in recorded:
                violations.append(
                    Violation.for_check(
                        definition,
                        f"{path} ships but is unlisted in RECORD",
                        location=path,
                    )
                )

    if declared_format not in tuple(CodeIndexFormat):
        allowed = ", ".join(sorted(f.value for f in CodeIndexFormat))
        violations.append(
            Violation.for_check(
                definition,
                f"{MANIFEST_KEY_CODE_INDEX}.{CODE_INDEX_KEY_FORMAT} is "
                f"{declared_format!r}, outside the closed set ({allowed})",
                location=FILE_SDK_MANIFEST,
            )
        )

    undeclared = [name for name in shipped if name != path]
    violations.extend(
        Violation.for_check(
            definition,
            f"{name} ships under .dist-info/ but no "
            f"{MANIFEST_KEY_CODE_INDEX} pointer declares it",
            location=name,
        )
        for name in undeclared
    )

    if violations:
        return CheckOutcome.failed(definition, violations)
    return CheckOutcome.passed(definition)
