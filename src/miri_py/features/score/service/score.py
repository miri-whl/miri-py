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

import time
from collections.abc import Sequence
from dataclasses import dataclass
from enum import IntEnum
from pathlib import Path
from typing import Final

from miri_framework.cli.output import ErrorCode
from miri_framework.engine.models import Level
from miri_framework.engine.policy import get_policy

from ....core.service import NullProgressSink, ProgressSink, ServiceError
from ..engine import (
    CheckOutcome,
    CheckRegistry,
    SkipReason,
    get_registry,
)
from ..engine.constants import (
    DEFAULT_HEALTH_PROFILE,
    HEALTH_METHOD_WEIGHTED_LINEAR,
    DocumentCondition,
    GateLevel,
)
from ..engine.context import WheelContext
from ..engine.lint_report import LintReport, ReportArtifact, RunRecord
from ..engine.report import build_lint_report
from ..engine.runner import LinterCapabilities, run_checks
from ..engine.substance import measure_substance
from .execution import ExecutionConsent
from .previous_release import previous_release_warning

ERROR_NOT_A_WHEEL: Final[str] = "not a wheel file: {path}"
ERROR_UNDETERMINED_FLOOR: Final[str] = (
    "--fail-under {floor:g} cannot be applied to an UNDETERMINED verdict: "
    "{unassessed} check(s) went unassessed, so the score is a percentage of "
    "{denominator:g} assessed points rather than of the checklist. Supply the "
    "missing capabilities (--execute, --previous-release) or pass "
    "--allow-undetermined."
)
MESSAGE_BELOW_FLOOR: Final[str] = (
    "Conformance {score:g} is below the floor of {floor:g} "
    "({earned:g} of {denominator:g} assessed points)."
)
WARNING_NO_PRIOR: Final[str] = "no report at {path}; scoring without a delta"
WARNING_UNREADABLE_PRIOR: Final[str] = (
    "{path} is not a readable lint-report-v1 ({error}); scoring without a delta"
)

PROGRESS_CHECKS: Final[str] = "Running checks..."
PROGRESS_SUBSTANCE: Final[str] = "Measuring substance..."
PROGRESS_REPORT: Final[str] = "Building the report..."
PROGRESS_DONE: Final[str] = "✅ Scored"
SCORE_PHASES: Final[int] = 3
#: The run is timed in nanoseconds and published in milliseconds.
NANOSECONDS_PER_MILLISECOND: Final[int] = 1_000_000


class GateExit(IntEnum):
    """The exit status a scoring run earns.

    Three `Final[int]` constants before: a closed set, which is what an
    enum is for. An `IntEnum`, so it is the status itself wherever an
    exit code is expected.
    """

    #: Every gate held.
    PASSED = 0
    #: The wheel was found wanting: a check at the gated level failed,
    #: or the score fell below the floor.
    FAILED = 1
    #: The call must change: a missing wheel, or a floor that cannot
    #: honestly be applied.
    USAGE = 2


@dataclass(frozen=True)
class GateResult:
    """What the gates decided for one run.

    Attributes:
        exit_code: Whether the run passes or the wheel was found wanting.
        message: Why a floor failed the run, for a person; empty
            otherwise. A failed MUST or SHOULD needs no message: the
            report already names it.
    """

    exit_code: GateExit = GateExit.PASSED
    message: str = ""


@dataclass(frozen=True)
class ScoreRun:
    """One scoring run: the report, what rendering it needs, and its gates.

    Attributes:
        report: The lint-report-v1 document.
        outcomes: Every check's result, for the checks table and gates.
        registry: The vendored check definitions.
        artifact: What the wheel says it is.
        prior_report_warning: Why `--compare-to` gave no delta; empty
            when it did, or was not asked for.
    """

    report: LintReport
    outcomes: list[CheckOutcome]
    registry: CheckRegistry
    artifact: ReportArtifact
    prior_report_warning: str = ""

    def warnings(self) -> tuple[str, ...]:
        """Conditions of the invocation a person should see.

        The previous-release warnings ride on the report itself; the
        prior-report one does not, because it is about this machine's
        files rather than the wheel.

        Returns:
            Each warning once, report warnings first.
        """
        attached = tuple(self.report.warnings or ())
        if not self.prior_report_warning:
            return attached
        return (*attached, self.prior_report_warning)

    def failures_at(self, level: GateLevel) -> list[str]:
        """The checks that fail a run gated at a level.

        The report publishes MUST failures; SHOULD failures are read off
        the outcomes, with each check's level from the registry, never
        from a local judgement.

        Args:
            level: The lowest checklist level that fails the run.

        Returns:
            The failing check ids: MUSTs first, then SHOULDs, sorted.
        """
        failures = self.report.scores.must_failures()
        if level is not GateLevel.SHOULD:
            return failures
        return failures + sorted(
            outcome.check_id
            for outcome in self.outcomes
            if outcome.is_failed()
            and self.registry.get(outcome.check_id).level is Level.SHOULD
        )

    def gate(
        self,
        *,
        fail_on: GateLevel = GateLevel.MUST,
        fail_under: float | None = None,
        allow_undetermined: bool = False,
    ) -> GateResult:
        """Decide whether this run fails the caller's gates.

        Exit 1 means the artifact was found wanting, so it is reserved
        for a check that actually FAILED. `undetermined` is not
        non-conformance: the obligation applied and nobody checked it,
        and reporting that as a failure asserts something no one
        established. This follows the tri-state `check-update` already
        uses, where an offline run answers `update_available: null` and
        exits 0: not knowing is a successful answer (MIRI-CLI-027). The
        verdict line says UNDETERMINED; the exit code does not overstate
        it.

        With no arguments this is exactly the MUST gate it has always been.

        Args:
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
        if self.failures_at(fail_on):
            return GateResult(exit_code=GateExit.FAILED)
        if fail_under is None:
            return GateResult()

        scores = self.report.scores
        # A percentage of a denominator that unassessed MUSTs have shrunk
        # flatters the wheel: a run that could assess five points and
        # passed them all reads 100. Refusing is the difference between a
        # floor and a number that happens to be high.
        if scores.is_undetermined() and not allow_undetermined:
            raise ServiceError(
                ErrorCode.USAGE_ERROR,
                ERROR_UNDETERMINED_FLOOR.format(
                    floor=fail_under,
                    unassessed=scores.unassessed_musts(),
                    denominator=scores.effective_denominator,
                ),
                exit_code=GateExit.USAGE,
            )
        if scores.falls_below(fail_under):
            return GateResult(
                exit_code=GateExit.FAILED,
                message=MESSAGE_BELOW_FLOOR.format(
                    score=scores.conformance,
                    floor=fail_under,
                    earned=scores.earned,
                    denominator=scores.effective_denominator,
                ),
            )
        return GateResult()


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


def _document_conditions(
    outcomes: list[CheckOutcome],
) -> dict[str, DocumentCondition]:
    """What each conditional document's governing check decided.

    A document whose check reports its condition absent is not owed,
    and a work order that demands it anyway contradicts the check table
    printed a page later. Which check governs which document is family
    policy (relations.yaml), not something this module decides.

    Args:
        outcomes: This run's check outcomes.

    Returns:
        Artifact name to its condition. Documents whose check reached a
        verdict are absent from the mapping and stay plainly owed.
    """
    governed = get_policy().conditional_documents
    verdicts: dict[str, DocumentCondition] = {}
    for outcome in outcomes:
        artifact = governed.get(outcome.check_id)
        if artifact is None or not outcome.is_skipped():
            continue
        verdicts[artifact] = (
            DocumentCondition.NOT_APPLICABLE
            if outcome.skip_reason is SkipReason.CONDITION_NOT_APPLICABLE
            else DocumentCondition.UNDETERMINED
        )
    return verdicts


def _elapsed_ms(started_ns: int) -> int:
    """Whole milliseconds since a `perf_counter_ns` reading.

    A monotonic clock, so a wall-clock change during the run cannot
    make it negative.

    Args:
        started_ns: The reading taken when the run began.

    Returns:
        The elapsed time, rounded down.
    """
    return (time.perf_counter_ns() - started_ns) // NANOSECONDS_PER_MILLISECOND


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
            exit_code=GateExit.USAGE,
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
    consent: ExecutionConsent | None = None,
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
        execute: Whether checks may run the wheel's code.
        consent: Whether the caller agreed to that; an execute run without
            it is refused before anything runs.
        progress: Where to report each phase.

    Returns:
        The run, with the report and what rendering it needs.

    Raises:
        ServiceError: INVALID_PACKAGE_PATH (exit 2) when the wheel or a
            previous release is not a file; EXECUTE_NOT_CONFIRMED (exit 2)
            when execute is asked for without consent.
    """
    require_wheels(wheel_path, previous_releases)
    if execute:
        (consent or ExecutionConsent()).require(wheel_path)
    # The clock starts after consent: time spent waiting on a person is
    # not time the judge spent judging.
    started_ns = time.perf_counter_ns()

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
    context = WheelContext(wheel_path)
    artifact = context.report_artifact()
    # The coverage lenses ride the report beside the score, so 99%
    # can never be read alone (report data, never a score input).
    substance = measure_substance(
        context,
        executed=execute,
        conditions=_document_conditions(outcomes),
    )
    sink.update(task, description=PROGRESS_REPORT, completed=2)
    earlier, prior_warning = _earlier_report(compare_to)
    report = build_lint_report(
        outcomes,
        registry,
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
    # Stopped once nothing else will change the report's content.
    report = report.timed(_elapsed_ms(started_ns))
    sink.update(task, description=PROGRESS_DONE, completed=SCORE_PHASES)

    return ScoreRun(
        report=report,
        outcomes=outcomes,
        registry=registry,
        artifact=artifact,
        prior_report_warning=prior_warning,
    )
