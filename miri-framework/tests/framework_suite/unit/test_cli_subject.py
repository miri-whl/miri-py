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
import sys
from pathlib import Path

import jsonschema
import pytest

from miri_framework.cli.conformance import build_report
from miri_framework.engine.families import CheckTarget, checks_for
from miri_framework.engine.findings import OutcomeStatus, SkipReason
from miri_framework.engine.rules import get_family_rules
from miri_framework.engine.runner import run_family_checks
from miri_framework.operators.cli import invoke
from miri_framework.operators.cli_subject import (
    SCHEMA_PATH,
    CliSubject,
    CommandSelector,
    Declarations,
    DeclarationsError,
    DescribedCommand,
    declarations_schema,
    load_declarations,
)

FAMILY = "cli"
FIXTURE = Path(__file__).parent / "fixcli"
PROGRAM = (sys.executable, str(FIXTURE / "fixcli.py"))
BROKEN = (*PROGRAM, "--variant", "broken")
DECLARATIONS = FIXTURE / "miri-cli.json"
#: The rules J3 rewrote: each must fail on the broken fixture.
REWRITTEN = frozenset(
    f"MIRI-CLI-{n}"
    for n in "001 003 004 005 009 010 011 013 014 016 017 018 033 039 040 041".split()
)


def statuses(subject: CliSubject) -> dict[str, OutcomeStatus]:
    """Run the family against a subject.

    Args:
        subject: The subject.

    Returns:
        Each check's status, for the checks a rule covers and the subject
        is in scope for. fixcli emits describe-v1, so MIRI-CLIX-001, which
        judges describe-v2 only, is excluded rather than judged.
    """
    get_family_rules.cache_clear()
    return {
        o.check_id: o.status
        for o in run_family_checks(FAMILY, subject)
        if o.skip_reason
        not in (SkipReason.EXECUTION_DISABLED, SkipReason.CONDITION_NOT_APPLICABLE)
    }


@pytest.mark.unit
@pytest.mark.slow
class TestAnotherProduct:
    """The shipped rules judge fixcli as they judge miri."""

    def test_it_passes_every_rule(self) -> None:
        """A conforming CLI that is not miri passes the whole family."""
        found = statuses(CliSubject(PROGRAM, load_declarations(DECLARATIONS)))

        assert found.keys() >= REWRITTEN
        failing = {i: s for i, s in found.items() if s is not OutcomeStatus.PASSED}
        assert not failing, failing

    def test_each_rewritten_rule_fails_when_broken(self) -> None:
        """Each rewritten rule fails the variant that breaks its check."""
        found = statuses(CliSubject(BROKEN, load_declarations(DECLARATIONS)))

        passing = {i for i in REWRITTEN if found[i] is not OutcomeStatus.FAILED}
        assert not passing, f"rules that did not fail: {sorted(passing)}"

    def test_no_removed_surface_is_not_applicable(self) -> None:
        """MIRI-CLI-033 is conditional: no removals, nothing to call."""
        get_family_rules.cache_clear()
        outcomes = run_family_checks(FAMILY, CliSubject(PROGRAM))

        removed = next(o for o in outcomes if o.check_id == "MIRI-CLI-033")
        assert removed.skip_reason is SkipReason.CONDITION_NOT_APPLICABLE
        excluded = sum(
            o.skip_reason is SkipReason.CONDITION_NOT_APPLICABLE for o in outcomes
        )
        report = build_report(FAMILY, outcomes, subject=list(PROGRAM))
        assert report.covered == report.passed + report.failed + excluded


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
