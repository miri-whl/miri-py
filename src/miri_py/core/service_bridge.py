"""Where the CLI meets the service layer.

A service function returns a payload model, raises `ServiceError` and
reports progress to a `ProgressSink`. This module is the CLI's half of
that contract: it draws progress with Rich and reports a failure the way
the command was asked to, as the JSON error envelope under `--json` and
as a red line for a person otherwise. The MCP server keeps the other half.
"""

import sys
from collections.abc import Iterator
from contextlib import contextmanager
from typing import NoReturn

from rich.console import Console
from rich.markup import escape
from rich.progress import BarColumn, Progress, SpinnerColumn, TaskID, TextColumn

from miri_framework.cli.context import MIRIContext
from miri_framework.cli.output import emit_error
from miri_py.core.service import NullProgressSink, ProgressSink, ServiceError


class RichProgressSink:
    """A progress sink that draws each task on a Rich progress display."""

    def __init__(self, progress: Progress) -> None:
        """Draw on the given display.

        Args:
            progress: A started Rich progress display.
        """
        self._progress = progress

    def task(self, description: str, total: float | None = None) -> int:
        """Add a task to the display.

        Args:
            description: What the work is.
            total: How many steps it has, or None for a spinner.

        Returns:
            The Rich task id.
        """
        return int(self._progress.add_task(description, total=total))

    def update(
        self,
        task: int,
        *,
        description: str | None = None,
        completed: float | None = None,
    ) -> None:
        """Move a task on the display.

        Args:
            task: The id `task` returned.
            description: A new description, or None to keep the old one.
            completed: Steps done so far, or None to leave it unchanged.
        """
        self._progress.update(
            TaskID(task), description=description, completed=completed
        )


@contextmanager
def progress_sink(
    miri_ctx: MIRIContext, *, transient: bool = True
) -> Iterator[ProgressSink]:
    """Give a service function somewhere to report progress.

    Machine output and `--quiet` draw nothing: a progress bar on stdout
    would corrupt the JSON document, and a quiet run asked for silence.

    Args:
        miri_ctx: The shared CLI context.
        transient: Whether the display clears when the work ends.

    Yields:
        A sink that draws with Rich, or one that discards every report.
    """
    if miri_ctx.json_output or miri_ctx.quiet:
        yield NullProgressSink()
        return
    with _display(miri_ctx.console, transient=transient) as progress:
        yield RichProgressSink(progress)


def _display(console: Console, *, transient: bool) -> Progress:
    """The progress display every service-backed command shares.

    Args:
        console: Where to draw it.
        transient: Whether it clears when the work ends.

    Returns:
        A progress display with a spinner, a description, a bar and a
        percentage; the bar stays empty for a task with no total.
    """
    return Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
        console=console,
        transient=transient,
    )


def emit_service_error(error: ServiceError, command: str = "") -> NoReturn:
    """Print a service failure as the error envelope and exit.

    Args:
        error: The failure the service raised.
        command: The invoked command, so derived suggestions name the real
            surface.

    Returns:
        Never returns; the process exits with the error's exit code.
    """
    emit_error(error.machine_error(command), exit_code=error.exit_code)


def report_service_error(
    miri_ctx: MIRIContext, error: ServiceError, command: str
) -> NoReturn:
    """Report a service failure in the form the command was asked for.

    Args:
        miri_ctx: The shared CLI context.
        error: The failure the service raised.
        command: The invoked command, so suggestions name the real surface.

    Returns:
        Never returns; the process exits with the error's exit code.
    """
    if miri_ctx.json_output:
        emit_service_error(error, command)
    miri_ctx.console.print(f"[red]✗ {escape(error.message)}[/red]")
    for suggestion in error.machine_error(command).suggestions:
        miri_ctx.console.print(f"  [dim]→ {escape(suggestion)}[/dim]")
    sys.exit(error.exit_code)
