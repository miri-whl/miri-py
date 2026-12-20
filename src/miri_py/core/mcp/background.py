"""Gated runs in the background: started at once, followed and stopped by id (phase 0.12.0, M5).

A build or an executing score can take minutes, longer than a client
waits for one call. `build` and `score_execute` clear their gate inside
the call, start the run on a thread of its own, and answer at once with
the run's id. A client that stops waiting, or a connection that drops,
loses nothing: `run_status` reads the run's step and, once it ends, the
document its command prints with `--json`, or the error it reports.

The server makes one gated run at a time, since two builds into one
`dist/` would race. A gated call that comes while one is under way is
refused with `BUSY` before its token is checked, so the token is not
spent: the caller follows the run, or cancels it, and calls again. The
retry still checks the token, so a run that changed the project or the
wheel (a build regenerates the agent-metadata and writes `dist/`) makes
it refuse, and the caller plans again. `init` and `generate` hold the
slot only for their own call.

`cancel_run` stops a run at its next step. A step under way finishes
first: the build backend, the checks that run a wheel's examples. What
it had written stays.

A run lives as long as the server. Over stdio the server stops when the
client closes, and its run stops with it.

This is arghos's `core/mcp/background.py`, without the event loop: a
miri run makes no async calls, so it can only stop between its steps.
"""

from __future__ import annotations

import logging
import secrets
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from miri_framework.cli.output import ErrorCode, MachineError, build_success_envelope

from ..json_types import JsonObject
from ..service import ServiceError
from .confirm import GatedTool

_LOG = logging.getLogger(__name__)

#: What a client is told when a tool or a run crashes: the trace stays in
#: the server's log, where it may name what a client should not see.
MESSAGE_CRASHED: Final[str] = (
    "the tool failed unexpectedly; the server's log on stderr has the details"
)
#: The longest `run_status` waits for a run to end, in seconds: a client's
#: call should come back well before its own timeout.
MAX_WAIT_SECONDS: Final[float] = 60.0
#: The newest notes a run's status carries.
NOTES_KEPT: Final[int] = 50
#: Random bytes in a run's id, after the tool's name.
RUN_ID_BYTES: Final[int] = 4

ERROR_BUSY: Final[str] = (
    "this server makes one gated run at a time, and {which} is under way; "
    "follow it with run_status or stop it with cancel_run, then call again. "
    "The confirm token was not used, but the retry still checks it: if that "
    "run changed the project or the wheel, plan again for a new one"
)
BUSY_RUN: Final[str] = "run {run}"
BUSY_CALL: Final[str] = "another gated call"
ERROR_UNKNOWN_RUN: Final[str] = (
    "this server did not start run {run!r}: it was started by a server that "
    "has since stopped, or the id is wrong. run_status without a run lists "
    "the runs this server started"
)
FIELD_RUN: Final[str] = "run"


class RunState(StrEnum):
    """Where a background run is."""

    RUNNING = "running"
    #: Asked to stop; stops at its next step.
    CANCELLING = "cancelling"
    #: `result` holds the document its command prints with --json.
    FINISHED = "finished"
    #: `error` holds the error its command reports.
    FAILED = "failed"
    CANCELLED = "cancelled"


class RunStatus(BaseModel):
    """A background run as it stands: its step, then its result or its error.

    Attributes:
        run: The run's id.
        tool: The gated tool that started it.
        state: Where it is.
        started_utc: When it started.
        ended_utc: When it ended, or None while it runs.
        step: What it is doing now, as its command's progress says it.
        notes: What it reported along the way, newest last.
        result: Once finished, the document its command prints with --json.
        error: Once failed, the error its command reports, code and all.
    """

    model_config = ConfigDict(frozen=True)

    run: str
    tool: GatedTool
    state: RunState
    started_utc: str
    ended_utc: str | None = None
    step: str | None = None
    notes: list[str] = Field(default_factory=list)
    result: JsonObject | None = None
    error: MachineError | None = None


class RunStatusList(BaseModel):
    """The background runs asked about, newest first.

    Attributes:
        runs: Their statuses.
    """

    model_config = ConfigDict(frozen=True)

    runs: list[RunStatus]


class RunCancelled(BaseException):
    """Raised inside a run at its next step once it is asked to stop.

    A BaseException, as `KeyboardInterrupt` is, so a step's own
    `except Exception` cannot swallow it and carry on.
    """


def as_document(answer: BaseModel | JsonObject) -> JsonObject:
    """What the command prints for a tool body's answer.

    Args:
        answer: A payload, or a document that is already the command's
            published form (`score`'s lint-report-v1).

    Returns:
        The payload in the success envelope, or the document as it is.
    """
    if isinstance(answer, BaseModel):
        return build_success_envelope(answer)
    return answer


def failure_of(error: BaseException, command: str) -> MachineError:
    """The error a command reports for what stopped it.

    Args:
        error: The exception.
        command: The command the tool mirrors, for the suggestions.

    Returns:
        A ServiceError's own error; for anything else, INTERNAL_ERROR with
        a fixed message, the trace going to the server's log.
    """
    if isinstance(error, ServiceError):
        return error.machine_error(command)
    _LOG.error("a gated run failed unexpectedly", exc_info=error)
    return MachineError(code=ErrorCode.INTERNAL_ERROR, message=MESSAGE_CRASHED)


def _now() -> datetime:
    """The time, in UTC.

    Returns:
        Now.
    """
    return datetime.now(UTC)


#: A started run's work: given where to report, its command's document.
RunWork = Callable[["LiveRun"], BaseModel | JsonObject]


@dataclass(eq=False)
class LiveRun:
    """One background run: the progress sink its thread reports to, and how it ended.

    The run's thread writes it; `run_status` and `cancel_run` read it from
    the server's threads, under `lock`.

    Attributes:
        run: The run's id.
        tool: The gated tool that started it.
        command: The command that tool mirrors, for an error's suggestions.
        started: When it started.
        lock: Guards every field below it.
        cancel_asked: Set by `cancel_run`.
        done: Set once the run has ended.
        step: What it is doing now.
        notes: What it reported.
        ended: When it ended.
        outcome: How it ended, once it has.
        result: Its command's document, once finished.
        error: Its command's error, once failed.
    """

    run: str
    tool: GatedTool
    command: str
    started: datetime = field(default_factory=_now)
    lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    cancel_asked: threading.Event = field(default_factory=threading.Event, repr=False)
    done: threading.Event = field(default_factory=threading.Event, repr=False)
    step: str | None = None
    notes: list[str] = field(default_factory=list)
    ended: datetime | None = None
    outcome: RunState | None = None
    result: JsonObject | None = None
    error: MachineError | None = None
    _tasks: int = field(default=0, init=False)

    # --- the progress sink the run reports to ---

    def task(self, description: str, total: float | None = None) -> int:
        """Start a step, or stop here if the run was asked to.

        Args:
            description: What the step is.
            total: Ignored: a status names the step, not a fraction.

        Returns:
            A handle for `update`.
        """
        del total
        self.checkpoint()
        with self.lock:
            self._tasks += 1
            self.step = description
            return self._tasks

    def update(
        self,
        task: int,
        *,
        description: str | None = None,
        completed: float | None = None,
    ) -> None:
        """Report a step's progress, or stop here if the run was asked to.

        Args:
            task: Ignored: one step goes at a time.
            description: What the step now says, or None to keep it.
            completed: Ignored.
        """
        del task, completed
        self.checkpoint()
        if description is not None:
            with self.lock:
                self.step = description

    def note(self, message: str) -> None:
        """Keep one line the run reported, as the command prints it on stderr.

        Args:
            message: The line.
        """
        with self.lock:
            self.notes = [*self.notes, message][-NOTES_KEPT:]

    def checkpoint(self) -> None:
        """Stop here if the run was asked to.

        Raises:
            RunCancelled: Once cancel was asked.
        """
        if self.cancel_asked.is_set():
            raise RunCancelled

    # --- the run's thread ---

    def work(self, job: RunWork) -> None:
        """Run the job on this thread, and keep how it ended.

        Args:
            job: The run's work.
        """
        outcome, result, error = RunState.FINISHED, None, None
        try:
            result = as_document(job(self))
        except RunCancelled:
            outcome = RunState.CANCELLED
        except Exception as exc:  # noqa: BLE001 - kept as the run's error
            # A run asked to stop may fail on the way out; it was still stopped.
            stopped = self.cancel_asked.is_set()
            outcome = RunState.CANCELLED if stopped else RunState.FAILED
            error = failure_of(exc, self.command)
        with self.lock:
            self.outcome, self.result, self.error = outcome, result, error
            self.ended, self.step = _now(), None
        self.done.set()

    # --- read and steered from the server ---

    @property
    def state(self) -> RunState:
        """Where the run is.

        Returns:
            How it ended, or whether it was asked to stop.
        """
        if self.outcome is not None:
            return self.outcome
        if self.cancel_asked.is_set():
            return RunState.CANCELLING
        return RunState.RUNNING

    def status(self) -> RunStatus:
        """The run as it stands now.

        Returns:
            Its status.
        """
        with self.lock:
            return RunStatus(
                run=self.run,
                tool=self.tool,
                state=self.state,
                started_utc=self.started.isoformat(),
                ended_utc=self.ended.isoformat() if self.ended else None,
                step=self.step,
                notes=list(self.notes),
                result=self.result,
                error=self.error,
            )


@dataclass
class RunBoard:
    """The runs this server started, and its one slot for a gated run."""

    _runs: dict[str, LiveRun] = field(default_factory=dict)
    #: A gated call is clearing its gate, or running in the call.
    _claimed: bool = False
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def _going(self) -> LiveRun | None:
        """The run still going, if there is one.

        Returns:
            It, or None.
        """
        return next(
            (live for live in self._runs.values() if not live.done.is_set()), None
        )

    @contextmanager
    def claim(self) -> Iterator[None]:
        """Hold the gated slot while a gated call clears its gate and runs or starts.

        Yields:
            Nothing: the slot is the caller's until the block ends, and
            then a started run's until it ends.

        Raises:
            ServiceError: BUSY, retryable, when another gated call or run
                holds the slot; the caller's token has not been read.
        """
        with self._lock:
            going = self._going()
            if self._claimed or going is not None:
                which = BUSY_RUN.format(run=going.run) if going else BUSY_CALL
                raise ServiceError(
                    ErrorCode.BUSY,
                    ERROR_BUSY.format(which=which),
                    details={FIELD_RUN: going.run} if going else None,
                )
            self._claimed = True
        try:
            yield
        finally:
            with self._lock:
                self._claimed = False

    def start(self, tool: GatedTool, command: str, job: RunWork) -> RunStatus:
        """Start a run on a thread of its own and answer with its status.

        Call it inside `claim`, once the token is accepted.

        Args:
            tool: The gated tool that starts it.
            command: The command that tool mirrors.
            job: The run's work.

        Returns:
            The run's status as it starts.
        """
        live = LiveRun(
            run=f"{tool.value}-{secrets.token_hex(RUN_ID_BYTES)}",
            tool=tool,
            command=command,
        )
        with self._lock:
            self._runs[live.run] = live
        threading.Thread(
            target=live.work, args=(job,), daemon=True, name=f"miri-run-{live.run}"
        ).start()
        return live.status()

    def _followed(self, run: str) -> LiveRun:
        """A run this server started.

        Args:
            run: Its id.

        Returns:
            The run.

        Raises:
            ServiceError: USAGE_ERROR when this server did not start it.
        """
        with self._lock:
            live = self._runs.get(run)
        if live is None:
            raise ServiceError(
                ErrorCode.USAGE_ERROR,
                ERROR_UNKNOWN_RUN.format(run=run),
                details={FIELD_RUN: run},
            )
        return live

    def status(self, run: str | None, wait_seconds: float) -> RunStatusList:
        """The runs asked about, after waiting for one to end if asked to.

        Args:
            run: One run's id, or None for every run this server started.
            wait_seconds: How long to wait for that run (or, with none
                named, the one going) to end before answering.

        Returns:
            The runs, newest first.
        """
        wait = min(max(wait_seconds, 0.0), MAX_WAIT_SECONDS)
        if run is not None:
            live = self._followed(run)
            live.done.wait(wait)
            return RunStatusList(runs=[live.status()])
        with self._lock:
            going = self._going()
        if going is not None:
            going.done.wait(wait)
        with self._lock:
            runs = list(reversed(self._runs.values()))
        return RunStatusList(runs=[live.status() for live in runs])

    def cancel(self, run: str) -> RunStatus:
        """Ask a run to stop at its next step.

        Args:
            run: Its id.

        Returns:
            Its status; a run that had already ended is left as it was.
        """
        live = self._followed(run)
        if not live.done.is_set():
            live.cancel_asked.set()
        return live.status()


#: The server's runs: one board for the life of the process.
BOARD: Final[RunBoard] = RunBoard()
