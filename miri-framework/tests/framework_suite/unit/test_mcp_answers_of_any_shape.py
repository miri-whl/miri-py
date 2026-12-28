"""The mcp.invoke operator reports a malformed answer; it never raises.

The surface under judgement writes the whole response. Two shapes used to
stop the run instead of failing the check: a response that is JSON but not
an object, and a content block whose `text` is not a string.
"""

from __future__ import annotations

import json
import subprocess

import pytest

from miri_framework.engine.families import CheckTarget, checks_for
from miri_framework.engine.findings import OutcomeStatus
from miri_framework.json_types import JsonValue
from miri_framework.operators.mcp import METHOD_TOOLS_CALL, invoke

pytestmark = pytest.mark.unit

NO_RESULT = "response carries no result object"
NO_CONTENT = "tool result carries no content"
NOT_TEXT = "tool content is not text"


def message_for(monkeypatch: pytest.MonkeyPatch, answer: JsonValue) -> str:
    """What the operator says about a surface that gives one answer.

    Args:
        monkeypatch: Stands in for the surface's process.
        answer: The JSON document the surface prints.

    Returns:
        The one violation's message; empty when the check passed.
    """

    def run(
        argv: list[str], **_options: str | bool | float
    ) -> subprocess.CompletedProcess[str]:
        """The surface's process.

        Args:
            argv: The surface's command.
            _options: How it is run.

        Returns:
            The process, finished.
        """
        return subprocess.CompletedProcess(argv, 0, json.dumps(answer) + "\n", "")

    monkeypatch.setattr(subprocess, "run", run)
    definition = next(iter(checks_for(CheckTarget.SURFACE).checks.values()))
    outcome = invoke(
        definition,
        method=METHOD_TOOLS_CALL,
        tool="miri_list_packages",
        arguments={},
        expect={"envelope_json": {"ok": {"eq": True}}},
    )
    if outcome.status is OutcomeStatus.PASSED:
        return ""
    (violation,) = outcome.violations
    return violation.message


def answered(*content: JsonValue) -> JsonValue:
    """A JSON-RPC response carrying these content blocks.

    Args:
        content: The blocks.

    Returns:
        The response.
    """
    return {"jsonrpc": "2.0", "id": 1, "result": {"content": list(content)}}


@pytest.mark.parametrize("answer", [None, 5, "text", [], [{"result": {}}]])
def test_a_response_that_is_no_object_has_no_result(
    monkeypatch: pytest.MonkeyPatch, answer: JsonValue
) -> None:
    """A JSON document that isn't an object fails the check with a reason.

    Args:
        monkeypatch: Stands in for the surface's process.
        answer: What the surface prints.
    """
    assert message_for(monkeypatch, answer) == NO_RESULT


@pytest.mark.parametrize("text", [None, 5, ["{}"], {"ok": True}])
def test_text_that_is_no_string_is_not_text(
    monkeypatch: pytest.MonkeyPatch, text: JsonValue
) -> None:
    """A `text` of another type fails the check with a reason.

    Args:
        monkeypatch: Stands in for the surface's process.
        text: What the content block carries.
    """
    assert message_for(monkeypatch, answered({"type": "text", "text": text})) == (
        NOT_TEXT
    )


@pytest.mark.parametrize(
    ("answer", "message"),
    [
        ({"error": {"code": 1}}, NO_RESULT),
        ({"result": []}, NO_RESULT),
        ({"result": {}}, NO_CONTENT),
        ({"result": {"content": "x"}}, NO_CONTENT),
        (answered(), NO_CONTENT),
        (answered("x"), NOT_TEXT),
        (answered({"type": "image"}), NOT_TEXT),
        (answered({"text": "nope"}), "tool content is not JSON (starts: 'nope')"),
        (answered({"text": '{"ok": true}'}), ""),
        (answered({"text": '{"ok": true}'}, 5), ""),
    ],
)
def test_each_missing_level_is_named(
    monkeypatch: pytest.MonkeyPatch, answer: JsonValue, message: str
) -> None:
    """The first level that isn't there is the one the message names.

    Args:
        monkeypatch: Stands in for the surface's process.
        answer: What the surface prints.
        message: What the operator says about it.
    """
    assert message_for(monkeypatch, answer) == message
