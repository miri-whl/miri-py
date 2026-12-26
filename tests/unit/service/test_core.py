"""The service contract: one failure shape and one progress channel for both fronts.

A service function raises `ServiceError` and the CLI turns it into the
error envelope it has always printed; the MCP server will return the same
document. These tests pin that the two routes cannot drift: the envelope a
`ServiceError` produces is the one `emit_error` prints for the same inputs.
"""

import json

import pytest

from miri_framework.cli.output import (
    SCHEMA_VERSION,
    ErrorCode,
    MachineError,
    build_error_envelope,
    emit_error,
)
from miri_py.core.service import (
    DEFAULT_SERVICE_EXIT_CODE,
    NullProgressSink,
    ProgressSink,
    ServiceError,
)

COMMAND = "score"


class TestServiceError:
    """A raised failure carries everything the error envelope publishes."""

    def test_it_is_an_exception_with_the_message(self) -> None:
        """The message is the exception's text, so a traceback reads well."""
        error = ServiceError(ErrorCode.VALIDATION_ERROR, "the wheel is broken")

        assert str(error) == "the wheel is broken"
        assert error.exit_code == DEFAULT_SERVICE_EXIT_CODE

    def test_derived_suggestions_name_the_command(self) -> None:
        """Without caller suggestions, the code derives them for this command."""
        error = ServiceError(ErrorCode.USAGE_ERROR, "no such option")

        machine = error.machine_error(COMMAND)

        assert machine.suggestions == ErrorCode.USAGE_ERROR.suggestions_for(
            "no such option", COMMAND
        )
        assert any(f"miri {COMMAND}" in line for line in machine.suggestions)

    def test_caller_suggestions_win(self) -> None:
        """Suggestions the service supplies replace the derived ones."""
        error = ServiceError(
            ErrorCode.USAGE_ERROR, "no such option", suggestions=["do this"]
        )

        assert error.machine_error(COMMAND).suggestions == ["do this"]

    def test_retryability_comes_from_the_code(self) -> None:
        """Only a transient code is reported as retryable."""
        transient = ServiceError(ErrorCode.UPDATE_CHECK_UNAVAILABLE, "offline")
        permanent = ServiceError(ErrorCode.VALIDATION_ERROR, "bad")

        assert transient.machine_error().retryable is True
        assert permanent.machine_error().retryable is False

    def test_details_reach_the_error_object(self) -> None:
        """Structured details survive into the published error."""
        error = ServiceError(
            ErrorCode.VALIDATION_ERROR, "bad", details={"path": "x.whl"}
        )

        assert error.machine_error().to_wire()["details"] == {"path": "x.whl"}


class TestErrorEnvelope:
    """The envelope a service failure becomes is the one the CLI prints."""

    def test_the_envelope_has_the_stamped_shape(self) -> None:
        """The document carries the schema stamp, ok false and the error."""
        machine = MachineError(code=ErrorCode.CONFLICT, message="stale")

        envelope = build_error_envelope(machine)

        assert envelope == {
            "schema_version": SCHEMA_VERSION,
            "ok": False,
            "error": machine.to_wire(),
        }

    def test_a_service_error_matches_what_emit_error_prints(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Both routes publish the same document for the same failure.

        Args:
            capsys: Captures what `emit_error` prints.
        """
        error = ServiceError(
            ErrorCode.INVALID_PACKAGE_PATH,
            "no wheel at x.whl",
            details={"path": "x.whl"},
            exit_code=2,
        )

        with pytest.raises(SystemExit) as exited:
            emit_error(
                MachineError.for_code(
                    ErrorCode.INVALID_PACKAGE_PATH,
                    "no wheel at x.whl",
                    details={"path": "x.whl"},
                    command=COMMAND,
                ),
                exit_code=2,
            )

        printed = json.loads(capsys.readouterr().out)
        assert printed == build_error_envelope(error.machine_error(COMMAND))
        assert exited.value.code == 2


class TestMachineErrorForCode:
    """The one place an error object's retryability and suggestions are derived."""

    def test_the_code_decides_retryability_and_suggestions(self) -> None:
        """Without caller suggestions, both come from the code."""
        machine = MachineError.for_code(
            ErrorCode.USAGE_ERROR, "no such option", command=COMMAND
        )

        assert machine.retryable is ErrorCode.USAGE_ERROR.is_retryable()
        assert machine.suggestions == ErrorCode.USAGE_ERROR.suggestions_for(
            "no such option", COMMAND
        )

    def test_caller_suggestions_and_legacy_code_are_kept(self) -> None:
        """What the caller supplies replaces what would be derived."""
        machine = MachineError.for_code(
            ErrorCode.INVALID_PACKAGE_PATH,
            "no wheel",
            suggestions=["do this"],
            legacy_code=ErrorCode.USAGE_ERROR,
        )

        assert machine.suggestions == ["do this"]
        assert machine.legacy_code is ErrorCode.USAGE_ERROR

    def test_empty_details_publish_no_details_key(self) -> None:
        """An empty map reads as no details, as the envelope always has."""
        machine = MachineError.for_code(ErrorCode.CONFLICT, "stale", details={})

        assert "details" not in machine.to_wire()


class TestNullProgressSink:
    """The silent sink satisfies the protocol and records nothing."""

    def test_it_is_a_progress_sink(self) -> None:
        """A service function can take it wherever a sink is expected."""
        sink: ProgressSink = NullProgressSink()

        first = sink.task("scanning", total=3)
        sink.update(first, completed=1, description="still scanning")

        assert sink.task("again") != first
