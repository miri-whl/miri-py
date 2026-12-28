"""mcp.* operators: the metadata surface contract, executed on the wire.

The `surface` family's checks are about the MCP metadata surface: what
an envelope must stamp, how absence differs from failure, how caps and
purls behave. A rule names a tool, its arguments, and expectations over
two layers of the exchange — the raw JSON-RPC response
(`response_json`) and the §4 envelope the tool result carries
(`envelope_json`, parsed from the MCP text content). The subject argv —
the command that becomes the server — comes from configuration, so the
same rule files drive any product's surface.
"""

from __future__ import annotations

import json
import subprocess
from typing import Final

from pydantic import BaseModel, ConfigDict, StrictStr

from ..config import current
from ..engine.findings import CheckOutcome, Violation
from ..engine.models import CheckDefinition
from ..foreign import Foreign
from ..json_types import JsonObject, JsonValue
from .expectations import field_violations

#: One request/response exchange must finish well inside this.
INVOKE_TIMEOUT_SECONDS: Final[float] = 60.0

METHOD_TOOLS_CALL: Final[str] = "tools/call"


class ExpectedAnswer(BaseModel):
    """What a rule expects of one exchange: its `expect` block.

    Attributes:
        envelope_json: What fields of the §4 envelope must hold.
        response_json: What fields of the raw JSON-RPC response must hold.
    """

    model_config = ConfigDict(frozen=True)

    envelope_json: dict[str, JsonObject] | None = None
    response_json: dict[str, JsonObject] | None = None


class _ToolContent(Foreign):
    """One content block of a tool result.

    Attributes:
        text: The block's text; None when it carries none.
    """

    text: StrictStr | None = None


class _ToolResult(Foreign):
    """What a tools/call answered.

    Attributes:
        content: Its content blocks, as written.
    """

    content: tuple[JsonValue, ...] = ()


class _ToolResponse(Foreign):
    """The slice of a JSON-RPC response that carries a tool result.

    Attributes:
        result: The result; None when the response carries no object there.
    """

    result: _ToolResult | None = None


def _envelope_of(response: JsonValue) -> tuple[JsonValue | None, str | None]:
    """The §4 envelope inside a tools/call response.

    The surface under judgement wrote every level of this, so each one
    that has the wrong shape is a reason to report, never an error.

    Args:
        response: The parsed JSON-RPC response, whatever it holds.

    Returns:
        ``(envelope, None)`` when present and parseable, else
        ``(None, reason)``.
    """
    answered = _ToolResponse.read(response)
    if answered is None or answered.result is None:
        return None, "response carries no result object"
    if not answered.result.content:
        return None, "tool result carries no content"
    first = _ToolContent.read(answered.result.content[0])
    if first is None or first.text is None:
        return None, "tool content is not text"
    try:
        return json.loads(first.text), None
    except ValueError:
        return None, f"tool content is not JSON (starts: {first.text[:60]!r})"


def invoke(
    definition: CheckDefinition,
    *,
    method: str,
    tool: str | None,
    arguments: JsonObject,
    expect: JsonObject,
) -> CheckOutcome:
    """One JSON-RPC exchange with the configured surface, judged.

    Args:
        definition: The check being evaluated.
        method: The JSON-RPC method (tools/call, tools/list, initialize).
        tool: The tool name, for tools/call.
        arguments: The tool arguments.
        expect: The validated expectation block.

    Returns:
        Pass, or one violation per failed expectation. A surface that
        cannot be launched, answers nothing, or answers non-JSON is a
        single violation — the check asked and the surface did not
        answer the contract.
    """
    subject = list(current().family_config(definition.target).subject)
    location = f"{method}:{tool or '-'}"
    if not subject:
        return CheckOutcome.failed(
            definition,
            [
                Violation.for_check(
                    definition,
                    "no subject configured for this family - miri.yaml "
                    "must declare families.<family>.subject",
                    location=location,
                )
            ],
        )
    params: JsonObject = {}
    if method == METHOD_TOOLS_CALL:
        params = {"name": tool, "arguments": arguments}
    request = json.dumps(
        {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    )
    try:
        completed = subprocess.run(
            subject,
            input=request + "\n",
            capture_output=True,
            text=True,
            timeout=INVOKE_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return CheckOutcome.failed(
            definition,
            [
                Violation.for_check(
                    definition,
                    f"surface did not answer: {error}",
                    location=location,
                )
            ],
        )
    first_line = completed.stdout.splitlines()[0] if completed.stdout else ""
    try:
        response = json.loads(first_line)
    except ValueError:
        return CheckOutcome.failed(
            definition,
            [
                Violation.for_check(
                    definition,
                    "surface answered non-JSON " f"(starts: {first_line[:60]!r})",
                    location=location,
                )
            ],
        )

    expected = ExpectedAnswer.model_validate(expect)
    violations: list[Violation] = []
    if expected.response_json is not None:
        violations.extend(
            field_violations(definition, response, expected.response_json, location)
        )
    if expected.envelope_json is not None:
        envelope, reason = _envelope_of(response)
        if reason is not None:
            violations.append(
                Violation.for_check(definition, reason, location=location)
            )
        else:
            violations.extend(
                field_violations(definition, envelope, expected.envelope_json, location)
            )
    if violations:
        return CheckOutcome.failed(definition, violations)
    return CheckOutcome.passed(definition)
