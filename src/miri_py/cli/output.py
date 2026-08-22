"""Shared machine-output envelope for the MIRI CLI.

Every JSON payload the CLI emits leaves through this module so the
`schema_version` stamp (MIRI-CLI-010), the `--json` flag spelling
(MIRI-CLI-008/009), and the error-envelope shape (MIRI-CLI-013) cannot
drift between commands.
"""

import json
import sys
from collections.abc import Callable
from enum import StrEnum
from typing import Any, Final, NoReturn

import click
from pydantic import BaseModel, ConfigDict, Field

# Wire-schema version stamped on every CLI JSON payload (MIRI-CLI-010).
# Versioned independently of the release: bump only on breaking payload
# changes, never in lockstep with the package version.
SCHEMA_VERSION: Final[str] = "1.0"

ENVELOPE_FIELD_SCHEMA_VERSION: Final[str] = "schema_version"
ENVELOPE_FIELD_OK: Final[str] = "ok"
ENVELOPE_FIELD_ERROR: Final[str] = "error"


class OutputFormat(StrEnum):
    """Output formats a CLI command can render.

    The values double as the `--format` choice strings; the shared `--json`
    flag (MIRI-CLI-009) is an alias for JSON.
    """

    RICH = "rich"
    TEXT = "text"
    JSON = "json"
    CSV = "csv"
    PDF = "pdf"

    def is_machine(self) -> bool:
        """Whether stdout must carry only the payload in this format.

        Returns:
            True for machine-parseable formats (JSON/CSV), where Rich
            prose, banners, and spinners are forbidden on stdout.
        """
        return self in (OutputFormat.JSON, OutputFormat.CSV)


class ErrorCode(StrEnum):
    """Closed set of machine error codes (MIRI-CLI-013).

    Codes are added, never repurposed or renamed; the human-facing
    `message` may change freely, the `code` may not. Documented in the
    README error-code table.
    """

    USAGE_ERROR = "USAGE_ERROR"
    INVALID_PACKAGE_PATH = "INVALID_PACKAGE_PATH"
    VALIDATION_ERROR = "VALIDATION_ERROR"
    INIT_FAILED = "INIT_FAILED"
    DIAGNOSTICS_FAILED = "DIAGNOSTICS_FAILED"
    RENDER_FAILED = "RENDER_FAILED"
    UPDATE_CHECK_UNAVAILABLE = "UPDATE_CHECK_UNAVAILABLE"
    EXECUTE_NOT_CONFIRMED = "EXECUTE_NOT_CONFIRMED"
    NOT_IMPLEMENTED = "NOT_IMPLEMENTED"
    INTERNAL_ERROR = "INTERNAL_ERROR"


class MachineError(BaseModel):
    """The `error` object of a failure envelope (MIRI-CLI-013)."""

    model_config = ConfigDict(frozen=True)

    code: ErrorCode = Field(default=ErrorCode.INTERNAL_ERROR)
    message: str = Field(default="")
    details: dict[str, Any] = Field(default_factory=dict)

    def to_wire(self) -> dict[str, Any]:
        """Serialize for the wire, omitting empty details.

        Returns:
            The JSON-ready error object.
        """
        wire: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.details:
            wire["details"] = self.details
        return wire


def json_output_option(command: Callable) -> Callable:
    """Attach the standard `--json` output flag to a command (MIRI-CLI-009).

    The flag stores itself on the shared CLI context instead of adding a
    parameter, so commands read `ctx.obj.json_output` and the spelling stays
    identical everywhere — including `miri --json <command>` at the root.

    Args:
        command: The click command (or function) being decorated.

    Returns:
        The command with the `--json` option attached.
    """

    def _record(ctx: click.Context, param: click.Parameter, value: bool) -> bool:
        """Record the flag on the shared CLI context.

        Args:
            ctx: The click context carrying the shared MIRIContext.
            param: The option being processed (unused).
            value: Whether `--json` was passed.

        Returns:
            The unchanged flag value.
        """
        if value and ctx.obj is not None:
            ctx.obj.json_output = True
        return value

    return click.option(
        "--json",
        "json_output",
        is_flag=True,
        default=False,
        expose_value=False,
        is_eager=True,
        callback=_record,
        help="Emit machine-readable JSON on stdout.",
    )(command)


def build_success_envelope(payload: BaseModel) -> dict[str, Any]:
    """Wrap a command payload in the stamped success envelope.

    Args:
        payload: The command-specific payload model.

    Returns:
        The JSON-ready document: schema_version + ok + payload fields.
    """
    document: dict[str, Any] = {
        ENVELOPE_FIELD_SCHEMA_VERSION: SCHEMA_VERSION,
        ENVELOPE_FIELD_OK: True,
    }
    document.update(payload.model_dump(mode="json"))
    return document


def emit_success(payload: BaseModel) -> None:
    """Print a success payload on the machine channel (stdout).

    Args:
        payload: The command-specific payload model.
    """
    document = build_success_envelope(payload)
    click.echo(json.dumps(document, indent=2, ensure_ascii=False))


def emit_error(
    code: ErrorCode,
    message: str,
    exit_code: int = 1,
    details: dict[str, Any] | None = None,
) -> NoReturn:
    """Print a failure envelope on the machine channel and exit.

    Shape per MIRI-CLI-013: {"ok": false, "error": {"code", "message"}} with
    the top-level schema_version stamp.

    Args:
        code: The stable machine error code.
        message: Human-facing explanation; free to change between releases.
        exit_code: Process exit code to terminate with.
        details: Optional structured context for the error.

    Returns:
        Never returns; the process exits.
    """
    error = MachineError(code=code, message=message, details=details or {})
    document = {
        ENVELOPE_FIELD_SCHEMA_VERSION: SCHEMA_VERSION,
        ENVELOPE_FIELD_OK: False,
        ENVELOPE_FIELD_ERROR: error.to_wire(),
    }
    click.echo(json.dumps(document, indent=2, ensure_ascii=False, default=str))
    sys.exit(exit_code)
