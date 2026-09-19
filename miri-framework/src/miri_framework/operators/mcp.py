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

from ..config import current
from ..engine.findings import CheckOutcome, Violation
from ..engine.models import CheckDefinition
from ..json_types import JsonObject, JsonValue
from .expectations import field_violations

#: One request/response exchange must finish well inside this.
INVOKE_TIMEOUT_SECONDS: Final[float] = 60.0

METHOD_TOOLS_CALL: Final[str] = "tools/call"

KEY_ENVELOPE_JSON: Final[str] = "envelope_json"
KEY_RESPONSE_JSON: Final[str] = "response_json"

#: Where MCP nests a tool result's payload text.
_RESULT: Final[str] = "result"
_CONTENT: Final[str] = "content"
_TEXT: Final[str] = "text"


def _envelope_of(response: dict) -> tuple[JsonValue | None, str | None]:
    """The §4 envelope inside a tools/call response.

    Args:
        response: The parsed JSON-RPC response.

    Returns:
        ``(envelope, None)`` when present and parseable, else
        ``(None, reason)``.
    """
    result = response.get(_RESULT)
    if not isinstance(result, dict):
        return None, "response carries no result object"
    content = result.get(_CONTENT)
    if not isinstance(content, list) or not content:
        return None, "tool result carries no content"
    first = next(iter(content))
    if not isinstance(first, dict) or _TEXT not in first:
        return None, "tool content is not text"
    try:
        return json.loads(first[_TEXT]), None
    except ValueError:
        return None, f"tool content is not JSON (starts: {first[_TEXT][:60]!r})"


def invoke(
    definition: CheckDefinition,
    *,
    method: str,
    tool: str | None,
    arguments: dict,
    expect: dict,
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

    violations: list[Violation] = []
    if KEY_RESPONSE_JSON in expect:
        violations.extend(
            field_violations(definition, response, expect[KEY_RESPONSE_JSON], location)
        )
    if KEY_ENVELOPE_JSON in expect:
        envelope, reason = _envelope_of(response)
        if reason is not None:
            violations.append(
                Violation.for_check(definition, reason, location=location)
            )
        else:
            violations.extend(
                field_violations(
                    definition, envelope, expect[KEY_ENVELOPE_JSON], location
                )
            )
    if violations:
        return CheckOutcome.failed(definition, violations)
    return CheckOutcome.passed(definition)
