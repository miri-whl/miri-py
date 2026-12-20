"""The server's own tools: follow a gated run it started, and stop one.

`build` and `score_execute` start their runs in the background
(`core.mcp.background`); these two read and steer them. Neither mirrors
a command: on the CLI a run is the command itself, followed in the
terminal and stopped with Ctrl-C.
"""

from __future__ import annotations

from typing import Annotated

from pydantic import Field

from ...core.mcp import background
from ...core.mcp.background import MAX_WAIT_SECONDS, RunStatus, RunStatusList
from ...core.mcp.workspace import Workspace

RunId = Annotated[
    str, Field(description="The run's id, as build or score_execute returned it.")
]


def run_status(
    workspace: Workspace,
    run: Annotated[
        str | None,
        Field(
            description="The run's id, as build or score_execute returned it. "
            "Every run this server started, newest first, when left out."
        ),
    ] = None,
    wait_seconds: Annotated[
        float,
        Field(
            ge=0,
            le=MAX_WAIT_SECONDS,
            description="Wait up to this long for the run (or, with none named, "
            "the one under way) to end before answering.",
        ),
    ] = 0,
) -> RunStatusList:
    """Follow a gated run: its step, then its result or its error.

    A finished run's result is the document its command prints with
    --json; a failed run's error carries the command's error code and
    suggestions. Changes nothing.

    Args:
        workspace: The project the server serves.
        run: One run's id, or None for all of them.
        wait_seconds: How long to wait for it to end.

    Returns:
        The runs asked about, newest first.

    Raises:
        ServiceError: USAGE_ERROR for a run this server did not start.
    """
    del workspace  # The runs are the server's, whatever project they ran in.
    return background.BOARD.status(run, wait_seconds)


def cancel_run(workspace: Workspace, run: RunId) -> RunStatus:
    """Stop a gated run this server started, at its next step.

    A step under way finishes first: the build backend, or the checks that
    run the wheel's examples. What the run had written stays. A run that
    has already ended is left as it was.

    Args:
        workspace: The project the server serves.
        run: The run's id.

    Returns:
        The run's status: cancelling until it reaches its next step.

    Raises:
        ServiceError: USAGE_ERROR for a run this server did not start.
    """
    del workspace  # The runs are the server's, whatever project they ran in.
    return background.BOARD.cancel(run)
