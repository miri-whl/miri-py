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
from typing import Final

import click

from miri_framework.cli.output import emit_error, json_output_option

from ....core.service import ServiceError
from ..service.trigger import respond_to_event

COMMAND_NAME: Final[str] = "trigger"


@click.command(COMMAND_NAME)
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
    try:
        response = respond_to_event(event or sys.stdin.read())
    except ServiceError as error:
        # Always the JSON envelope, never the terminal form
        # `report_service_error` prints without --json: the caller is a
        # binding parsing stdout.
        emit_error(
            error.code,
            error.message,
            exit_code=error.exit_code,
            details=error.details,
            suggestions=error.suggestions,
            command=COMMAND_NAME,
            legacy_code=error.legacy_code,
        )
    click.echo(json.dumps(response.to_wire()))
    return True
