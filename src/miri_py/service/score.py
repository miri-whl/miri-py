"""Scoring a wheel against the MIRI Standard checklist (`miri score`).

Runs every active check the vendored standard defines and builds the
lint-report-v1 document: the two scores (Conformance and Health), the
sections, and the Substance work order. The exit-code gates (`--fail-on`,
`--fail-under`) are decided here too, so the MCP server answers "would
this fail CI?" the same way the CLI does. Rendering stays with the CLI.

`execute=True` runs the wheel's code. Consent for that is the caller's
job: the CLI prompts or reads `--yes`, and the server will ask for a
confirm token.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

from miri_framework.cli.output import ErrorCode
from miri_framework.engine.models import Level
from miri_framework.engine.policy import get_policy
from miri_framework.scoring import GradeBand

from ..linter.checks import (
    CheckOutcome,
    CheckRegistry,
    OutcomeStatus,
    SkipReason,
    get_registry,
)
from ..linter.checks.constants import (
    DEFAULT_GATE_LEVEL,
    DEFAULT_HEALTH_PROFILE,
    HEALTH_METHOD_WEIGHTED_LINEAR,
    GateLevel,
)
from ..linter.checks.context import WheelContext
from ..linter.checks.lint_report import LintReport, ReportArtifact, RunRecord
from ..linter.checks.report import build_lint_report
from ..linter.checks.runner import LinterCapabilities, run_checks
from ..linter.checks.substance import (
    CONDITION_NOT_APPLICABLE,
    CONDITION_UNDETERMINED,
    measure_substance,
)
from ..linter.wheel_filename import WheelFilename
from .core import NullProgressSink, ProgressSink, ServiceError
from .previous_release import previous_release_warning

# The exit status for a call the caller must change: a missing wheel, or
# a floor that cannot honestly be applied.
EXIT_USAGE: Final[int] = 2
# The exit status for a wheel found wanting.
EXIT_FAILED: Final[int] = 1
EXIT_PASSED: Final[int] = 0

ERROR_NOT_A_WHEEL: Final[str] = "not a wheel file: {path}"
WARNING_NO_PRIOR: Final[str] = "no report at {path}; scoring without a delta"
WARNING_UNREADABLE_PRIOR: Final[str] = (
    "{path} is not a readable lint-report-v1 ({error}); scoring without a delta"
)
VERSION_FROM_NOWHERE: Final[str] = "unknown"

PROGRESS_CHECKS: Final[str] = "Running checks..."
PROGRESS_SUBSTANCE: Final[str] = "Measuring substance..."
PROGRESS_REPORT: Final[str] = "Building the report..."
PROGRESS_DONE: Final[str] = "✅ Scored"
SCORE_PHASES: Final[int] = 3


@dataclass(frozen=True)
class ScoreRun:
    """One scoring run: the report and what rendering it needs.

    Attributes:
        report: The lint-report-v1 document.
        outcomes: Every check's result, for the checks table and gates.
        registry: The vendored check definitions.
        artifact: What the wheel says it is.
        warnings: Conditions of the invocation a person should see; the
            previous-release ones are also attached to the report.
    """

    report: LintReport
    outcomes: list[CheckOutcome]
    registry: CheckRegistry
    artifact: ReportArtifact
    warnings: tuple[str, ...] = field(default=())


@dataclass(frozen=True)
class GateResult:
    """What the gates decided for one run.

    Attributes:
        exit_code: 0 when the run passes, 1 when the wheel was found
            wanting.
        message: Why a floor failed the run, for a person; empty
            otherwise. A failed MUST or SHOULD needs no message: the
            report already names it.
    """

    exit_code: int = EXIT_PASSED
    message: str = ""


def _earlier_report(path: Path | None) -> tuple[LintReport | None, str]:
    """Read a prior report to measure movement against.

    A missing or malformed prior is a warning, never a failure: the
    run that matters is this one, and refusing to score because an old
    file moved would be the tail wagging the dog.

    Args:
        path: The report JSON named by --compare-to.

    Returns:
        The parsed report, or None; and a warning saying why there is
        none, empty when there is nothing to say.
    """
    if path is None:
        return None, ""
    if not path.is_file():
        return None, WARNING_NO_PRIOR.format(path=path)
    try:
        return LintReport.model_validate_json(path.read_text(encoding="utf-8")), ""
    except (ValueError, OSError) as error:
        return None, WARNING_UNREADABLE_PRIOR.format(path=path, error=error)


def _document_conditions(outcomes: list[CheckOutcome]) -> dict[str, str]:
    """What each conditional document's governing check decided.

    A document whose check reports its condition absent is not owed,
    and a work order that demands it anyway contradicts the check table
    printed a page later. Which check governs which document is family
    policy (relations.yaml), not something this module decides.

    Args:
        outcomes: This run's check outcomes.

    Returns:
        Artifact name to verdict — "not_applicable" when the standard
        says it is not owed, "undetermined" when this run could not
        tell. Documents whose check reached a verdict are absent from
        the mapping and stay plainly owed.
    """
    governed = get_policy().conditional_documents
    verdicts: dict[str, str] = {}
    for outcome in outcomes:
        artifact = governed.get(outcome.check_id)
        if artifact is None or outcome.status is not OutcomeStatus.SKIPPED:
            continue
        verdicts[artifact] = (
            CONDITION_NOT_APPLICABLE
            if outcome.skip_reason is SkipReason.CONDITION_NOT_APPLICABLE
            else CONDITION_UNDETERMINED
        )
    return verdicts


def _artifact_of(wheel_path: Path) -> ReportArtifact:
    """What the wheel says it is.

    Was `_artifact_identity`, returning only a name and a version — so
    the report could say which package it had scored and nothing about
    what that package is. The rest of the block is METADATA quoted back.

    Args:
        wheel_path: The wheel being scored.

    Returns:
        The artifact block, with identity from METADATA when readable
        and from the filename otherwise.
    """
    context = WheelContext(wheel_path)
    # Fall back to the filename only when the wheel does not declare its
    # own identity. A name that is not a PEP 427 wheel name yields no
    # fallback rather than a guess: reading component one as a version
    # is how an interpreter tag became a version elsewhere.
    filename = WheelFilename.of(wheel_path)
    fallback_name = filename.distribution if filename else wheel_path.stem
    fallback_version = filename.version if filename else VERSION_FROM_NOWHERE
    return ReportArtifact(
        name=context.declared_name or fallback_name,
        import_name=context.package_import_name,
        version=context.declared_version or fallback_version,
        summary=context.declared_summary,
        author=context.declared_author,
        license=context.declared_license,
        requires_python=context.declared_requires_python,
        homepage=context.declared_homepage,
    )


def _should_failures(
    outcomes: list[CheckOutcome], registry: CheckRegistry
) -> list[str]:
    """SHOULD checks that failed on this run.

    The report publishes `must_failures` and nothing equivalent for
    SHOULD, so this reads the outcomes. The level comes from the
    registry, never from a local judgement.

    Args:
        outcomes: Every check's result.
        registry: The vendored definitions.

    Returns:
        The failing SHOULD check ids, sorted.
    """
    return sorted(
        outcome.check_id
        for outcome in outcomes
        if outcome.status is OutcomeStatus.FAILED
        and registry.get(outcome.check_id).level is Level.SHOULD
    )


def require_wheels(wheel_path: Path, previous_releases: Sequence[Path] = ()) -> None:
    """Refuse a run whose wheels are not files.

    Checked before anything else, consent for `--execute` included, so a
    mistyped path is reported as one rather than as a refusal to run it.

    Args:
        wheel_path: The wheel to score.
        previous_releases: Prior release wheels.

    Raises:
        ServiceError: INVALID_PACKAGE_PATH (exit 2) naming the first path
            that is not a file.
    """
    missing = [path for path in (wheel_path, *previous_releases) if not path.is_file()]
    if missing:
        raise ServiceError(
            ErrorCode.INVALID_PACKAGE_PATH,
            ERROR_NOT_A_WHEEL.format(path=missing[0]),
            exit_code=EXIT_USAGE,
        )


def score_wheel(
    wheel_path: Path,
    *,
    profile: str = DEFAULT_HEALTH_PROFILE,
    method: str = HEALTH_METHOD_WEIGHTED_LINEAR,
    previous_releases: Sequence[Path] = (),
    compare_to: Path | None = None,
    network: bool = False,
    execute: bool = False,
    progress: ProgressSink | None = None,
) -> ScoreRun:
    """Score a wheel against the vendored checklist.

    Args:
        wheel_path: The wheel to score.
        profile: The versioned severity-weight profile for Health.
        method: The Health-score method.
        previous_releases: Prior release wheels, newest first.
        compare_to: An earlier lint-report-v1 JSON to measure movement
            against.
        network: Whether checks may reach live endpoints.
        execute: Whether checks may run the wheel's code. The caller must
            already have the user's consent.
        progress: Where to report each phase.

    Returns:
        The run, with the report and what rendering it needs.

    Raises:
        ServiceError: INVALID_PACKAGE_PATH (exit 2) when the wheel or a
            previous release is not a file.
    """
    require_wheels(wheel_path, previous_releases)

    # The same-version warning was wired into `miri build` only, so the
    # command most people score with took `--previous-release` at its
    # word and said nothing (miri-py #51, second round).
    run_warnings = [
        text
        for prior in previous_releases
        if (text := previous_release_warning(wheel_path, prior))
    ]

    sink = progress or NullProgressSink()
    task = sink.task(PROGRESS_CHECKS, total=SCORE_PHASES)
    registry = get_registry()
    outcomes = run_checks(
        wheel_path,
        registry,
        LinterCapabilities(execution=execute, network=network),
        previous_wheel_paths=list(previous_releases),
    )
    sink.update(task, description=PROGRESS_SUBSTANCE, completed=1)
    artifact = _artifact_of(wheel_path)
    # The coverage lenses ride the report beside the score, so 99%
    # can never be read alone (report data, never a score input).
    substance = measure_substance(
        WheelContext(wheel_path),
        executed=execute,
        conditions=_document_conditions(outcomes),
    )
    sink.update(task, description=PROGRESS_REPORT, completed=2)
    earlier, prior_warning = _earlier_report(compare_to)
    report = build_lint_report(
        outcomes,
        registry,
        artifact.name,
        artifact.version,
        run=RunRecord(
            execution=execute,
            network=network,
            previous_releases=len(previous_releases),
        ),
        compare_to=earlier,
        profile=profile,
        method=method,
        substance=substance,
        artifact=artifact,
    )
    if run_warnings:
        # Attached rather than passed through `build_lint_report`: these
        # are conditions of the invocation, not of the checks, and the
        # builder reads outcomes. Absent when empty, so no consumer sees
        # a new key unless there is something in it.
        report = report.model_copy(update={"warnings": run_warnings})
    sink.update(task, description=PROGRESS_DONE, completed=SCORE_PHASES)

    warnings = (*run_warnings, prior_warning) if prior_warning else tuple(run_warnings)
    return ScoreRun(
        report=report,
        outcomes=outcomes,
        registry=registry,
        artifact=artifact,
        warnings=warnings,
    )


def apply_gates(
    run: ScoreRun,
    *,
    fail_on: str = DEFAULT_GATE_LEVEL,
    fail_under: float | None = None,
    allow_undetermined: bool = False,
) -> GateResult:
    """Decide whether a run fails the caller's gates.

    Exit 1 means the artifact was found wanting, so it is reserved for a
    check that actually FAILED. `undetermined` is not non-conformance:
    the obligation applied and nobody checked it, and reporting that as
    a failure asserts something no one established. This follows the
    tri-state `check-update` already uses, where an offline run answers
    `update_available: null` and exits 0: not knowing is a successful
    answer (MIRI-CLI-027). The verdict line says UNDETERMINED; the exit
    code does not overstate it.

    With no flags this is exactly the MUST gate it has always been.

    Args:
        run: The scoring run to judge.
        fail_on: The checklist level that fails the run.
        fail_under: A Conformance floor, when the caller set one.
        allow_undetermined: Whether to gate on an unassessable score.

    Returns:
        The exit status the run earns, with a message when a floor
        failed it.

    Raises:
        ServiceError: USAGE_ERROR (exit 2) when a floor is asked of an
            UNDETERMINED verdict without `allow_undetermined`.
    """
    report = run.report
    failures = list(report.scores.conformance_detail.must_failures)
    if fail_on == GateLevel.SHOULD:
        failures.extend(_should_failures(run.outcomes, run.registry))

    if failures:
        return GateResult(exit_code=EXIT_FAILED)

    if fail_under is None:
        return GateResult()

    scores = report.scores
    # A percentage of a denominator that unassessed MUSTs have shrunk
    # flatters the wheel: a run that could assess five points and passed
    # them all reads 100. Refusing is the difference between a floor and
    # a number that happens to be high.
    if scores.grade == GradeBand.UNDETERMINED.value and not allow_undetermined:
        raise ServiceError(
            ErrorCode.USAGE_ERROR,
            f"--fail-under {fail_under:g} cannot be applied to an "
            f"UNDETERMINED verdict: {len(scores.conformance_detail.undetermined)} "
            "check(s) went unassessed, so the score is a percentage of "
            f"{scores.effective_denominator:g} assessed points rather than of "
            "the checklist. Supply the missing capabilities "
            "(--execute, --previous-release) or pass --allow-undetermined.",
            exit_code=EXIT_USAGE,
        )

    if scores.conformance < fail_under:
        return GateResult(
            exit_code=EXIT_FAILED,
            message=(
                f"Conformance {scores.conformance:g} is below the floor "
                f"of {fail_under:g} "
                f"({scores.earned:g} of {scores.effective_denominator:g} "
                "assessed points)."
            ),
        )
    return GateResult()
