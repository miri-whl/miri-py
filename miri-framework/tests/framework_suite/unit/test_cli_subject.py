"""The cli family judges any CLI, from what the CLI says about itself.

The cli rules named miri's commands, so only miri could pass them (D3 of
the shared-layout plan). The rules now choose their commands from the
subject's `--describe` and read removed surfaces and extra error codes
from its `miri-cli.json`. These tests run the shipped rules against
fixcli, a small CLI that is not miri, then against fixcli broken one way
per rule, and check the pieces the rules are built from.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import jsonschema
import pytest

from miri_framework.cli.conformance import build_report
from miri_framework.engine.families import CheckTarget, checks_for
from miri_framework.engine.findings import OutcomeStatus, SkipReason
from miri_framework.engine.models import Requirement
from miri_framework.engine.rules import get_family_rules
from miri_framework.engine.runner import run_family_checks
from miri_framework.operators.cli import invoke
from miri_framework.operators.cli_declarations import (
    SCHEMA_PATH,
    Declarations,
    DeclarationsError,
    declarations_schema,
    load_declarations,
)
from miri_framework.operators.cli_subject import (
    CliSubject,
    CommandSelector,
    DescribedCommand,
    DescribeReading,
    read_describe,
)

FAMILY = "cli"
FIXTURE = Path(__file__).parent / "fixcli"
PROGRAM = (sys.executable, str(FIXTURE / "fixcli.py"))
BROKEN = (*PROGRAM, "--variant", "broken")
PREVIOUS = (*PROGRAM, "--variant", "previous")
DECLARATIONS = FIXTURE / "miri-cli.json"
#: The rules J3 and J4 rewrote: each must fail on the broken fixture.
REWRITTEN = frozenset(
    f"MIRI-CLI-{n}"
    for n in (
        "001 003 004 005 009 010 011 013 014 016 017 018 020 021 022 023 "
        "025 027 029 030 031 032 033 034 035 037 038 039 040 041"
    ).split()
)


def statuses(subject: CliSubject) -> dict[str, OutcomeStatus]:
    """Run the family against a subject.

    Args:
        subject: The subject.

    Returns:
        Each check's status, for the checks a rule judged. A skip is left
        out whatever its reason: no rule yet, a capability the run was not
        given, or a condition that does not apply (fixcli emits
        describe-v1, so MIRI-CLIX-001, which judges describe-v2 only, is
        excluded rather than judged).
    """
    get_family_rules.cache_clear()
    return {
        o.check_id: o.status
        for o in run_family_checks(FAMILY, subject)
        if o.status is not OutcomeStatus.SKIPPED
    }


def o_requirements(check_id: str) -> list[Requirement]:
    """What the standard says a cli check needs.

    Args:
        check_id: The check.

    Returns:
        Its requirements.
    """
    return checks_for(CheckTarget(FAMILY)).checks[check_id].requirements


def previous_release() -> DescribeReading:
    """fixcli's previous release, as `--previous FILE` would give it.

    Returns:
        The release before's `--describe`, which still lists the two
        commands the current release removed.
    """
    ran = subprocess.run(
        [*PREVIOUS, "--describe"], capture_output=True, text=True, check=True
    )
    return read_describe(ran.stdout)


@pytest.mark.unit
@pytest.mark.slow
class TestAnotherProduct:
    """The shipped rules judge fixcli as they judge miri."""

    def test_it_passes_every_rule(self) -> None:
        """A conforming CLI that is not miri passes the whole family."""
        found = statuses(
            CliSubject(
                PROGRAM, load_declarations(DECLARATIONS), previous=previous_release()
            )
        )

        assert found.keys() >= REWRITTEN
        failing = {i: s for i, s in found.items() if s is not OutcomeStatus.PASSED}
        assert not failing, failing

    def test_each_rewritten_rule_fails_when_broken(self) -> None:
        """Each rewritten rule fails the variant that breaks its check."""
        found = statuses(
            CliSubject(
                BROKEN, load_declarations(DECLARATIONS), previous=previous_release()
            )
        )

        passing = {i for i in REWRITTEN if found[i] is not OutcomeStatus.FAILED}
        assert not passing, f"rules that did not fail: {sorted(passing)}"

    def test_no_removed_surface_is_not_applicable(self) -> None:
        """MIRI-CLI-033 is conditional: no removals, nothing to call."""
        get_family_rules.cache_clear()
        unchanged = CliSubject(PROGRAM).describe()
        outcomes = run_family_checks(FAMILY, CliSubject(PROGRAM, previous=unchanged))

        removed = next(o for o in outcomes if o.check_id == "MIRI-CLI-033")
        assert removed.skip_reason is SkipReason.CONDITION_NOT_APPLICABLE
        excluded = sum(
            o.skip_reason is SkipReason.CONDITION_NOT_APPLICABLE for o in outcomes
        )
        report = build_report(FAMILY, outcomes, subject=list(PROGRAM))
        assert report.covered == report.passed + report.failed + excluded


@pytest.mark.unit
class TestThePreviousRelease:
    """The checks that compare releases need the release before."""

    def test_without_it_they_forfeit(self) -> None:
        """No --previous: the standard's reason, whatever the rule would say."""
        get_family_rules.cache_clear()
        outcomes = {
            o.check_id: o for o in run_family_checks(FAMILY, CliSubject(PROGRAM))
        }

        assert (
            outcomes["MIRI-CLI-033"].skip_reason
            is SkipReason.PREVIOUS_RELEASE_UNAVAILABLE
        )

    def test_a_check_that_needs_the_network_forfeits_without_it(self) -> None:
        """No --network: the judge's own fetches are a capability, like the release."""
        get_family_rules.cache_clear()
        outcomes = run_family_checks(FAMILY, CliSubject(PROGRAM))
        needs_network = [
            o for o in outcomes if Requirement.NETWORK in o_requirements(o.check_id)
        ]

        assert needs_network
        assert all(
            o.skip_reason is SkipReason.NETWORK_UNAVAILABLE for o in needs_network
        )

    def test_the_report_says_why_each_skip(self) -> None:
        """A row names its reason, so a reader knows which flag recovers it."""
        get_family_rules.cache_clear()
        outcomes = run_family_checks(FAMILY, CliSubject(PROGRAM))
        report = build_report(FAMILY, outcomes)

        rows = {row.check_id: row for row in report.outcomes}
        for outcome in outcomes:
            assert rows[outcome.check_id].skip_reason is outcome.skip_reason

    def test_the_diff_finds_what_a_release_removed(self) -> None:
        """Two commands the previous release had and this one does not."""
        subject = CliSubject(PROGRAM, previous=previous_release())

        assert subject.removed_surfaces() == [["export"], ["legacy"]]

    def test_a_declared_surface_comes_first_and_once(self) -> None:
        """miri-cli.json's argv leads, and the diff does not repeat it."""
        subject = CliSubject(
            PROGRAM, load_declarations(DECLARATIONS), previous=previous_release()
        )

        assert subject.removed_surfaces() == [["legacy"], ["export"]]

    def test_a_removed_flag_is_its_command_and_the_flag(self) -> None:
        """A flag the previous release had on a command that remains."""
        current = CliSubject(PROGRAM).describe()
        assert current.document is not None
        older = json.loads(json.dumps(current.document.as_written()))
        older["commands"][0]["flags"] = [{"name": "--all"}]
        subject = CliSubject(PROGRAM, previous=read_describe(json.dumps(older)))

        assert subject.removed_surfaces() == [["list", "--all"]]

    def test_no_previous_release_means_only_the_declared(self) -> None:
        """Without the release before, the file is all there is."""
        subject = CliSubject(PROGRAM, load_declarations(DECLARATIONS))

        assert subject.removed_surfaces() == [["legacy"], ["export"]]


@pytest.mark.unit
class TestDeclarations:
    """miri-cli.json says what --describe can't, and refuses a bad file."""

    def test_a_missing_file_declares_nothing(self, tmp_path: Path) -> None:
        """No file is a tool that removed nothing and adds no codes."""
        assert load_declarations(tmp_path / "miri-cli.json") == Declarations()

    def test_the_fixture_file_reads(self) -> None:
        """The fixture's declarations hold the format."""
        declared = load_declarations(DECLARATIONS)

        assert declared.codes() == ["SURFACE_GONE"]
        assert [s.argv for s in declared.removed_surfaces] == [["legacy"], ["export"]]

    @pytest.mark.parametrize(
        "document",
        [
            {"error_codes": [{"code": "VALIDATION"}]},
            {"error_codes": [{"code": "not-upper"}]},
            {"schema_version": "2"},
            {"removed_surfaces": [{"argv": []}]},
            {"unknown_key": True},
        ],
        ids=["standard-name", "not-upper-snake", "version", "empty-argv", "extra"],
    )
    def test_a_bad_file_is_refused(self, tmp_path: Path, document: dict) -> None:
        """A file that exists and breaks the format is an error, not empty."""
        path = tmp_path / "miri-cli.json"
        path.write_text(json.dumps(document))

        with pytest.raises(DeclarationsError, match="miri-cli.json"):
            load_declarations(path)
        assert not jsonschema.Draft202012Validator(declarations_schema()).is_valid(
            document
        ), "the schema accepts what the loader refuses"

    def test_the_schema_file_is_the_models(self) -> None:
        """miri-cli-v1.json is written from the model; regenerate on change.

        `SCHEMA_PATH.write_text(json.dumps(declarations_schema(), indent=2)
        + "\\n")` rewrites it.
        """
        assert json.loads(SCHEMA_PATH.read_text()) == declarations_schema()

    def test_the_schema_accepts_the_fixture(self) -> None:
        """A file the loader reads, the schema accepts."""
        document = json.loads(DECLARATIONS.read_text())

        jsonschema.Draft202012Validator(declarations_schema()).validate(document)


@pytest.mark.unit
class TestCommandSelector:
    """A rule names commands by what they are."""

    COMMANDS = (
        DescribedCommand(name="list"),
        DescribedCommand(name="sync", mutating=True),
        DescribedCommand(name="purge", mutating=True, destructive=True),
    )

    @pytest.mark.parametrize(
        ("selector", "admitted"),
        [
            (CommandSelector(), ["list", "sync", "purge"]),
            (CommandSelector(mutating=False, destructive=False), ["list"]),
            (CommandSelector(mutating=True), ["sync", "purge"]),
            (CommandSelector(destructive=True), ["purge"]),
        ],
    )
    def test_admits(self, selector: CommandSelector, admitted: list[str]) -> None:
        """Every set condition must hold; none set admits every command."""
        assert [c.name for c in self.COMMANDS if selector.admits(c)] == admitted

    def test_said(self) -> None:
        """A failure that found no command says what was asked for."""
        assert CommandSelector().said() == "any"
        assert CommandSelector(mutating=True).said() == "mutating: True"


@pytest.mark.unit
class TestPlaceholders:
    """What a rule's placeholders become, and what an unusable subject does."""

    DEFINITION = checks_for(CheckTarget.CLI).get("MIRI-CLI-017")

    def test_a_describe_value_goes_into_a_pattern_escaped(self) -> None:
        """2.3.1 in a regex matches the literal dots only."""
        outcome = invoke(
            self.DEFINITION,
            argv=["--version"],
            expect={"stdout_matches": ["^fixcli {describe:identity.version}$"]},
            subject=CliSubject(PROGRAM),
        )

        assert outcome.status is OutcomeStatus.PASSED

    def test_a_missing_describe_value_fails_the_rule(self) -> None:
        """A path --describe doesn't hold is a failure that names it."""
        outcome = invoke(
            self.DEFINITION,
            argv=["--version"],
            expect={"stdout_matches": ["{describe:identity.nowhere}"]},
            subject=CliSubject(PROGRAM),
        )

        assert outcome.status is OutcomeStatus.FAILED
        assert "identity.nowhere" in outcome.violations[0].message

    def test_declared_codes_join_the_list(self) -> None:
        """{declared_codes} admits the codes the tool adds, and no others."""
        subject = CliSubject(PROGRAM, load_declarations(DECLARATIONS))
        expect = {"stdout_json": {"error.code": {"in": ["{declared_codes}"]}}}

        outcome = invoke(
            self.DEFINITION,
            argv=["--json", "{removed_surface}"],
            expect=expect,
            subject=subject,
        )

        assert outcome.status is OutcomeStatus.FAILED
        assert len(outcome.violations) == 1
        assert "FLAG_REMOVED" in outcome.violations[0].message

    def test_an_unusable_describe_fails_a_rule_that_chooses(self) -> None:
        """A rule that picks its command can't run without --describe."""
        subject = CliSubject((sys.executable, "-c", "import sys; sys.exit(3)"))

        outcome = invoke(
            self.DEFINITION,
            argv=["{command}", "--help"],
            expect={"exit_code": {"eq": 0}},
            subject=subject,
            command=CommandSelector(),
        )

        assert outcome.status is OutcomeStatus.FAILED
        assert "--describe exited 3" in outcome.violations[0].message
