"""MIRI trigger command — answer one Agent Integration event.

This is the contract layer's CLI surface: an event on stdin, the §4
envelope on stdout. It exists so a host binding can be a *translator* and
nothing more — a hook script converts its host's event shape into a
contract event, runs this, and converts the envelope back. The judgement
stays here, on the far side of a process boundary, which means:

* the binding cannot drift from the contract by reimplementing a decision;
* the engine is drivable by anything that can run a subprocess, so a
  second host binding costs a translator rather than a fork;
* and §7's "testable with no host at all" holds at the command line too —
  `echo '<event>' | miri trigger` is the whole conformance surface.
"""

from __future__ import annotations

import json
import sys

import click
from pydantic import ValidationError

from ...consume import BriefBuilder
from ...integration import AgentEvent, TriggerEngine
from ...mcp.provider import LocalMetadataProvider
from ..output import ErrorCode, emit_error, json_output_option


@click.command("trigger")
@click.option(
    "--event",
    default="",
    help="The event as JSON. Reads stdin when omitted.",
)
@json_output_option
@click.pass_context
def trigger(ctx: click.Context, event: str) -> bool:
    """⚡ Answer one Agent Integration Contract event.

    Reads an `agent-event-v1` event and writes the response envelope:
    findings when there is something to report, the absent shape when
    there is not. Output is always JSON — this surface has no human
    rendering, because its caller is a binding rather than a person.

    Examples:
        echo '{"schema_version":"1","kind":"dependency.version_change",
               "phase":"before","subject":{"package":"requests"}}' | miri trigger

        miri trigger --event "$(cat event.json)"
    """
    raw = event or sys.stdin.read()
    if not raw.strip():
        emit_error(
            ErrorCode.USAGE_ERROR,
            "no event given: pass --event or pipe one on stdin",
            command="trigger",
        )

    try:
        parsed = AgentEvent.model_validate_json(raw)
    except ValidationError as exc:
        # A malformed event is the caller's fault and is reported as
        # such. It is NOT answered with the absent shape: absence means
        # "nothing to report about this package", and using it here would
        # tell a broken binding that everything is fine.
        emit_error(
            ErrorCode.VALIDATION_ERROR,
            f"event does not satisfy agent-event-v1: {exc.error_count()} problem(s)",
            command="trigger",
            details={"errors": [str(error["loc"]) for error in exc.errors()[:5]]},
        )

    response = TriggerEngine(builder=BriefBuilder(LocalMetadataProvider())).respond(
        parsed
    )
    click.echo(json.dumps(response.to_wire()))
    return True
