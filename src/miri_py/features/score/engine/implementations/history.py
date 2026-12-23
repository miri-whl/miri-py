"""Previous-release checks (MIRI-PY-030).

Silent-removal detection compares the current wheel's API surface against the
previous release's. The prior release is supplied as a local wheel (CI keeps
the last artifact; `miri score --previous-release path.whl`) — fetching it
live via update_check is a future network-mode extension. Check 034 (grace
period) needs two or more prior releases and remains honestly forfeited.
"""

from __future__ import annotations

from ..constants import FIELD_API_INDEX, FIELD_DEPRECATED, FILE_SDK_MANIFEST
from ..context import WheelContext
from ..findings import CheckOutcome, SkipReason, Violation
from ..models import CheckDefinition
from ._shared import PublishedVersions, qualified_api_names
from .deprecation import _migration_deprecations, _names_match


def _api_surface(context: WheelContext) -> set[str] | None:
    """The public API component names from a wheel's sdk-manifest.

    Args:
        context: The wheel whose manifest to read.

    Returns:
        Top-level api_index component names, or None when the manifest is
        absent or unusable.
    """
    document, _error = context.agent_metadata_json(FILE_SDK_MANIFEST)
    if not isinstance(document, dict):
        return None
    api_index = document.get(FIELD_API_INDEX)
    if not isinstance(api_index, dict):
        return None
    # Methods included: this read only the top level, so deleting
    # `Client.from_env` between releases left the surface unchanged and
    # the check reported condition_not_applicable.
    return qualified_api_names(api_index)


def _absent_prior_release(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """What a missing prior release means for a previous-release check.

    The checklist's precedence rule: where a check is both conditional
    and capability-gated, evaluate the condition first.

    1. The condition provably does not apply — the index answers and
       lists no prior release — so the check is EXCLUDED. A first
       release has nothing to diff against, and the obligation never
       existed for it.
    2. The condition cannot be settled — no network, an unreachable
       index, or priors that exist but were not fetched — so the check
       is FORFEITED. A linter that merely cannot reach a predecessor
       cannot distinguish a first release from an unreachable one, and
       calling that "not applicable" would claim knowledge it lacks.

    Both leave the score untouched; they differ in what they assert. The
    forfeit is what makes conformance `undetermined` for a MUST, which
    is the honest report of not knowing.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        A skipped outcome carrying whichever reason applies.
    """
    from . import network as _network

    if not context.network_allowed:
        return CheckOutcome.skipped(definition, SkipReason.PREVIOUS_RELEASE_UNAVAILABLE)

    published = _network.fetch_published_versions(context)
    if published is None:
        return CheckOutcome.skipped(definition, SkipReason.PREVIOUS_RELEASE_UNAVAILABLE)

    release = context.declared_version or ""
    if PublishedVersions(versions=tuple(published)).is_first_release(release):
        return CheckOutcome.skipped(definition, SkipReason.CONDITION_NOT_APPLICABLE)
    return CheckOutcome.skipped(definition, SkipReason.PREVIOUS_RELEASE_UNAVAILABLE)


def check_no_silent_removals(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-030: interfaces removed since the prior release were announced.

    Every public interface present in the previous release's sdk-manifest but
    absent from the current one must have appeared in the previous release's
    deprecations inventory.

    Args:
        context: The wheel under analysis (must carry ``previous_wheel``).
        definition: The standard definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    previous = context.previous_wheel
    if previous is None:
        return _absent_prior_release(context, definition)
    previous_surface = _api_surface(previous)
    current_surface = _api_surface(context)
    if previous_surface is None or current_surface is None:
        # The release WAS supplied and WAS readable; it simply carries
        # no api_index to compare against — a pre-Miri predecessor, or
        # one whose metadata was stripped. Reporting it as unavailable
        # states something false and sends a reader to `--previous-
        # release`, which they already passed (miri-py #33). 0.8.0
        # opened the skip-reason set for exactly this.
        return CheckOutcome.skipped(definition, SkipReason.COMPARISON_NOT_POSSIBLE)
    removed = sorted(previous_surface - current_surface)
    if not removed:
        # Conditional: the release removed nothing, so there is no
        # removal to have announced. Reported as not applicable rather
        # than as a pass, which read as "removals were checked and were
        # announced" about a release with no removals.
        return CheckOutcome.skipped(definition, SkipReason.CONDITION_NOT_APPLICABLE)
    announced = [
        str(entry.get(FIELD_DEPRECATED, ""))
        for entry in _migration_deprecations(previous)
    ]
    violations = [
        Violation.for_check(
            definition,
            f"public interface {name!r} removed without prior deprecation",
            location=f"{previous.wheel_path.name} -> {context.wheel_path.name}",
        )
        for name in removed
        if not any(_names_match(listed, name) for listed in announced)
    ]
    if violations:
        population = (
            len(removed) if definition.severity.population_unit is not None else None
        )
        return CheckOutcome.failed(definition, violations, population=population)
    return CheckOutcome.passed(definition)


def check_grace_period(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-034: deprecated interfaces survive ≥2 releases before removal.

    Needs at least two prior releases: an interface removed in the current
    release must have been listed in the deprecations inventory of both the
    previous release and the one before it (the PEP 387-shaped window).

    Args:
        context: The wheel under analysis (must carry a two-deep
            ``previous_wheel`` chain).
        definition: The standard definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    previous = context.previous_wheel
    grandparent = previous.previous_wheel if previous is not None else None
    if previous is None or grandparent is None:
        return _absent_prior_release(context, definition)
    previous_surface = _api_surface(previous)
    current_surface = _api_surface(context)
    if previous_surface is None or current_surface is None:
        # The release WAS supplied and WAS readable; it simply carries
        # no api_index to compare against — a pre-Miri predecessor, or
        # one whose metadata was stripped. Reporting it as unavailable
        # states something false and sends a reader to `--previous-
        # release`, which they already passed (miri-py #33). 0.8.0
        # opened the skip-reason set for exactly this.
        return CheckOutcome.skipped(definition, SkipReason.COMPARISON_NOT_POSSIBLE)
    removed = sorted(previous_surface - current_surface)
    if not removed:
        # Conditional: nothing was removed, so no grace period applies.
        return CheckOutcome.skipped(definition, SkipReason.CONDITION_NOT_APPLICABLE)
    windows = [
        [
            str(entry.get(FIELD_DEPRECATED, ""))
            for entry in _migration_deprecations(release)
        ]
        for release in (previous, grandparent)
    ]
    violations = [
        Violation.for_check(
            definition,
            f"interface {name!r} removed after fewer than two deprecated " "releases",
            location=f"{grandparent.wheel_path.name} -> " f"{context.wheel_path.name}",
        )
        for name in removed
        if not all(
            any(_names_match(listed, name) for listed in window) for window in windows
        )
    ]
    if violations:
        population = (
            len(removed) if definition.severity.population_unit is not None else None
        )
        return CheckOutcome.failed(definition, violations, population=population)
    return CheckOutcome.passed(definition)
