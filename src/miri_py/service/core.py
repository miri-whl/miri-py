"""The contract a service function keeps with whatever front calls it.

A service function sits behind both the CLI and the MCP server: it
takes typed arguments and returns the payload model the command's
`--json` output already publishes. It never prints, prompts or exits,
because only the front knows whether a person or an agent is reading.
Two things cross that line instead:

- a failure, raised as `ServiceError`, which carries the same machine
  code, message and suggestions the CLI's error envelope publishes
  (MIRI-CLI-013/014), so both fronts report it identically;
- progress, reported to a `ProgressSink`, which the CLI draws as a Rich
  progress bar and the MCP server turns into progress notifications.
"""

from typing import Final, Protocol

from miri_framework.cli.output import ErrorCode, MachineError
from miri_framework.json_types import JsonObject

# The exit code a failure ends the CLI process with unless the service
# names another: the conventional "the command failed" status.
DEFAULT_SERVICE_EXIT_CODE: Final[int] = 1


class ServiceError(Exception):
    """A service function's failure, in the terms the error envelope uses.

    Attributes:
        code: The stable machine error code.
        message: The human-facing explanation.
        details: Structured context for the error, or None.
        suggestions: Next actions the service knows to be right, or None
            to derive them from the code and message.
        exit_code: The status the CLI exits with when it reports this.
    """

    def __init__(
        self,
        code: ErrorCode,
        message: str,
        *,
        details: JsonObject | None = None,
        suggestions: list[str] | None = None,
        exit_code: int = DEFAULT_SERVICE_EXIT_CODE,
    ) -> None:
        """Record the failure.

        Args:
            code: The stable machine error code.
            message: The human-facing explanation.
            details: Structured context for the error.
            suggestions: Next actions; omit to derive them from the code.
            exit_code: The status the CLI exits with.
        """
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details
        self.suggestions = suggestions
        self.exit_code = exit_code

    def machine_error(self, command: str = "") -> MachineError:
        """The error object both fronts publish for this failure.

        Args:
            command: The invoked command, so derived suggestions name the
                real surface.

        Returns:
            The `error` object of the failure envelope.
        """
        suggestions = (
            self.suggestions
            if self.suggestions is not None
            else self.code.suggestions_for(self.message, command)
        )
        return MachineError(
            code=self.code,
            message=self.message,
            retryable=self.code.is_retryable(),
            suggestions=suggestions,
            details=self.details,
        )


class ProgressSink(Protocol):
    """Where a service function reports how far a long operation has got."""

    def task(self, description: str, total: float | None = None) -> int:
        """Start a unit of work.

        Args:
            description: What the work is, in a few words.
            total: How many steps it has, or None when that is unknown.

        Returns:
            A handle to pass to `update`.
        """
        ...

    def update(
        self,
        task: int,
        *,
        description: str | None = None,
        completed: float | None = None,
    ) -> None:
        """Report progress on a unit of work.

        Args:
            task: The handle `task` returned.
            description: A new description, or None to keep the old one.
            completed: Steps done so far, or None to leave it unchanged.
        """
        ...


class NullProgressSink:
    """A sink that discards every report, for callers that show none."""

    def __init__(self) -> None:
        """Start with no tasks."""
        self._tasks = 0

    def task(self, description: str, total: float | None = None) -> int:
        """Hand out a fresh handle and record nothing.

        Args:
            description: Ignored.
            total: Ignored.

        Returns:
            A handle unique within this sink.
        """
        self._tasks += 1
        return self._tasks

    def update(
        self,
        task: int,
        *,
        description: str | None = None,
        completed: float | None = None,
    ) -> None:
        """Discard the report.

        Args:
            task: Ignored.
            description: Ignored.
            completed: Ignored.
        """
