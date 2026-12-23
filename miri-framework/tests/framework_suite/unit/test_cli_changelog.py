"""The changelog --since rule, against scripted subjects.

Each subject's history is 1.0.0, 1.1.0 and 1.2.0, and it is at 1.2.0 unless a
test says otherwise.
"""

from __future__ import annotations

import dataclasses
import json

import pytest

from miri_framework.cli_checks import check_changelog_since
from miri_framework.engine.findings import OutcomeStatus
from miri_framework.operators.cli_subject import read_describe

from .test_cli_identity import named, statuses
from .test_cli_updates import scripted

HISTORY = ("1.0.0", "1.1.0", "1.2.0")


def releases(*versions: str) -> tuple[str, str, int]:
    """A changelog answer listing these releases.

    Args:
        versions: The versions, in order.

    Returns:
        The scripted output.
    """
    document = {
        "schema_version": "1",
        "releases": [{"version": version, "added": []} for version in versions],
    }
    return json.dumps(document), "", 0


def at(version: str) -> tuple[str, str, int]:
    """A describe answer for a tool at this version.

    Args:
        version: The version.

    Returns:
        The scripted output.
    """
    document = {"schema_version": "2", "identity": {"version": version}, "commands": []}
    return json.dumps(document), "", 0


@pytest.mark.unit
class TestChangelogSince:
    """--since lists each release after the bound, up to the current one."""

    DEFINITION = named("changelog --since")

    def judged(self, since_reply, current: str = "1.2.0", history=None, previous=None):
        """The outcome for a subject with these answers.

        Args:
            since_reply: What `changelog --since <v> --json` answers, keyed
                by the version asked for.
            current: The version `--describe` gives.
            history: What `changelog --json` answers; the full history
                when None.
            previous: The previous release's version, when given.

        Returns:
            The outcome.
        """
        answers = {
            "--describe": at(current),
            "changelog --json": history or releases(*HISTORY),
            **{f"changelog --since {v} --json": reply for v, reply in since_reply},
        }
        subject = scripted(answers)
        if previous is not None:
            reading = read_describe(at(previous)[0])
            subject = dataclasses.replace(subject, previous=reading)
        return check_changelog_since(subject, self.DEFINITION)

    def test_the_release_since_the_one_before_passes(self) -> None:
        """No --previous: the newest release before the current one."""
        outcome = self.judged([("1.1.0", releases("1.2.0"))])

        assert outcome.status is OutcomeStatus.PASSED
        assert outcome.evidence == (
            "asked --since 1.1.0, the newest release before the current one, "
            "and got 1.2.0"
        )

    def test_the_previous_release_sets_the_bound(self) -> None:
        """With --previous, its version is the one asked for."""
        outcome = self.judged([("1.0.0", releases("1.1.0", "1.2.0"))], previous="1.0.0")

        assert outcome.status is OutcomeStatus.PASSED

    def test_ignoring_the_bound_fails(self) -> None:
        """The whole history dumped back."""
        outcome = self.judged([("1.1.0", releases(*HISTORY))])

        assert statuses(outcome.violations) == [
            "lists 1.0.0, at or before --since 1.1.0: the bound is ignored",
            "lists 1.1.0, at or before --since 1.1.0: the bound is ignored",
        ]

    def test_a_release_past_the_current_one_fails(self) -> None:
        """The binary describes a release that isn't it."""
        outcome = self.judged(
            [("1.1.0", releases("1.2.0", "1.3.0"))],
            history=releases(*HISTORY, "1.3.0"),
        )

        assert statuses(outcome.violations) == [
            "lists 1.3.0, newer than the current version 1.2.0"
        ]

    def test_a_release_left_out_fails(self) -> None:
        """The full changelog has it between the bounds."""
        outcome = self.judged([("1.0.0", releases("1.2.0"))], previous="1.0.0")

        assert statuses(outcome.violations) == [
            "omits 1.1.0, which changelog --json lists between 1.0.0 and 1.2.0"
        ]

    def test_rejecting_a_published_version_fails(self) -> None:
        """A non-zero exit for a version the history holds."""
        outcome = self.judged([("1.1.0", ("", "bad version", 2))])

        assert statuses(outcome.violations) == [
            "changelog --since 1.1.0 --json exited 2 for the newest release "
            "before the current one"
        ]

    def test_an_answer_not_grouped_per_release_fails(self) -> None:
        """A flat list of changes has no releases to bound."""
        flat = (json.dumps({"changes": ["--output archive"]}), "", 0)

        outcome = self.judged([("1.1.0", flat)])

        assert statuses(outcome.violations) == [
            "changelog --since 1.1.0 --json printed no JSON document with a "
            "releases array of entries that each name a version"
        ]

    def test_a_first_release_asks_since_itself(self) -> None:
        """Nothing comes before it, so the answer is empty."""
        outcome = self.judged(
            [("1.0.0", releases())], current="1.0.0", history=releases("1.0.0")
        )

        assert outcome.status is OutcomeStatus.PASSED

    def test_no_history_and_no_previous_fails(self) -> None:
        """The violation example: there is no changelog to ask."""
        outcome = self.judged([], history=("", "unknown command", 1))

        assert statuses(outcome.violations) == [
            "changelog --json printed no release history, and no --previous "
            "release names a version to ask --since for"
        ]
