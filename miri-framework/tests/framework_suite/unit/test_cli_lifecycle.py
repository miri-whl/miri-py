"""The cli family's lifecycle rules, against subjects that answer as scripted.

The rules for lifecycle blocks, their two-phase fields, warnings on stderr
and replacements that resolve, plus the surface reader they share. Each
rule is looked up by the name the standard gives its check, so these
tests add no check-id literals.
"""

from __future__ import annotations

import json
import sys

import pytest

from miri_framework.cli_checks import (
    check_lifecycle_blocks,
    check_replacements_resolve,
    check_two_phase_fields,
    check_warnings_on_stderr,
)
from miri_framework.cli_checks.surfaces import resolve, resolve_anywhere
from miri_framework.engine.findings import CheckOutcome, OutcomeStatus, SkipReason
from miri_framework.operators.cli_declarations import Declarations
from miri_framework.operators.cli_subject import CliSubject
from miri_framework.operators.described import Described

from .test_cli_identity import named
from .test_cli_updates import SCRIPT

LIFECYCLE_BLOCKS = named("Lifecycle blocks")
TWO_PHASE = named("Two-phase fields")
ON_STDERR = named("Warnings on stderr")
RESOLVE = named("Replacements resolve")

SAFE = {
    "mutating": False,
    "destructive": False,
    "open_world": False,
    "uses_model": False,
}
DEPRECATED = {
    "status": "deprecated",
    "deprecated_since": "1.14.0",
    "removed_in": "1.18.0",
    "replacement": "--output archive",
}
OK = json.dumps({"schema_version": "1", "ok": True})
WARNING = "warning: --export is deprecated since 1.14.0; use --output archive\n"


def command(name: str, *flags: dict, **fields: object) -> dict:
    """A describe-v2 command entry.

    Args:
        name: The command.
        flags: Its flag entries.
        fields: Marks, a lifecycle or subcommands, over safe marks.

    Returns:
        The entry.
    """
    return {"name": name, **SAFE, "flags": list(flags), **fields}


def flag(name: str, **fields: object) -> dict:
    """A flag entry.

    Args:
        name: The flag.
        fields: Its marks or lifecycle.

    Returns:
        The entry.
    """
    return {"name": name, **fields}


#: `get` with a deprecated `--export` beside the `--output` that replaces it.
GET = command(
    "get",
    flag("--output"),
    flag("--export", lifecycle=DEPRECATED),
    flag("--dry-run"),
)


def subject(
    *commands: dict,
    answers: dict[str, tuple[str, str, int]] | None = None,
    changelog: list[dict] | None = None,
    removed: list[dict] | None = None,
) -> CliSubject:
    """A subject with these commands and scripted answers.

    Args:
        commands: The describe-v2 command entries.
        answers: Space-joined argv -> (stdout, stderr, exit status).
        changelog: Its releases, for `changelog --json`; none when None.
        removed: Its miri-cli.json removed surfaces.

    Returns:
        The subject.
    """
    scripted = {
        "--describe": (
            json.dumps({"schema_version": "2", "commands": list(commands)}),
            "",
            0,
        ),
        **(answers or {}),
    }
    if changelog is not None:
        scripted["changelog --json"] = (json.dumps({"releases": changelog}), "", 0)
    return CliSubject(
        (sys.executable, "-c", SCRIPT, json.dumps(scripted), "{}"),
        Declarations.model_validate({"removed_surfaces": removed or []}),
    )


def violations(outcome: CheckOutcome) -> list[str]:
    """The messages of an outcome's violations.

    Args:
        outcome: The outcome.

    Returns:
        The messages.
    """
    return [violation.message for violation in outcome.violations]


@pytest.mark.unit
class TestSurfaces:
    """How a surface written in words resolves against `--describe`."""

    COMMANDS = Described.model_validate(
        {
            "commands": [
                GET,
                command("remote", subcommands=[command("add", flag("--name"))]),
            ]
        }
    ).commands

    def said(self, words: str, within: tuple[str, ...] = ()) -> list[str] | None:
        """What words resolve to.

        Args:
            words: The surface.
            within: The command a leading flag belongs to.

        Returns:
            Each surface resolved, in words; None when they name none.
        """
        found = resolve(words.split(), self.COMMANDS, within)
        return None if found is None else [surface.said for surface in found]

    def test_a_command_and_a_subcommand(self) -> None:
        """Leading words descend through commands."""
        assert self.said("get") == ["get"]
        assert self.said("remote add --name") == ["remote add --name"]

    def test_values_and_operands_are_not_judged(self) -> None:
        """A flag's value and an operand are words nobody declares."""
        assert self.said("get --output archive") == ["get --output"]
        assert self.said("get --output=archive") == ["get --output"]
        assert self.said("remote add origin") == ["remote add"]

    def test_a_leading_flag_belongs_to_the_command_given(self) -> None:
        """`--output archive` beside `--export` names get's `--output`."""
        assert self.said("--output archive", within=("get",)) == ["get --output"]
        assert self.said("--output archive") is None

    def test_what_isnt_declared_resolves_to_nothing(self) -> None:
        """An unknown first word, or a flag the command lacks."""
        assert self.said("put") is None
        assert self.said("get --format") is None

    def test_a_bare_flag_anywhere(self) -> None:
        """A changelog's bare flag names it on every command declaring it."""
        found = resolve_anywhere(["--name"], self.COMMANDS)

        assert [surface.said for surface in found] == ["remote add --name"]


@pytest.mark.unit
class TestLifecycleBlocks:
    """MIRI-CLI-031: what the changelog deprecates carries a block in --describe."""

    def test_nothing_deprecated_is_excluded(self) -> None:
        """No block, and no changelog entry: the condition doesn't hold."""
        outcome = check_lifecycle_blocks(
            subject(command("get"), changelog=[{"version": "1.0.0"}]), LIFECYCLE_BLOCKS
        )

        assert outcome.skip_reason is SkipReason.CONDITION_NOT_APPLICABLE

    def test_a_changelog_deprecation_with_its_block_passes(self) -> None:
        """The two sources agree."""
        notes = [{"version": "1.14.0", "deprecated": [{"surface": "get --export"}]}]

        outcome = check_lifecycle_blocks(
            subject(GET, changelog=notes), LIFECYCLE_BLOCKS
        )

        assert outcome.status is OutcomeStatus.PASSED
        assert "documentation are not read" in outcome.evidence

    def test_a_changelog_deprecation_without_one_fails(self) -> None:
        """The standard's violation: the changelog says it, --describe doesn't."""
        plain = command("get", flag("--export"))
        notes = [{"version": "1.14.0", "deprecated": [{"surface": "--export"}]}]

        outcome = check_lifecycle_blocks(
            subject(plain, changelog=notes), LIFECYCLE_BLOCKS
        )

        assert violations(outcome) == [
            "get --export: changelog --json deprecates it in 1.14.0, but its "
            "--describe entry carries no lifecycle block"
        ]

    def test_a_block_that_says_active_fails(self) -> None:
        """A block is not enough; it must say deprecated."""
        active = command("get", flag("--export", lifecycle={"status": "active"}))
        notes = [{"version": "1.14.0", "deprecated": [{"surface": "get --export"}]}]

        outcome = check_lifecycle_blocks(
            subject(active, changelog=notes), LIFECYCLE_BLOCKS
        )

        assert "status is 'active'" in violations(outcome)[0]

    def test_a_surface_already_gone_is_passed_over(self) -> None:
        """A deprecation whose surface --describe no longer has was removed."""
        notes = [{"version": "0.2.0", "deprecated": [{"surface": "lint"}]}]

        outcome = check_lifecycle_blocks(
            subject(command("score"), changelog=notes), LIFECYCLE_BLOCKS
        )

        assert outcome.skip_reason is SkipReason.CONDITION_NOT_APPLICABLE

    def test_without_a_changelog_describe_alone_is_read(self) -> None:
        """A subject with no changelog command is judged on its blocks."""
        outcome = check_lifecycle_blocks(subject(GET), LIFECYCLE_BLOCKS)

        assert outcome.status is OutcomeStatus.PASSED
        assert "--describe alone" in outcome.evidence


@pytest.mark.unit
class TestTwoPhaseFields:
    """MIRI-CLI-032: when it began, and when it ends or what replaces it."""

    def judged(self, **block: object) -> CheckOutcome:
        """032 on `get --export` with this block.

        Args:
            block: The lifecycle block.

        Returns:
            The outcome.
        """
        entry = command("get", flag("--export", lifecycle=block))
        return check_two_phase_fields(subject(entry), TWO_PHASE)

    def test_nothing_deprecated_is_excluded(self) -> None:
        """An active block is not a deprecation."""
        outcome = self.judged(status="active")

        assert outcome.skip_reason is SkipReason.CONDITION_NOT_APPLICABLE

    def test_a_complete_block_passes(self) -> None:
        """The standard's compliant example."""
        assert self.judged(**DEPRECATED).status is OutcomeStatus.PASSED

    def test_a_replacement_alone_is_an_exit(self) -> None:
        """removed_in or replacement: either says where to go."""
        outcome = self.judged(
            status="deprecated", deprecated_since="1.14.0", replacement="get --output"
        )

        assert outcome.status is OutcomeStatus.PASSED

    def test_the_standards_violation(self) -> None:
        """Only deprecated_since: a caller knows to leave, not when or where."""
        outcome = self.judged(status="deprecated", deprecated_since="1.14.0")

        assert violations(outcome) == [
            "get --export: deprecated, with neither removed_in nor replacement, so "
            "a caller knows to leave but not when or where to"
        ]

    @pytest.mark.parametrize(
        ("block", "expected"),
        [
            ({"removed_in": "1.18.0"}, "with no deprecated_since"),
            (
                {"deprecated_since": "soon", "removed_in": "1.18.0"},
                "'soon' is not a version",
            ),
            (
                {"deprecated_since": "1.14.0", "removed_in": "later"},
                "'later' is not a version",
            ),
            ({"deprecated_since": "1.14.0", "replacement": " "}, "replacement is ' '"),
        ],
    )
    def test_each_gap_fails(self, block: dict, expected: str) -> None:
        """Absent, unusable or empty fields.

        Args:
            block: The fields beside status deprecated.
            expected: Part of the violation.
        """
        outcome = self.judged(status="deprecated", **block)

        assert any(expected in message for message in violations(outcome))


@pytest.mark.unit
class TestWarningsOnStderr:
    """MIRI-CLI-034: a deprecated surface warns, and only on stderr."""

    def test_nothing_deprecated_is_excluded(self) -> None:
        """No block says deprecated."""
        outcome = check_warnings_on_stderr(subject(command("get")), ON_STDERR)

        assert outcome.skip_reason is SkipReason.CONDITION_NOT_APPLICABLE

    def test_a_warning_on_stderr_and_one_document_passes(self) -> None:
        """The standard's compliant run, bare on a command declared safe."""
        answers = {"get --export --json": (OK, WARNING, 0)}

        outcome = check_warnings_on_stderr(subject(GET, answers=answers), ON_STDERR)

        assert outcome.status is OutcomeStatus.PASSED
        assert "ran get --export --json" in outcome.evidence

    def test_a_warning_on_stdout_fails(self) -> None:
        """The standard's violation: the warning ahead of the payload."""
        answers = {"get --export --json": (WARNING + OK, "", 0)}

        outcome = check_warnings_on_stderr(subject(GET, answers=answers), ON_STDERR)

        assert violations(outcome) == [
            "get --export --json: stdout is not one JSON document, so a caller's "
            "parse fails on the deprecated surface",
            f"get --export --json: the deprecation warning is on stdout: {WARNING.strip()!r}",
        ]

    def test_warning_nowhere_fails(self) -> None:
        """A tool that never warns satisfies no clause about the channel."""
        answers = {"get --export --json": (OK, "", 0)}

        outcome = check_warnings_on_stderr(subject(GET, answers=answers), ON_STDERR)

        assert "warned on neither stdout nor stderr" in violations(outcome)[0]

    def test_a_usage_error_without_a_warning_is_not_judged(self) -> None:
        """It may have stopped before the surface ran; nothing else ran."""
        answers = {"get --export --json": ("", "missing PATH", 2)}

        outcome = check_warnings_on_stderr(subject(GET, answers=answers), ON_STDERR)

        assert outcome.skip_reason is SkipReason.COMPARISON_NOT_POSSIBLE

    def test_an_unsafe_command_runs_with_its_dry_run(self) -> None:
        """A mutating command is run only with the --dry-run it declares."""
        mutating = {**GET, "mutating": True}
        answers = {"get --export --dry-run --json": (OK, WARNING, 0)}

        outcome = check_warnings_on_stderr(
            subject(mutating, answers=answers), ON_STDERR
        )

        assert "ran get --export --dry-run --json" in outcome.evidence

    def test_a_flag_that_changes_state_is_not_run_bare(self) -> None:
        """A safe command, but the deprecated flag writes, and no --dry-run."""
        entry = command(
            "validate",
            flag("--fix", mutating=True, lifecycle=DEPRECATED | {"replacement": "fix"}),
        )
        healthy = {"get --export --json": (OK, WARNING, 0)}

        outcome = check_warnings_on_stderr(
            subject(entry, GET, answers=healthy), ON_STDERR
        )

        assert outcome.status is OutcomeStatus.PASSED
        assert "not run" in outcome.evidence
        assert "validate --fix" in outcome.evidence


@pytest.mark.unit
class TestReplacementsResolve:
    """MIRI-CLI-038: a replacement, or a suggestion, names a live surface."""

    def test_nothing_to_resolve_is_excluded(self) -> None:
        """No replacement, and nothing removed."""
        outcome = check_replacements_resolve(subject(command("get")), RESOLVE)

        assert outcome.skip_reason is SkipReason.CONDITION_NOT_APPLICABLE

    def test_the_standards_compliant_example(self) -> None:
        """`--output archive` resolves against --output beside --export."""
        outcome = check_replacements_resolve(subject(GET), RESOLVE)

        assert outcome.status is OutcomeStatus.PASSED
        assert "resolved 1 replacements" in outcome.evidence

    def test_the_standards_violation(self) -> None:
        """--output was renamed --format before it shipped."""
        renamed = command(
            "get", flag("--format"), flag("--export", lifecycle=DEPRECATED)
        )

        outcome = check_replacements_resolve(subject(renamed), RESOLVE)

        assert violations(outcome) == [
            "get --export: replacement '--output archive' names no command or flag "
            "in --describe"
        ]

    def test_a_replacement_that_is_itself_deprecated_fails(self) -> None:
        """The pointer leads into another dead end."""
        chained = command(
            "get",
            flag("--output", lifecycle={"status": "deprecated", "replacement": "put"}),
            flag("--export", lifecycle=DEPRECATED),
        )

        outcome = check_replacements_resolve(subject(chained, command("put")), RESOLVE)

        assert violations(outcome) == [
            "get --export: replacement '--output archive' leads to get --output, "
            "which is deprecated itself"
        ]

    def test_a_suggestion_names_a_command_with_or_without_the_program(self) -> None:
        """`acme get` and `get` both resolve; plain text isn't judged."""
        removal = json.dumps(
            {
                "ok": False,
                "error": {
                    "code": "FLAG_REMOVED",
                    "suggestions": ["use `acme get` instead", "see the release notes"],
                },
            }
        )
        answers = {"--json lint": (removal, "", 2)}
        removed = [{"argv": ["lint"], "removed_in": "2.0.0"}]

        outcome = check_replacements_resolve(
            subject(command("get"), answers=answers, removed=removed), RESOLVE
        )

        assert outcome.status is OutcomeStatus.PASSED
        assert "1 commands suggested by 1 removal errors; 1 suggestions" in (
            outcome.evidence
        )

    def test_a_suggestion_naming_nothing_fails(self) -> None:
        """The teaching error and --describe disagree."""
        removal = json.dumps(
            {"ok": False, "error": {"suggestions": ["use `acme fetch` instead"]}}
        )
        answers = {"--json lint": (removal, "", 2)}
        removed = [{"argv": ["lint"], "removed_in": "2.0.0"}]

        outcome = check_replacements_resolve(
            subject(command("get"), answers=answers, removed=removed), RESOLVE
        )

        assert violations(outcome) == [
            "lint: the removal error suggests `acme fetch`, which names no command "
            "or flag in --describe"
        ]
