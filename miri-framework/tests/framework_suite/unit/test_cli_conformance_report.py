"""The conformance report's profile, levels and errors (shared-layout J3 and J4).

`--profile core` counts only the checks the standard names Miri Core. Each
outcome carries its check's level. A rule that could not run on the
subject reports `error`, apart from `failed` and `skipped`, and a MUST
that errored withholds the verdict as a forfeit does.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from miri_framework.cli.conformance import (
    CLI_CORE_CHECKS,
    GRADE_CORE_CONFORMING,
    ConformanceProfile,
    ConformanceStatus,
    build_report,
)
from miri_framework.cli_checks.blocks import unreadable
from miri_framework.engine.families import CheckFamily, CheckTarget, checks_for
from miri_framework.engine.findings import CheckOutcome, OutcomeStatus, Violation
from miri_framework.engine.models import Level
from miri_framework.operators.cli import invoke
from miri_framework.operators.cli_subject import (
    CliSubject,
    CommandSelector,
    read_describe,
)
from miri_framework.scoring import GradeBand

from .test_cli_updates import SCRIPT

FAMILY = "cli"
STOPPED = "the program would not start"
#: A describe-v1 document with one read-only command, `list`.
LISTING = json.dumps({"schema_version": "1", "commands": [{"name": "list"}]})


def family() -> CheckFamily:
    """The vendored cli family.

    Returns:
        Its definitions.
    """
    return checks_for(CheckTarget.CLI)


def all_passed(skip: str = "") -> list[CheckOutcome]:
    """A pass for every check in the family, but one.

    Args:
        skip: A check to leave out, so its MUST goes unjudged.

    Returns:
        The outcomes, in id order.
    """
    checks = family().checks
    return [
        CheckOutcome.passed(checks[check_id])
        for check_id in sorted(checks)
        if check_id != skip
    ]


def replaced(outcomes: list[CheckOutcome], outcome: CheckOutcome) -> list[CheckOutcome]:
    """The outcomes with one check's outcome swapped.

    Args:
        outcomes: The run.
        outcome: The new outcome for its check.

    Returns:
        The run with it in place.
    """
    return [outcome if o.check_id == outcome.check_id else o for o in outcomes]


def scripted(answers: dict[str, tuple[str, str, int]]) -> CliSubject:
    """A subject that answers each argument list as told.

    Args:
        answers: Space-joined argv -> (stdout, stderr, exit status).

    Returns:
        The subject.
    """
    return CliSubject((sys.executable, "-c", SCRIPT, json.dumps(answers), "{}"))


@pytest.mark.unit
class TestTheCoreProfile:
    """Core is 001 to 024 and 039 to 043, a subset of one corpus."""

    def test_core_is_the_checklist_ranges(self) -> None:
        """Twenty-nine checks, every one active in the vendored family."""
        assert len(CLI_CORE_CHECKS) == 29
        assert set(family().checks) >= CLI_CORE_CHECKS
        assert {"MIRI-CLI-001", "MIRI-CLI-024", "MIRI-CLI-039"} <= CLI_CORE_CHECKS
        assert not {"MIRI-CLI-025", "MIRI-CLI-038", "MIRI-CLIX-001"} & CLI_CORE_CHECKS

    def test_full_includes_every_check(self) -> None:
        """Full names no subset, so a runner filters nothing."""
        assert ConformanceProfile.FULL.checks() is None
        assert all(ConformanceProfile.FULL.includes(i) for i in family().checks)

    def test_a_core_report_counts_only_core(self) -> None:
        """Outcomes outside Core are left out, and the report names its profile."""
        report = build_report(FAMILY, all_passed(), profile=ConformanceProfile.CORE)

        assert report.profile is ConformanceProfile.CORE
        assert report.checks == len(CLI_CORE_CHECKS)
        assert {row.check_id for row in report.outcomes} == CLI_CORE_CHECKS

    def test_core_grades_without_a_band(self) -> None:
        """Every Core MUST passed is conforming, never gold."""
        core = build_report(FAMILY, all_passed(), profile=ConformanceProfile.CORE)
        full = build_report(FAMILY, all_passed())

        assert core.grade == GRADE_CORE_CONFORMING
        assert full.grade == GradeBand.GOLD.value

    def test_a_full_only_must_does_not_withhold_core(self) -> None:
        """025 unjudged leaves Full undetermined and Core conforming."""
        outcomes = all_passed(skip="MIRI-CLI-025")

        assert build_report(FAMILY, outcomes).grade == GradeBand.UNDETERMINED.value
        core = build_report(FAMILY, outcomes, profile=ConformanceProfile.CORE)
        assert core.grade == GRADE_CORE_CONFORMING
        assert core.must_forfeited == 0


@pytest.mark.unit
class TestLevelsAndErrors:
    """Each row says its level, and a rule that could not run says so."""

    def test_each_row_carries_its_level(self) -> None:
        """The level is the definition's, MUST or SHOULD."""
        report = build_report(FAMILY, all_passed())
        levels = {row.check_id: row.level for row in report.outcomes}

        assert levels["MIRI-CLI-001"] is Level.MUST
        assert levels["MIRI-CLI-004"] is Level.SHOULD
        assert report.model_dump(mode="json")["outcomes"][0]["level"] == "MUST"

    def test_an_error_is_neither_a_pass_nor_a_failure(self) -> None:
        """A MUST that could not run is unassessed: it withholds the verdict."""
        definition = family().get("MIRI-CLI-002")
        stopped = CheckOutcome.could_not_run(
            definition, [Violation.for_check(definition, STOPPED)]
        )

        report = build_report(FAMILY, replaced(all_passed(), stopped))

        row = next(r for r in report.outcomes if r.check_id == definition.id)
        assert row.status is ConformanceStatus.ERROR
        assert row.first_violation() == STOPPED
        assert report.failed == 0
        assert report.could_not_run() == 1
        assert report.must_forfeited == 1
        assert report.grade == GradeBand.UNDETERMINED.value

    def test_the_gate(self) -> None:
        """A failure always fails it; an undetermined grade only when asked."""
        definition = family().get("MIRI-CLI-002")
        failing = CheckOutcome.failed(definition, [])
        undetermined = build_report(FAMILY, all_passed(skip=definition.id))
        failed = build_report(FAMILY, replaced(all_passed(), failing))

        assert failed.gate_fails(fail_on_undetermined=False)
        assert not undetermined.gate_fails(fail_on_undetermined=False)
        assert undetermined.gate_fails(fail_on_undetermined=True)

    def test_not_run_belongs_on_a_failure(self) -> None:
        """A passed outcome cannot also say its rule never ran."""
        definition = family().get("MIRI-CLI-002")
        with pytest.raises(ValueError, match="not_run"):
            CheckOutcome(
                check_id=definition.id,
                status=OutcomeStatus.PASSED,
                not_run=STOPPED,
            )


@pytest.mark.unit
class TestWhatCouldNotRun:
    """cli.invoke and the native rules tell an unreached subject from a failing one."""

    DESCRIBE_ONLY = "MIRI-CLI-004"

    def test_a_program_that_will_not_start(self, tmp_path: Path) -> None:
        """No such file: the rule never reached the subject."""
        subject = CliSubject((str(tmp_path / "missing-cli"),))
        outcome = invoke(
            family().get("MIRI-CLI-002"),
            argv=["--help"],
            expect={"exit_code": {"eq": 0}},
            subject=subject,
        )

        assert not outcome.ran_on_subject()
        assert "could not be started" in outcome.not_run

    def test_a_usage_error_on_a_listed_command(self) -> None:
        """`list --help` refused with exit 2: the probe, not the help, failed."""
        subject = scripted({"--describe": (LISTING, "", 0)})
        outcome = invoke(
            family().get(self.DESCRIBE_ONLY),
            argv=["{command}", "--help"],
            expect={"exit_code": {"eq": 0}},
            subject=subject,
            command=CommandSelector(),
            each=True,
        )

        assert not outcome.ran_on_subject()
        assert "list" in outcome.not_run

    def test_a_usage_error_on_a_named_flag_is_a_failure(self) -> None:
        """`--version` refused with exit 2 fails the check about --version."""
        outcome = invoke(
            family().get("MIRI-CLI-003"),
            argv=["--version"],
            expect={"exit_code": {"eq": 0}},
            subject=scripted({}),
        )

        assert outcome.is_failed()
        assert outcome.ran_on_subject()

    def test_no_command_the_rule_can_use(self) -> None:
        """--describe lists no mutating command, so the rule has nothing to call."""
        subject = scripted({"--describe": (LISTING, "", 0)})
        outcome = invoke(
            family().get("MIRI-CLI-039"),
            argv=["{command}", "--help"],
            expect={"exit_code": {"eq": 0}},
            subject=subject,
            command=CommandSelector(mutating=True),
        )

        assert not outcome.ran_on_subject()

    def test_no_describe_document(self) -> None:
        """A native rule with no document to read could not run."""
        definition = family().get("MIRI-CLI-020")
        reading = read_describe("not json")

        outcome = unreadable(definition, reading, "--describe")

        assert not outcome.ran_on_subject()
        assert outcome.not_run == reading.problem

    def test_a_malformed_block_is_the_subjects_failure(self) -> None:
        """identity that isn't an object was read, and it is wrong."""
        definition = family().get("MIRI-CLI-020")
        reading = read_describe(
            json.dumps({"identity": "acme", "commands": [{"name": "list"}]})
        )

        outcome = unreadable(definition, reading, "--describe")

        assert outcome.is_failed()
        assert outcome.ran_on_subject()
