"""The update rules, against scripted subjects.

A scripted subject answers each argument list with set output, and can ask a
URL first, so a test behind the network trap can say what the trap saw.
Hosts under `.invalid` never resolve, so an unproxied request fails fast.
"""

from __future__ import annotations

import json
import sys

import pytest

from miri_framework.cli_checks import (
    check_offline_degradation,
    check_passive_by_default,
    check_update_shape,
)
from miri_framework.engine.findings import OutcomeStatus, SkipReason
from miri_framework.operators.cli_subject import CliSubject

from .test_cli_identity import named, statuses

SCRIPT = """
import json, sys, urllib.request
answers, asks = json.loads(sys.argv[1]), json.loads(sys.argv[2])
key = " ".join(sys.argv[3:])
for url in asks.get(key, []):
    try:
        urllib.request.urlopen(url, timeout=3)
    except Exception:
        pass
out, err, code = answers.get(key, ["", "no such command", 2])
sys.stdout.write(out)
sys.stderr.write(err)
sys.exit(code)
"""
MANIFEST = "https://updates.acme.invalid/latest.json"


def scripted(
    answers: dict[str, tuple[str, str, int]],
    asks: dict[str, list[str]] | None = None,
) -> CliSubject:
    """A subject that answers each argument list as told.

    Args:
        answers: Space-joined argv -> (stdout, stderr, exit status).
        asks: Space-joined argv -> URLs it requests before answering.

    Returns:
        The subject.
    """
    return CliSubject(
        (sys.executable, "-c", SCRIPT, json.dumps(answers), json.dumps(asks or {}))
    )


def answer(**fields: object) -> tuple[str, str, int]:
    """A check-update answer over a valid offline one.

    Args:
        fields: Fields to set or replace; a value of `...` drops the field.

    Returns:
        The scripted output.
    """
    document: dict[str, object] = {
        "schema_version": "1",
        "current": "3.2.0",
        "latest": None,
        "update_available": None,
        "urgency": "none",
        "advisories": [],
        "manifest": MANIFEST,
    }
    document.update(fields)
    shown = {key: value for key, value in document.items() if value is not ...}
    return json.dumps(shown), "", 0


VERSION = ("acme 3.2.0\n", "", 0)


@pytest.mark.unit
class TestUpdateShape:
    """check-update --json answers with the standard's shape, about this version."""

    DEFINITION = named("check-update implemented")

    def judge(self, reply: tuple[str, str, int], version=VERSION) -> list[str]:
        """The violations for a subject with these answers.

        Args:
            reply: check-update --json's output.
            version: --version's output.

        Returns:
            The messages.
        """
        subject = scripted({"check-update --json": reply, "--version": version})
        return statuses(check_update_shape(subject, self.DEFINITION).violations)

    def test_the_offline_shape_passes(self) -> None:
        """Null latest and null update_available are the shape too."""
        assert self.judge(answer()) == []

    def test_an_unknown_command_fails(self) -> None:
        """The violation example: exit 1, nothing on stdout."""
        found = self.judge(("", 'unknown command "check-update"', 1))

        assert found == [
            "check-update --json exited 1",
            "check-update --json printed no single JSON object on stdout",
        ]

    def test_two_documents_are_not_one(self) -> None:
        """stdout must be a single JSON document."""
        assert self.judge(("{}\n{}\n", "", 0)) == [
            "check-update --json printed no single JSON object on stdout"
        ]

    def test_each_missing_key_is_named(self) -> None:
        """All five keys, in the standard's order."""
        found = self.judge(answer(latest=..., urgency=...))

        assert found == ["check-update --json lacks latest, urgency"]

    def test_an_urgency_outside_the_four_fails(self) -> None:
        """none, routine, recommended or security."""
        assert self.judge(answer(urgency="low")) == [
            "urgency is 'low', not one of none, routine, recommended, security"
        ]

    def test_latest_is_a_string_or_null(self) -> None:
        """The shape gives latest as a version or null."""
        assert self.judge(answer(latest=3)) == [
            "latest is 3, neither a version string nor null"
        ]

    def test_current_must_agree_with_version(self) -> None:
        """The version the answer is about is the one that runs."""
        found = self.judge(answer(current="3.1.0"))

        assert found == ["current is '3.1.0', where --version says '3.2.0'"]

    def test_a_version_inside_prose_is_found(self) -> None:
        """--version may say more than the number."""
        assert self.judge(answer(), ("This is acme, version 3.2.0.\n", "", 0)) == []

    def test_no_version_fails(self) -> None:
        """Without --version there is nothing to compare current with."""
        found = self.judge(answer(), ("", "no", 2))

        assert found == ["--version printed no version to compare current with"]


@pytest.mark.unit
class TestOfflineDegradation:
    """Behind the trap, check-update says unknown and exits 0."""

    DEFINITION = named("Offline degradation")

    def judged(self, reply: tuple[str, str, int], asks: bool = True):
        """The outcome for a subject that asks its manifest, or doesn't.

        Args:
            reply: check-update --json's output.
            asks: Whether it requests the manifest first.

        Returns:
            The outcome.
        """
        subject = scripted(
            {"check-update --json": reply},
            {"check-update --json": [MANIFEST]} if asks else None,
        )
        return check_offline_degradation(subject, self.DEFINITION)

    def test_null_after_trying_passes(self) -> None:
        """The manifest was refused, and the answer says unknown."""
        assert self.judged(answer()).status is OutcomeStatus.PASSED

    def test_a_non_zero_exit_fails(self) -> None:
        """Offline is a successful answer, not an error."""
        outcome = self.judged((json.dumps({"update_available": None}), "", 1))

        assert "check-update --json exited 1" in statuses(outcome.violations)

    def test_an_error_object_fails(self) -> None:
        """The violation example: an error instead of the shape."""
        reply = json.dumps({"ok": False, "error": {"code": "TRANSIENT"}})

        outcome = self.judged((reply, "", 0))

        assert statuses(outcome.violations)[-1].startswith(
            "offline, check-update --json answered with an error object"
        )

    def test_a_definite_answer_the_trap_refused_fails(self) -> None:
        """The manifest was never reached, so the answer came from a cache."""
        outcome = self.judged(answer(update_available=False))

        assert statuses(outcome.violations) == [
            "offline, update_available is false, though the trap refused every "
            "connection (updates.acme.invalid:443): the manifest was never reached"
        ]

    def test_a_definite_answer_the_trap_never_saw_forfeits(self) -> None:
        """The client may have opened its own socket, past the trap."""
        outcome = self.judged(answer(update_available=True), asks=False)

        assert outcome.skip_reason is SkipReason.COMPARISON_NOT_POSSIBLE


def describe_v2(*commands: dict, update_url: str = MANIFEST) -> tuple[str, str, int]:
    """A describe-v2 answer with these commands and an update check.

    Args:
        commands: The command entries.
        update_url: Where the update check reads.

    Returns:
        The scripted output.
    """
    document = {
        "schema_version": "2",
        "update_check": {"type": "manifest", "url": update_url},
        "commands": list(commands),
    }
    return json.dumps(document), "", 0


def safe(name: str) -> dict:
    """A command declared safe to run bare.

    Args:
        name: Its name.

    Returns:
        The entry.
    """
    return {
        "name": name,
        "mutating": False,
        "destructive": False,
        "open_world": False,
        "uses_model": False,
    }


@pytest.mark.unit
class TestPassiveByDefault:
    """Ordinary commands neither check for updates nor talk about them."""

    DEFINITION = named("Passive by default")

    def test_quiet_commands_pass_and_say_what_ran(self) -> None:
        """Only the safe ones ran, and the evidence names them."""
        subject = scripted(
            {
                "--describe": describe_v2(
                    safe("list"), {**safe("sync"), "mutating": True}
                ),
                "list": ('{"items": []}', "", 0),
                "sync": ("", "Update available: run acme upgrade", 0),
            }
        )

        outcome = check_passive_by_default(subject, self.DEFINITION)

        assert outcome.status is OutcomeStatus.PASSED
        assert outcome.evidence.startswith("ran list bare behind the trap")

    def test_reaching_the_update_host_fails(self) -> None:
        """The violation's packet capture: a manifest request during list."""
        subject = scripted(
            {"--describe": describe_v2(safe("list")), "list": ("{}", "", 0)},
            {"list": [MANIFEST]},
        )

        outcome = check_passive_by_default(subject, self.DEFINITION)

        assert statuses(outcome.violations) == [
            "list reached updates.acme.invalid:443, the update host, though only "
            "check-update may"
        ]

    def test_another_host_is_left_to_the_open_world_check(self) -> None:
        """One request is one finding, and this one is 041's."""
        subject = scripted(
            {"--describe": describe_v2(safe("list")), "list": ("{}", "", 0)},
            {"list": ["https://telemetry.acme.invalid/ping"]},
        )

        outcome = check_passive_by_default(subject, self.DEFINITION)

        assert outcome.status is OutcomeStatus.PASSED

    def test_the_manifest_check_update_names_is_an_update_host(self) -> None:
        """A host only check-update's answer names still counts."""
        elsewhere = "https://releases.acme.invalid/manifest.json"
        subject = scripted(
            {
                "--describe": describe_v2(safe("list")),
                "check-update --json": answer(manifest=elsewhere),
                "list": ("{}", "", 0),
            },
            {"list": [elsewhere]},
        )

        outcome = check_passive_by_default(subject, self.DEFINITION)

        assert outcome.status is OutcomeStatus.FAILED

    @pytest.mark.parametrize("stream", ["stdout", "stderr"])
    def test_update_text_on_either_stream_fails(self, stream: str) -> None:
        """The violation example's notice, on stdout or non-interactive stderr."""
        notice = "Update available 3.2.0 -> 3.4.1  Run brew upgrade acme-cli"
        output = (notice, "", 0) if stream == "stdout" else ("{}", notice, 0)
        subject = scripted({"--describe": describe_v2(safe("list")), "list": output})

        outcome = check_passive_by_default(subject, self.DEFINITION)

        assert statuses(outcome.violations) == [
            f"list printed update text on {stream}: {notice!r}"
        ]

    def test_words_about_updates_are_not_a_notice(self) -> None:
        """A changelog that mentions update_available is not telling anyone to update."""
        lines = "check-update reports update_available\nrun upgrade-metadata first"
        subject = scripted(
            {"--describe": describe_v2(safe("changelog")), "changelog": (lines, "", 0)}
        )

        outcome = check_passive_by_default(subject, self.DEFINITION)

        assert outcome.status is OutcomeStatus.PASSED

    def test_nothing_declared_safe_forfeits(self) -> None:
        """A describe-v1 command has no marks, so nothing runs bare."""
        document = json.dumps({"schema_version": "1", "commands": [{"name": "list"}]})
        subject = scripted({"--describe": (document, "", 0)})

        outcome = check_passive_by_default(subject, self.DEFINITION)

        assert outcome.skip_reason is SkipReason.COMPARISON_NOT_POSSIBLE
