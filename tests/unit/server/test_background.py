"""The run board: one gated run at a time, followed and stopped by id (M5).

Each case runs a stand-in job on a fresh board, so nothing here builds a
wheel or runs a package's code; `tests/integration/test_mcp_gated.py`
drives the real tools.
"""

from __future__ import annotations

import threading
from typing import Final

import pytest
from pydantic import BaseModel

from miri_framework.cli.output import ErrorCode
from miri_py.core.mcp.background import (
    MESSAGE_CRASHED,
    NOTES_KEPT,
    LiveRun,
    RunBoard,
    RunState,
    RunStatus,
)
from miri_py.core.mcp.confirm import GatedTool
from miri_py.core.service import ServiceError

pytestmark = [pytest.mark.unit]

#: How long a test lets a stand-in run take before it calls it stuck.
WAIT: Final[float] = 10.0
COMMAND: Final[str] = "build"


class Built(BaseModel):
    """A payload, as a command's would be.

    Attributes:
        wheel: The wheel it names.
    """

    wheel: str = "pkg-1.0-py3-none-any.whl"


def _ended(board: RunBoard, status: RunStatus) -> RunStatus:
    """Wait for a run to end, and give its last status.

    Args:
        board: The board it runs on.
        status: Its status as it started.

    Returns:
        Its status once ended.
    """
    (ended,) = board.status(status.run, WAIT).runs
    assert ended.ended_utc is not None, ended
    return ended


class TestHowARunEnds:
    """A run ends finished, failed or cancelled, and says which."""

    def test_a_payload_ends_in_its_command_s_envelope(self) -> None:
        """The result is what the command prints with --json."""
        board = RunBoard()
        status = _ended(board, board.start(GatedTool.BUILD, COMMAND, lambda _: Built()))
        assert status.state is RunState.FINISHED
        assert status.result is not None
        assert status.result["ok"] is True
        assert status.result["wheel"] == Built().wheel

    def test_a_document_ends_as_it_is(self) -> None:
        """score's lint-report-v1 is its own wire form."""
        board = RunBoard()
        report = {"report_type": "lint-report-v1"}
        status = _ended(
            board, board.start(GatedTool.SCORE_EXECUTE, "score", lambda _: report)
        )
        assert status.result == report

    def test_a_service_error_keeps_its_code(self) -> None:
        """The run fails with the code the command would exit with."""

        def fails(_: LiveRun) -> Built:
            raise ServiceError(ErrorCode.BUILD_FAILED, "the backend failed")

        board = RunBoard()
        status = _ended(board, board.start(GatedTool.BUILD, COMMAND, fails))
        assert status.state is RunState.FAILED
        assert status.error is not None
        assert status.error.code is ErrorCode.BUILD_FAILED
        assert status.error.suggestions

    def test_a_crash_names_no_detail(self) -> None:
        """Anything else is INTERNAL_ERROR with the fixed message."""

        def crashes(_: LiveRun) -> Built:
            raise RuntimeError("the private detail a trace names")

        board = RunBoard()
        status = _ended(board, board.start(GatedTool.BUILD, COMMAND, crashes))
        assert status.error is not None
        assert status.error.code is ErrorCode.INTERNAL_ERROR
        assert status.error.message == MESSAGE_CRASHED

    def test_a_cancelled_run_stops_at_its_next_step(self) -> None:
        """The step under way finishes; the next one never starts."""
        reached = threading.Event()
        release = threading.Event()
        steps: list[str] = []

        def two_steps(live: LiveRun) -> Built:
            live.task("first step")
            reached.set()
            assert release.wait(WAIT)
            steps.append("first done")
            live.task("second step")
            steps.append("second done")
            return Built()

        board = RunBoard()
        started = board.start(GatedTool.BUILD, COMMAND, two_steps)
        assert reached.wait(WAIT)

        assert board.cancel(started.run).state is RunState.CANCELLING
        release.set()

        assert _ended(board, started).state is RunState.CANCELLED
        assert steps == ["first done"]

    def test_an_ended_run_is_left_as_it_was(self) -> None:
        """Cancelling a finished run changes nothing."""
        board = RunBoard()
        status = _ended(board, board.start(GatedTool.BUILD, COMMAND, lambda _: Built()))
        assert board.cancel(status.run).state is RunState.FINISHED


class TestFollowingARun:
    """run_status names the step, keeps the notes, and refuses a stranger."""

    def test_the_step_is_what_progress_last_said(self) -> None:
        """A status read mid-run carries the step's description."""
        reached = threading.Event()
        release = threading.Event()

        def reports(live: LiveRun) -> Built:
            handle = live.task("building")
            live.update(handle, description="enhancing")
            reached.set()
            assert release.wait(WAIT)
            return Built()

        board = RunBoard()
        started = board.start(GatedTool.BUILD, COMMAND, reports)
        assert reached.wait(WAIT)
        (now,) = board.status(started.run, 0).runs
        release.set()

        assert (now.state, now.step) == (RunState.RUNNING, "enhancing")
        assert _ended(board, started).step is None

    def test_only_the_newest_notes_are_kept(self) -> None:
        """A chatty run cannot grow its status without bound."""

        def chatty(live: LiveRun) -> Built:
            for number in range(NOTES_KEPT + 5):
                live.note(f"note {number}")
            return Built()

        board = RunBoard()
        notes = _ended(board, board.start(GatedTool.BUILD, COMMAND, chatty)).notes
        assert len(notes) == NOTES_KEPT
        assert notes[-1] == f"note {NOTES_KEPT + 4}"

    def test_every_run_is_listed_newest_first(self) -> None:
        """With no run named, run_status lists what this server started."""
        board = RunBoard()
        first = _ended(board, board.start(GatedTool.BUILD, COMMAND, lambda _: Built()))
        second = _ended(
            board, board.start(GatedTool.SCORE_EXECUTE, "score", lambda _: {})
        )
        assert [run.run for run in board.status(None, 0).runs] == [
            second.run,
            first.run,
        ]

    def test_a_run_this_server_did_not_start_is_refused(self) -> None:
        """Its id is a usage error that names it."""
        with pytest.raises(ServiceError) as raised:
            RunBoard().status("build-00000000", 0)
        assert raised.value.code is ErrorCode.USAGE_ERROR
        assert "build-00000000" in raised.value.message


class TestTheSlot:
    """One gated call or run at a time; a refusal is BUSY and retryable."""

    def test_a_call_inside_another_call_is_busy(self) -> None:
        """init and generate hold the slot while they run."""
        board = RunBoard()
        with board.claim(), pytest.raises(ServiceError) as raised, board.claim():
            pass
        assert raised.value.code is ErrorCode.BUSY
        assert raised.value.machine_error().retryable is True

    def test_a_run_under_way_is_named(self) -> None:
        """The refusal names the run to follow or stop."""
        release = threading.Event()
        board = RunBoard()
        with board.claim():
            going = board.start(
                GatedTool.BUILD, COMMAND, lambda _: release.wait(WAIT) and {}
            )
        try:
            with pytest.raises(ServiceError) as raised, board.claim():
                pass
        finally:
            release.set()
        assert going.run in raised.value.message

    def test_the_slot_frees_when_the_run_ends(self) -> None:
        """Once the run is over, the next gated call goes ahead."""
        board = RunBoard()
        with board.claim():
            started = board.start(GatedTool.BUILD, COMMAND, lambda _: Built())
        _ended(board, started)
        with board.claim():
            pass

    def test_the_slot_frees_when_a_call_fails(self) -> None:
        """A refused token does not leave the server busy."""
        board = RunBoard()
        with pytest.raises(ServiceError), board.claim():
            raise ServiceError(ErrorCode.CONFIRMATION_REQUIRED, "no token")
        with board.claim():
            pass
