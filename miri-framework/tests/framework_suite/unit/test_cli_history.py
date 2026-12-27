"""The cli family's history rules, against subjects that answer as scripted.

Changelog coverage (030), the grace period (035), changelog coherence (036)
and no silent removals (037) compare the current `--describe` with the
previous release's. Each test scripts both documents and the changelog
answers, so one clause fires at a time. fixcli runs all four through the
whole family in `test_cli_subject.py`.
"""

from __future__ import annotations

import json
import sys

import pytest

from miri_framework.cli_checks import (
    check_changelog_coherence,
    check_changelog_coverage,
    check_grace_period,
    check_no_silent_removals,
)
from miri_framework.cli_checks.history import minor_series, names
from miri_framework.engine.findings import CheckOutcome, OutcomeStatus, SkipReason
from miri_framework.json_types import JsonObject
from miri_framework.operators.cli_subject import CliSubject, read_describe

from .test_cli_identity import named
from .test_cli_updates import SCRIPT

COVERAGE = named("Changelog coverage")
GRACE = named("Grace period")
COHERENCE = named("Changelog coherence")
SILENT = named("No silent removals")

PREVIOUS_VERSION = "1.4.0"
CURRENT_VERSION = "1.5.0"
DEPRECATED_EXPORT = {
    "status": "deprecated",
    "deprecated_since": PREVIOUS_VERSION,
    "removed_in": CURRENT_VERSION,
    "replacement": "get --output",
}
#: Every release entry carries the standard's five categories.
EMPTY_ENTRY: JsonObject = {
    "added": [],
    "removed": [],
    "deprecated": [],
    "schema_version_change": None,
    "exit_code_changes": [],
}


def document(version: str, *commands: JsonObject, schema: str = "1") -> JsonObject:
    """A `--describe` document.

    Args:
        version: Its identity.version.
        commands: Its command entries.
        schema: Its schema_version.

    Returns:
        The document.
    """
    return {
        "schema_version": schema,
        "identity": {"version": version},
        "commands": list(commands),
    }


def command(name: str, *flags: JsonObject, **fields: object) -> JsonObject:
    """A command entry.

    Args:
        name: The command.
        flags: Its flag entries.
        fields: Its lifecycle, or anything else.

    Returns:
        The entry.
    """
    return {"name": name, "flags": list(flags), **fields}


def flag(name: str, **fields: object) -> JsonObject:
    """A flag entry.

    Args:
        name: The flag.
        fields: Its lifecycle.

    Returns:
        The entry.
    """
    return {"name": name, **fields}


def entry(version: str, **categories: object) -> JsonObject:
    """A changelog release entry with all five categories.

    Args:
        version: The release.
        categories: Categories to fill, over empty ones.

    Returns:
        The entry.
    """
    return {"version": version, **EMPTY_ENTRY, **categories}


def deprecation(surface: str, since: str = PREVIOUS_VERSION) -> JsonObject:
    """A changelog `deprecated` item.

    Args:
        surface: The surface, in words.
        since: The release that deprecated it.

    Returns:
        The item.
    """
    return {"surface": surface, "deprecated_since": since, "removed_in": "2.0.0"}


def subject(
    current: JsonObject,
    previous: JsonObject,
    changelog: dict[str, list[JsonObject]] | None = None,
) -> CliSubject:
    """A subject with two releases' `--describe` and scripted changelog answers.

    Args:
        current: This release's `--describe`.
        previous: The previous release's, as `--previous FILE` gives it.
        changelog: `--since` version ("" for the whole changelog) -> the
            releases that answer lists.

    Returns:
        The subject.
    """
    answers: dict[str, tuple[str, str, int]] = {
        "--describe": (json.dumps(current), "", 0)
    }
    for since, releases in (changelog or {}).items():
        key = f"changelog --since {since} --json" if since else "changelog --json"
        answers[key] = (json.dumps({"releases": releases}), "", 0)
    return CliSubject(
        (sys.executable, "-c", SCRIPT, json.dumps(answers), "{}"),
        previous=read_describe(json.dumps(previous)),
    )


def messages(outcome: CheckOutcome) -> list[str]:
    """What an outcome says fired.

    Args:
        outcome: The outcome.

    Returns:
        The violation messages.
    """
    return [violation.message for violation in outcome.violations]


GET = command("get", flag("--output"))
GET_EXPORTING = command("get", flag("--output"), flag("--export"))


@pytest.mark.unit
class TestNames:
    """A changelog entry names a surface in words or by its bare flag."""

    @pytest.mark.parametrize(
        ("text", "surface", "expected"),
        [
            ("get --export writes an archive", ("get", "--export"), True),
            ("`get --export` is new", ("get", "--export"), True),
            ("--export", ("get", "--export"), True),
            ("get takes --export", ("get", "--export"), False),
            ("getter --export", ("get", "--export"), False),
            ("serve (never implemented)", ("serve",), True),
        ],
    )
    def test_names(self, text: str, surface: tuple[str, ...], expected: bool) -> None:
        """Words in order, quoting aside, or an entry that is the flag."""
        assert names(text, surface) is expected

    def test_minor_series(self) -> None:
        """A version's major and minor; a short one reads as .0."""
        assert minor_series("1.4.7") == (1, 4)
        assert minor_series("2") == (2, 0)
        assert minor_series("not a version") is None


@pytest.mark.unit
class TestChangelogCoverage:
    """030: changelog --since the previous release names what moved."""

    def test_each_change_named_passes(self) -> None:
        """An added flag and a removed command, each in its category."""
        outcome = check_changelog_coverage(
            subject(
                document(CURRENT_VERSION, GET_EXPORTING),
                document(PREVIOUS_VERSION, GET, command("old")),
                {
                    PREVIOUS_VERSION: [
                        entry(
                            CURRENT_VERSION,
                            added=["get --export writes an archive"],
                            removed=["old"],
                        )
                    ]
                },
            ),
            COVERAGE,
        )
        assert outcome.status is OutcomeStatus.PASSED, messages(outcome)

    def test_an_unnamed_surface_fires(self) -> None:
        """The added flag is nowhere in the answer."""
        outcome = check_changelog_coverage(
            subject(
                document(CURRENT_VERSION, GET_EXPORTING),
                document(PREVIOUS_VERSION, GET),
                {PREVIOUS_VERSION: [entry(CURRENT_VERSION)]},
            ),
            COVERAGE,
        )
        assert outcome.is_failed()
        assert messages(outcome) == [
            "get --export: added since 1.4.0, and no entry of changelog --since "
            "1.4.0 --json names it under added"
        ]

    def test_a_new_deprecation_must_be_listed(self) -> None:
        """A flag deprecated since the previous release is a change too."""
        marked = command(
            "get", flag("--output"), flag("--export", lifecycle=DEPRECATED_EXPORT)
        )
        outcome = check_changelog_coverage(
            subject(
                document(CURRENT_VERSION, marked),
                document(PREVIOUS_VERSION, GET_EXPORTING),
                {PREVIOUS_VERSION: [entry(CURRENT_VERSION)]},
            ),
            COVERAGE,
        )
        assert "under deprecated" in messages(outcome)[0]

    def test_missing_categories_fire(self) -> None:
        """A release shape without the schema and exit-code categories."""
        outcome = check_changelog_coverage(
            subject(
                document(CURRENT_VERSION, GET),
                document(PREVIOUS_VERSION, GET),
                {PREVIOUS_VERSION: [{"version": CURRENT_VERSION, "added": []}]},
            ),
            COVERAGE,
        )
        found = messages(outcome)
        assert len(found) == 4
        assert all("one of the five categories" in message for message in found)

    def test_an_unstated_schema_bump_fires(self) -> None:
        """--describe moved from 1 to 2 and no release says so."""
        outcome = check_changelog_coverage(
            subject(
                document(CURRENT_VERSION, GET, schema="2"),
                document(PREVIOUS_VERSION, GET),
                {PREVIOUS_VERSION: [entry(CURRENT_VERSION)]},
            ),
            COVERAGE,
        )
        assert "schema_version moved from 1 to 2" in messages(outcome)[0]

    def test_a_stated_schema_bump_passes(self) -> None:
        """The release says from and to."""
        bump = {"from": "1", "to": "2"}
        outcome = check_changelog_coverage(
            subject(
                document(CURRENT_VERSION, GET, schema="2"),
                document(PREVIOUS_VERSION, GET),
                {
                    PREVIOUS_VERSION: [
                        entry(CURRENT_VERSION, schema_version_change=bump)
                    ]
                },
            ),
            COVERAGE,
        )
        assert outcome.status is OutcomeStatus.PASSED, messages(outcome)

    def test_no_answer_fires(self) -> None:
        """changelog --since that prints nothing usable fails the check."""
        outcome = check_changelog_coverage(
            subject(document(CURRENT_VERSION, GET), document(PREVIOUS_VERSION, GET)),
            COVERAGE,
        )
        assert "printed no JSON document" in messages(outcome)[0]


#: The previous release, with `old` deprecated and still working.
PREVIOUS_WITH_OLD = document(
    PREVIOUS_VERSION, GET, command("old", lifecycle=DEPRECATED_EXPORT)
)


@pytest.mark.unit
class TestGracePeriod:
    """035: a removed surface worked, deprecated, for a minor release first."""

    def test_a_deprecated_then_removed_command_passes(self) -> None:
        """Deprecated in 1.4.0, removed in 1.5.0."""
        outcome = check_grace_period(
            subject(
                document(CURRENT_VERSION, GET),
                PREVIOUS_WITH_OLD,
                {PREVIOUS_VERSION: [entry(CURRENT_VERSION, removed=["old"])]},
            ),
            GRACE,
        )
        assert outcome.status is OutcomeStatus.PASSED, messages(outcome)

    def test_nothing_removed_is_excluded(self) -> None:
        """The condition does not apply."""
        outcome = check_grace_period(
            subject(document(CURRENT_VERSION, GET), document(PREVIOUS_VERSION, GET)),
            GRACE,
        )
        assert outcome.skip_reason is SkipReason.CONDITION_NOT_APPLICABLE

    def test_a_removal_never_deprecated_fires(self) -> None:
        """The previous release declared `old` with no lifecycle block."""
        outcome = check_grace_period(
            subject(
                document(CURRENT_VERSION, GET),
                document(PREVIOUS_VERSION, GET, command("old")),
            ),
            GRACE,
        )
        assert messages(outcome) == [
            "old: removed since 1.4.0, whose --describe didn't mark it deprecated, "
            "so no release warned while it still worked"
        ]

    def test_a_removal_inside_one_minor_series_fires(self) -> None:
        """Deprecated in 1.4.0 and gone by 1.4.3, with removed_in in 1.4 too."""
        block = {**DEPRECATED_EXPORT, "removed_in": "1.4.3"}
        outcome = check_grace_period(
            subject(
                document("1.4.3", GET),
                document(PREVIOUS_VERSION, GET, command("old", lifecycle=block)),
            ),
            GRACE,
        )
        found = messages(outcome)
        assert len(found) == 2
        assert "inside one minor series" in found[0]
        assert "same minor series" in found[1]

    def test_deprecated_and_removed_in_one_entry_fires(self) -> None:
        """The changelog announces and removes `old` in the same release."""
        outcome = check_grace_period(
            subject(
                document(CURRENT_VERSION, GET),
                PREVIOUS_WITH_OLD,
                {
                    PREVIOUS_VERSION: [
                        entry(
                            CURRENT_VERSION,
                            removed=["old"],
                            deprecated=[deprecation("old", CURRENT_VERSION)],
                        )
                    ]
                },
            ),
            GRACE,
        )
        assert "as deprecated and removed in the same release" in messages(outcome)[0]


@pytest.mark.unit
class TestNoSilentRemovals:
    """037: nothing goes without a deprecation first."""

    def test_deprecated_in_the_previous_release_passes(self) -> None:
        """The previous release's --describe marks `old` deprecated."""
        outcome = check_no_silent_removals(
            subject(
                document(CURRENT_VERSION, GET),
                PREVIOUS_WITH_OLD,
                {
                    "": [entry("1.3.0", deprecated=[deprecation("old", "1.3.0")])],
                    PREVIOUS_VERSION: [entry(CURRENT_VERSION, removed=["old"])],
                },
            ),
            SILENT,
        )
        assert outcome.status is OutcomeStatus.PASSED, messages(outcome)

    def test_an_earlier_changelog_entry_is_enough(self) -> None:
        """Without a block, an older release's deprecated entry announced it."""
        outcome = check_no_silent_removals(
            subject(
                document(CURRENT_VERSION, GET),
                document(PREVIOUS_VERSION, GET, command("old")),
                {"": [entry("1.3.0", deprecated=[deprecation("old", "1.3.0")])]},
            ),
            SILENT,
        )
        assert outcome.status is OutcomeStatus.PASSED, messages(outcome)

    def test_a_silent_removal_fires(self) -> None:
        """No block, no changelog entry."""
        outcome = check_no_silent_removals(
            subject(
                document(CURRENT_VERSION, GET),
                document(PREVIOUS_VERSION, GET, command("old")),
            ),
            SILENT,
        )
        assert messages(outcome) == [
            "old: removed since 1.4.0, and neither that release's --describe nor "
            "an earlier changelog entry marks it deprecated"
        ]

    def test_a_removal_entry_with_no_earlier_deprecation_fires(self) -> None:
        """The changelog deprecates `old` only in the release that removes it."""
        same_release = entry(
            CURRENT_VERSION,
            removed=["old"],
            deprecated=[deprecation("old", CURRENT_VERSION)],
        )
        outcome = check_no_silent_removals(
            subject(
                document(CURRENT_VERSION, GET),
                PREVIOUS_WITH_OLD,
                {"": [same_release], PREVIOUS_VERSION: [same_release]},
            ),
            SILENT,
        )
        assert messages(outcome) == [
            "1.5.0: changelog --since 1.4.0 lists 'old' as removed, and no earlier "
            "release lists it as deprecated"
        ]

    def test_nothing_removed_is_excluded(self) -> None:
        """The condition does not apply."""
        outcome = check_no_silent_removals(
            subject(document(CURRENT_VERSION, GET), document(PREVIOUS_VERSION, GET)),
            SILENT,
        )
        assert outcome.skip_reason is SkipReason.CONDITION_NOT_APPLICABLE


#: This release, with `get --export` deprecated since 1.4.0.
EXPORT_DEPRECATED = document(
    CURRENT_VERSION,
    command("get", flag("--output"), flag("--export", lifecycle=DEPRECATED_EXPORT)),
)
HISTORY = [entry("1.3.0"), entry(PREVIOUS_VERSION), entry(CURRENT_VERSION)]


@pytest.mark.unit
class TestChangelogCoherence:
    """036: each deprecation is in its own release's changelog entry."""

    def test_the_deprecating_release_lists_it(self) -> None:
        """--since 1.3.0, the release before 1.4.0, lists it under 1.4.0."""
        listed = entry(PREVIOUS_VERSION, deprecated=[deprecation("get --export")])
        outcome = check_changelog_coherence(
            subject(
                EXPORT_DEPRECATED,
                document(PREVIOUS_VERSION, GET),
                {"": HISTORY, "1.3.0": [listed, entry(CURRENT_VERSION)]},
            ),
            COHERENCE,
        )
        assert outcome.status is OutcomeStatus.PASSED, messages(outcome)

    def test_a_deprecation_missing_from_its_entry_fires(self) -> None:
        """The 1.4.0 entry is there and doesn't list it."""
        outcome = check_changelog_coherence(
            subject(
                EXPORT_DEPRECATED,
                document(PREVIOUS_VERSION, GET),
                {"": HISTORY, "1.3.0": [entry(PREVIOUS_VERSION)]},
            ),
            COHERENCE,
        )
        assert messages(outcome) == [
            "get --export: deprecated since 1.4.0, and the 1.4.0 entry of changelog "
            "--since 1.3.0 --json doesn't list it as deprecated"
        ]

    def test_no_entry_for_the_release_fires(self) -> None:
        """--since 1.3.0 answers without a 1.4.0 entry."""
        outcome = check_changelog_coherence(
            subject(
                EXPORT_DEPRECATED,
                document(PREVIOUS_VERSION, GET),
                {"": HISTORY, "1.3.0": [entry(CURRENT_VERSION)]},
            ),
            COHERENCE,
        )
        assert "has no entry for 1.4.0" in messages(outcome)[0]

    def test_nothing_dated_is_excluded(self) -> None:
        """No lifecycle block names deprecated_since."""
        outcome = check_changelog_coherence(
            subject(document(CURRENT_VERSION, GET), document(PREVIOUS_VERSION, GET)),
            COHERENCE,
        )
        assert outcome.skip_reason is SkipReason.CONDITION_NOT_APPLICABLE
