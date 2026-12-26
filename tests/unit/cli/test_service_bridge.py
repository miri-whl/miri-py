"""The CLI's half of the service contract: progress drawing and failure reports.

A service function never prints. These tests pin what the CLI does with
what it gets back: under `--json` a failure is the error envelope and
nothing draws on stdout; for a person a failure is a red line with its
suggestions, and the process exits with the service's exit code either way.
"""

import io
import json

import pytest
from rich.console import Console

from miri_framework.cli.context import MIRIContext
from miri_framework.cli.output import ErrorCode
from miri_py.core.service import NullProgressSink, ServiceError
from miri_py.core.service_bridge import (
    RichProgressSink,
    emit_service_error,
    progress_sink,
    report_service_error,
)

COMMAND = "check"


def _context(*, json_output: bool = False, quiet: bool = False) -> MIRIContext:
    """A CLI context whose console writes to a buffer.

    Args:
        json_output: Whether `--json` was passed.
        quiet: Whether `--quiet` was passed.

    Returns:
        The context, with a console that records instead of drawing.
    """
    miri_ctx = MIRIContext()
    miri_ctx.console = Console(file=io.StringIO(), width=120, color_system=None)
    miri_ctx.json_output = json_output
    miri_ctx.quiet = quiet
    return miri_ctx


def _console_text(miri_ctx: MIRIContext) -> str:
    """What the context's console has written so far.

    Args:
        miri_ctx: A context built by `_context`.

    Returns:
        The buffered console text.
    """
    buffer = miri_ctx.console.file
    assert isinstance(buffer, io.StringIO)
    return buffer.getvalue()


class TestProgressSink:
    """Progress draws for a person and stays silent for a machine."""

    @pytest.mark.parametrize(("json_output", "quiet"), [(True, False), (False, True)])
    def test_machine_output_and_quiet_draw_nothing(
        self, json_output: bool, quiet: bool
    ) -> None:
        """A JSON or quiet run gets the silent sink.

        Args:
            json_output: Whether `--json` was passed.
            quiet: Whether `--quiet` was passed.
        """
        miri_ctx = _context(json_output=json_output, quiet=quiet)

        with progress_sink(miri_ctx) as sink:
            sink.update(sink.task("scanning", total=2), completed=2)

        assert isinstance(sink, NullProgressSink)
        assert _console_text(miri_ctx) == ""

    def test_a_person_gets_a_rich_display(self) -> None:
        """A plain run draws with Rich."""
        miri_ctx = _context()

        with progress_sink(miri_ctx, transient=False) as sink:
            task = sink.task("scanning", total=2)
            sink.update(task, description="scanned", completed=2)

        assert isinstance(sink, RichProgressSink)
        assert "scanned" in _console_text(miri_ctx)


class TestReportServiceError:
    """A service failure reaches each reader in its own form."""

    def test_json_output_is_the_error_envelope(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Under `--json` the failure is the envelope, with the exit code.

        Args:
            capsys: Captures the machine channel.
        """
        error = ServiceError(
            ErrorCode.INVALID_PACKAGE_PATH, "no wheel at x.whl", exit_code=2
        )

        with pytest.raises(SystemExit) as exited:
            report_service_error(_context(json_output=True), error, COMMAND)

        document = json.loads(capsys.readouterr().out)
        assert document["ok"] is False
        assert document["error"]["code"] == ErrorCode.VALIDATION.value
        assert document["error"]["legacy_code"] == ErrorCode.INVALID_PACKAGE_PATH.value
        assert exited.value.code == 2

    def test_a_person_reads_the_message_and_suggestions(self) -> None:
        """A plain run prints the message and the derived next actions."""
        miri_ctx = _context()
        error = ServiceError(ErrorCode.USAGE_ERROR, "no such option [x]")

        with pytest.raises(SystemExit) as exited:
            report_service_error(miri_ctx, error, COMMAND)

        text = _console_text(miri_ctx)
        assert "no such option [x]" in text
        assert f"miri {COMMAND} --help" in text
        assert exited.value.code == 1


class TestEmitServiceError:
    """A service failure printed whole, every field of it on the wire."""

    def test_every_field_reaches_the_envelope(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Details, suggestions, the legacy code and the exit code all survive.

        Args:
            capsys: Captures the machine channel.
        """
        error = ServiceError(
            ErrorCode.INVALID_PACKAGE_PATH,
            "no wheel at x.whl",
            details={"path": "x.whl"},
            suggestions=["do this"],
            exit_code=2,
            legacy_code=ErrorCode.USAGE_ERROR,
        )

        with pytest.raises(SystemExit) as exited:
            emit_service_error(error, COMMAND)

        assert json.loads(capsys.readouterr().out) == {
            "schema_version": "1",
            "ok": False,
            "error": {
                "code": ErrorCode.VALIDATION.value,
                "legacy_code": ErrorCode.USAGE_ERROR.value,
                "message": "no wheel at x.whl",
                "retryable": False,
                "suggestions": ["do this"],
                "details": {"path": "x.whl"},
            },
        }
        assert exited.value.code == 2

    def test_derived_suggestions_name_the_command(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """With no suggestions of its own, the error's name the command given.

        Args:
            capsys: Captures the machine channel.
        """
        error = ServiceError(ErrorCode.USAGE_ERROR, "no such option")

        with pytest.raises(SystemExit):
            emit_service_error(error, COMMAND)

        suggestions = json.loads(capsys.readouterr().out)["error"]["suggestions"]
        assert suggestions == ErrorCode.USAGE_ERROR.suggestions_for(
            "no such option", COMMAND
        )
