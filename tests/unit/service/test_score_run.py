"""The scoring run decides its own gates and warnings.

`miri score` used to read the report's fields and decide the exit code
itself, in a free function beside the command. The decision now lives on
`ScoreRun`, where the MCP tool can reach it too, so it is tested here
against real fixture wheels rather than through the CLI.
"""

from dataclasses import replace
from pathlib import Path

import pytest

from miri_framework.cli.output import ErrorCode
from miri_py.core.service import ServiceError
from miri_py.features.score.engine import OutcomeStatus
from miri_py.features.score.engine.constants import GateLevel
from miri_py.features.score.service.score import GateExit, ScoreRun, score_wheel
from tests.unit.cli.test_score import silver_wheel
from tests.unit.linter.checks.test_implementations import build_wheel

PRIOR_WARNING = "no report at old.json; scoring without a delta"
UNREACHABLE_FLOOR = 101.0
LOW_FLOOR = 1.0


@pytest.fixture
def undetermined_run(tmp_path: Path) -> ScoreRun:
    """A run with no failures whose verdict is UNDETERMINED offline.

    Args:
        tmp_path: Where to build the wheel.

    Returns:
        The run.
    """
    return score_wheel(silver_wheel(tmp_path))


@pytest.fixture
def failing_run(tmp_path: Path) -> ScoreRun:
    """A run on the bare fixture, which fails MUST checks.

    Args:
        tmp_path: Where to build the wheel.

    Returns:
        The run.
    """
    return score_wheel(build_wheel(tmp_path))


@pytest.mark.unit
class TestTheGate:
    """`ScoreRun.gate` reproduces the exit codes `miri score` has always had."""

    def test_a_run_with_no_failures_passes(self, undetermined_run: ScoreRun) -> None:
        """Undetermined is not non-conformance, so the default gate passes."""
        assert undetermined_run.report.scores.is_undetermined()
        assert undetermined_run.gate().exit_code is GateExit.PASSED

    def test_a_failed_must_fails_the_run(self, failing_run: ScoreRun) -> None:
        """Exit 1 is reserved for a check that actually failed."""
        result = failing_run.gate()
        assert result.exit_code is GateExit.FAILED
        assert result.message == ""

    def test_a_floor_on_an_undetermined_verdict_is_a_usage_error(
        self, undetermined_run: ScoreRun
    ) -> None:
        """A percentage of a shrunk denominator is refused as a floor."""
        with pytest.raises(ServiceError) as raised:
            undetermined_run.gate(fail_under=LOW_FLOOR)
        assert raised.value.code is ErrorCode.USAGE_ERROR
        assert raised.value.exit_code == GateExit.USAGE
        unassessed = undetermined_run.report.scores.unassessed_musts()
        assert f"{unassessed} check(s) went unassessed" in raised.value.message

    def test_allowing_undetermined_applies_the_floor(
        self, undetermined_run: ScoreRun
    ) -> None:
        """With consent the floor is compared, and a miss says why."""
        assert (
            undetermined_run.gate(
                fail_under=LOW_FLOOR, allow_undetermined=True
            ).exit_code
            is GateExit.PASSED
        )
        missed = undetermined_run.gate(
            fail_under=UNREACHABLE_FLOOR, allow_undetermined=True
        )
        assert missed.exit_code is GateExit.FAILED
        assert f"floor of {UNREACHABLE_FLOOR:g}" in missed.message


@pytest.mark.unit
class TestFailuresAtALevel:
    """MUST failures come from the report, SHOULD ones from the registry."""

    def test_the_must_gate_is_the_report_s_must_failures(
        self, failing_run: ScoreRun
    ) -> None:
        """The default level adds nothing the report did not publish."""
        failures = failing_run.failures_at(GateLevel.MUST)
        assert failures
        assert failures == failing_run.report.scores.must_failures()

    def test_the_should_gate_adds_failed_shoulds_after_the_musts(
        self, failing_run: ScoreRun
    ) -> None:
        """Each added id is a failed check the registry calls SHOULD."""
        musts = failing_run.failures_at(GateLevel.MUST)
        both = failing_run.failures_at(GateLevel.SHOULD)
        added = both[len(musts) :]
        assert both[: len(musts)] == musts
        assert added == sorted(added)
        failed = {
            outcome.check_id
            for outcome in failing_run.outcomes
            if outcome.status is OutcomeStatus.FAILED
        }
        assert set(added) <= failed


@pytest.mark.unit
class TestWarnings:
    """The prior-report warning rides beside the report's own."""

    def test_without_a_prior_warning_only_the_report_s_show(
        self, undetermined_run: ScoreRun
    ) -> None:
        """Nothing is invented when `--compare-to` was not asked for."""
        expected = tuple(undetermined_run.report.warnings or ())
        assert undetermined_run.warnings() == expected

    def test_the_prior_warning_comes_last(self, undetermined_run: ScoreRun) -> None:
        """Report warnings first, then the one about this machine's files."""
        run = replace(undetermined_run, prior_report_warning=PRIOR_WARNING)
        assert run.warnings()[-1] == PRIOR_WARNING
