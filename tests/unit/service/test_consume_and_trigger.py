"""`consume` and `trigger` do their work in the service layer.

Both commands built the brief and answered the event inside the Click
function, so the MCP server, or any caller but the CLI, had no function
to call. The work is in the consume feature's
service (`consume_package`, `respond_to_event`) now; the commands parse, call and render.
"""

from __future__ import annotations

import json
from typing import Final

import pytest
from click.testing import CliRunner

from miri_framework.cli.output import ErrorCode
from miri_framework.integration import TriggerResponse
from miri_py.app.cli import miri
from miri_py.core.service import ServiceError
from miri_py.features.consume.service.consume import consume_package
from miri_py.features.consume.service.trigger import (
    MAX_REPORTED_PROBLEMS,
    respond_to_event,
)

MISSING_PACKAGE: Final[str] = "no_such_package_for_miri_tests"
EVENT: Final[str] = json.dumps(
    {
        "schema_version": "1",
        "kind": "dependency.version_change",
        "phase": "before",
        "subject": {"package": MISSING_PACKAGE},
    }
)


@pytest.mark.unit
class TestConsumePackage:
    """The service refuses what it cannot read, with the right code."""

    def test_no_package_is_a_usage_error(self) -> None:
        """Naming nothing is the caller's mistake: exit 2."""
        with pytest.raises(ServiceError) as raised:
            consume_package("")

        assert raised.value.code is ErrorCode.USAGE_ERROR
        assert raised.value.exit_code == 2

    def test_an_unreadable_package_names_itself(self) -> None:
        """The refusal says which package, and how to find readable ones."""
        with pytest.raises(ServiceError) as raised:
            consume_package(MISSING_PACKAGE)

        assert raised.value.code is ErrorCode.INVALID_PACKAGE_PATH
        assert MISSING_PACKAGE in raised.value.message
        assert raised.value.suggestions is not None
        assert any("--list" in hint for hint in raised.value.suggestions)


@pytest.mark.unit
@pytest.mark.cli
class TestTheConsumeCommand:
    """The command reports a refusal in the form it was asked for."""

    def test_a_refusal_is_for_a_person_without_json(self) -> None:
        """It printed the JSON envelope to the terminal before."""
        result = CliRunner().invoke(miri, ["consume", MISSING_PACKAGE])

        assert result.exit_code == 1
        assert "cannot read" in result.output
        assert '"ok": false' not in result.output

    def test_a_refusal_is_the_envelope_under_json(self) -> None:
        """--json still publishes the failure envelope."""
        result = CliRunner().invoke(miri, ["consume", MISSING_PACKAGE, "--json"])

        document = json.loads(result.stdout)
        assert result.exit_code == 1
        assert document["ok"] is False
        assert document["error"]["code"] == ErrorCode.VALIDATION
        assert document["error"]["legacy_code"] == ErrorCode.INVALID_PACKAGE_PATH


@pytest.mark.unit
class TestRespondToEvent:
    """The service answers an event or refuses it; it never guesses."""

    def test_no_event_is_a_usage_error(self) -> None:
        """Blank input is not an event."""
        with pytest.raises(ServiceError) as raised:
            respond_to_event("  \n")

        assert raised.value.code is ErrorCode.USAGE_ERROR

    def test_a_malformed_event_is_refused_not_answered(self) -> None:
        """Answering it with the absent shape would tell a broken binding all is well."""
        with pytest.raises(ServiceError) as raised:
            respond_to_event(json.dumps({"kind": "no.such.kind"}))

        assert raised.value.code is ErrorCode.VALIDATION
        assert raised.value.legacy_code is ErrorCode.VALIDATION_ERROR
        assert raised.value.details is not None
        problems = raised.value.details["errors"]
        assert isinstance(problems, list)
        assert 0 < len(problems) <= MAX_REPORTED_PROBLEMS

    def test_a_valid_event_is_answered(self) -> None:
        """An event about a package it cannot read still gets a response."""
        assert isinstance(respond_to_event(EVENT), TriggerResponse)


@pytest.mark.unit
@pytest.mark.cli
class TestTheTriggerCommand:
    """The command's output is always JSON: its caller is a binding."""

    def test_a_refusal_is_json_even_without_the_flag(self) -> None:
        """A binding parses stdout; a terminal-style error would break it."""
        result = CliRunner().invoke(miri, ["trigger"], input="")

        document = json.loads(result.stdout)
        assert result.exit_code == 1
        assert document["error"]["code"] == ErrorCode.VALIDATION
        assert document["error"]["legacy_code"] == ErrorCode.USAGE_ERROR

    def test_an_answer_is_one_json_document(self) -> None:
        """The response envelope, on stdout, exit 0."""
        result = CliRunner().invoke(miri, ["trigger", "--event", EVENT])

        assert result.exit_code == 0
        assert isinstance(json.loads(result.stdout), dict)
