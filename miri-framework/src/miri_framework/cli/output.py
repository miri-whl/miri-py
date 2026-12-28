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
from typing import Final, NoReturn, ParamSpec, TypeVar

import click
from pydantic import BaseModel, ConfigDict, Field, JsonValue, field_validator

from ..json_types import JsonObject

#: A decorated command's own parameters and result, kept by the decorators.
_P = ParamSpec("_P")
_R = TypeVar("_R")

# Wire-schema version stamped on every CLI JSON payload (MIRI-CLI-010).
# Versioned independently of the release: bump only on breaking payload
# changes, never in lockstep with the package version.
#
# An INTEGER string, not "1.0". The ecosystem pins this as `^[0-9]+$`:
# a dotted spelling invites consumers to compare it as a semver-ish
# range when the only conformant read is exact equality, and two
# implementations had already diverged ("1.0" here vs "1" elsewhere)
# while both satisfied a bare `type: string`.
SCHEMA_VERSION: Final[str] = "1"

ENVELOPE_FIELD_SCHEMA_VERSION: Final[str] = "schema_version"
ENVELOPE_FIELD_OK: Final[str] = "ok"
ENVELOPE_FIELD_ERROR: Final[str] = "error"
ERROR_FIELD_CODE: Final[str] = "code"
ERROR_FIELD_LEGACY_CODE: Final[str] = "legacy_code"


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
    HTML = "html"

    def is_machine(self) -> bool:
        """Whether stdout must carry only the payload in this format.

        Returns:
            True for machine-parseable formats (JSON/CSV), where Rich
            prose, banners, and spinners are forbidden on stdout.
        """
        return self in (OutputFormat.JSON, OutputFormat.CSV)


class ErrorCode(StrEnum):
    """Closed set of machine error codes (MIRI-CLI-013).

    Codes are added, never repurposed; the human-facing `message` may
    change freely, the `code` may not. Documented in the README
    error-code table.

    The standard's error envelope (`standards/error-envelope.md` §4) names
    five codes every artifact raises where their meaning applies. Six of
    miri's older codes covered those situations under other names, so
    they are renamed on the wire through `RENAMED_TO_STANDARD`: a member
    here still says what happened inside miri, and `standard_name` says
    what a caller sees. The old name rides along as `legacy_code` for one
    minor release (§7).
    """

    #: The standard's codes (error-envelope.md §4). `AUTH` is absent: no
    #: miri surface takes credentials, so nothing could raise it.
    TRANSIENT = "TRANSIENT"
    VALIDATION = "VALIDATION"
    FLAG_REMOVED = "FLAG_REMOVED"
    USAGE_ERROR = "USAGE_ERROR"
    SURFACE_REMOVED = "SURFACE_REMOVED"
    INVALID_PACKAGE_PATH = "INVALID_PACKAGE_PATH"
    VALIDATION_ERROR = "VALIDATION_ERROR"
    INIT_FAILED = "INIT_FAILED"
    DIAGNOSTICS_FAILED = "DIAGNOSTICS_FAILED"
    RENDER_FAILED = "RENDER_FAILED"
    UPDATE_CHECK_UNAVAILABLE = "UPDATE_CHECK_UNAVAILABLE"
    EXECUTE_NOT_CONFIRMED = "EXECUTE_NOT_CONFIRMED"
    CONFLICT = "CONFLICT"
    ANALYSIS_FAILED = "ANALYSIS_FAILED"
    GENERATION_FAILED = "GENERATION_FAILED"
    BUILD_FAILED = "BUILD_FAILED"
    VERIFICATION_FAILED = "VERIFICATION_FAILED"
    NOT_IMPLEMENTED = "NOT_IMPLEMENTED"
    INTERNAL_ERROR = "INTERNAL_ERROR"
    #: A destructive action was called without the confirmation its
    #: contract requires: an MCP tool without a good token from its plan
    #: tool. A standard code (§4), which covers the CLI's missing `--yes`
    #: as well, so EXECUTE_NOT_CONFIRMED is renamed to it.
    CONFIRMATION_REQUIRED = "CONFIRMATION_REQUIRED"
    #: A gated MCP tool was called while another gated run was under way.
    #: Added in 0.12.0. Retryable: the same call, token and all, succeeds
    #: once that run ends, since the refusal comes before the token is read.
    BUSY = "BUSY"

    def standard_name(self) -> "ErrorCode":
        """The code a caller sees on the wire.

        Returns:
            The standard code this one was renamed to, or itself when it
            is a standard code already or a situation none of the five
            covers (a tool's own code, §5).
        """
        return RENAMED_TO_STANDARD.get(self, self)

    def is_retryable(self) -> bool:
        """Whether the identical invocation may later succeed.

        MIRI-CLI-014 exists so a transient failure (a network fetch that
        did not answer) is machine-distinguishable from a permanent one
        (a bad flag, a missing file). Only `TRANSIENT` is retryable, and
        the codes renamed to it (§3); everything else needs the caller to
        change something.

        Returns:
            True for transient failures only.
        """
        return self.standard_name() is ErrorCode.TRANSIENT

    def suggestions_for(self, message: str, command: str = "") -> list[str]:
        """Next actions derived from THIS failure, not boilerplate.

        MIRI-CLI-014 fires on suggestions that are "static boilerplate not
        derived from the failing context", so every branch here reads the
        actual code, message, or command.

        Args:
            message: The failure's human-facing message.
            command: The invoked command, when known.

        Returns:
            Ordered, concrete next actions; empty when nothing honest can
            be suggested.
        """
        scope = f"miri {command}".strip() or "miri"
        if self is ErrorCode.VALIDATION:
            # The message already says which value was wrong; repeating it
            # would be the padding MIRI-CLI-014 fires on.
            return [f"run `{scope} --help` for the accepted options and values"]
        if self is ErrorCode.USAGE_ERROR:
            return [f"run `{scope} --help` for the accepted options and arguments"]
        if self is ErrorCode.SURFACE_REMOVED:
            # Suggestions are supplied by the caller from the removal
            # record; a generic line here would be the boilerplate
            # MIRI-CLI-014 fires on.
            return []
        if self is ErrorCode.INVALID_PACKAGE_PATH:
            return [
                "pass the path to an existing .whl file",
                "build one first with `miri build`, then score `dist/*.whl`",
            ]
        if self is ErrorCode.EXECUTE_NOT_CONFIRMED:
            return [
                "re-run with `--yes` to consent explicitly, or set MIRI_EXECUTE=1",
                "run untrusted wheels in a disposable container",
            ]
        if self is ErrorCode.UPDATE_CHECK_UNAVAILABLE:
            return [
                "retry when the network is available — this failure is transient",
                "the release manifest could not be reached; nothing is wrong "
                "with the installed package",
            ]
        if self is ErrorCode.RENDER_FAILED:
            return [
                "install Chrome, Chromium, or Edge (or set MIRI_CHROME) for "
                "PDF rendering",
                "use `--format json` to get the same data without a browser",
            ]
        if self is ErrorCode.VALIDATION_ERROR:
            return [f"address the reported problem: {message}"]
        if self is ErrorCode.CONFLICT:
            # The message already names both versions; repeating it here
            # would be the padding MIRI-CLI-014 fires on. What a caller
            # needs is the two ways forward.
            return [
                "re-read the current state and retry with the version it reports",
                "or drop --expected-version to write unconditionally",
            ]
        if self is ErrorCode.ANALYSIS_FAILED:
            return [
                f"the analysis did not complete: {message}",
                "run `miri doctor` to see which external tools are installed",
            ]
        if self is ErrorCode.GENERATION_FAILED:
            # NOT "written before the failure". Generation does not stop
            # at one: each document is attempted, a failure is recorded,
            # and the rest are still written. A caller told otherwise
            # believes the tree is partially written up to a point when
            # it is partially written throughout, and the envelope's
            # `written` and `failed` lists say which is which
            # (miri-py #29).
            return [
                f"generation did not complete: {message}",
                "every document was attempted; see `written` and `failed` "
                "for what is on disk",
                "or re-run with `--dry-run` to see the plan without writing",
            ]
        if self is ErrorCode.BUILD_FAILED:
            return [
                f"the build did not produce an artifact: {message}",
                "re-run with `--dry-run` to see what would be built",
            ]
        if self is ErrorCode.VERIFICATION_FAILED:
            # Distinct from BUILD_FAILED because the build SUCCEEDED:
            # the wheel is on disk by documented contract, and only the
            # gate said no. The fix for miri-py #49 reported this case
            # as BUILD_FAILED, so the envelope told a producer with a
            # 6.3 MB wheel beside it that no artifact was produced.
            # MIRI-CLI-013 asks that codes be added rather than
            # repurposed, and this is why: one code cannot carry two
            # conditions whose remedies are opposite.
            return [
                f"the artifact was built but did not pass the gate: {message}",
                "the wheel was still written, so `miri score` on it reports "
                "the fix for each failure",
                "see `must_failures` for the checks that did not pass",
            ]
        if self is ErrorCode.NOT_IMPLEMENTED:
            return [f"`{scope}` is not implemented in this release"]
        if self is ErrorCode.CONFIRMATION_REQUIRED:
            # The message names the plan tool and why this token failed;
            # what a caller also needs is the order of the two calls.
            return [
                "call the plan tool the message names, with the same arguments",
                "show the person its plan, and pass its `confirm` token only "
                "once they agree",
            ]
        if self is ErrorCode.BUSY:
            # The message names the run under way. The token is not spent,
            # but the retry still checks it, and a run that wrote into the
            # project (a build does) changes what it confirmed.
            return [
                f"follow the run the message names with run_status, or stop "
                f"it with cancel_run: {message}",
                "then call again with the same arguments and token; the "
                "token was not used",
                "if the retry is refused with CONFIRMATION_REQUIRED, that run "
                "changed what the token confirmed: plan again",
            ]
        return []


#: miri's codes for situations the standard's five cover, and the standard
#: code each is published as (error-envelope.md §4 and §7). `VALIDATION_ERROR`
#: is not here: miri raises it where a project fails its gate or the
#: validator itself fails, neither of which is bad input, so it stays a
#: tool code (§5). Where it did mean bad input, the site raises `VALIDATION`
#: with `legacy_code` instead.
RENAMED_TO_STANDARD: Final[dict[ErrorCode, ErrorCode]] = {
    ErrorCode.USAGE_ERROR: ErrorCode.VALIDATION,
    ErrorCode.INVALID_PACKAGE_PATH: ErrorCode.VALIDATION,
    ErrorCode.BUSY: ErrorCode.TRANSIENT,
    ErrorCode.UPDATE_CHECK_UNAVAILABLE: ErrorCode.TRANSIENT,
    ErrorCode.SURFACE_REMOVED: ErrorCode.FLAG_REMOVED,
    ErrorCode.EXECUTE_NOT_CONFIRMED: ErrorCode.CONFIRMATION_REQUIRED,
}


class MachineError(BaseModel):
    """The `error` object of a failure envelope (MIRI-CLI-013).

    Attributes:
        code: What happened, in miri's own terms; published under its
            standard name (`ErrorCode.standard_name`).
        legacy_code: The name a caller knew this failure by before the
            rename, when `code` alone cannot say it; None to derive it.
        message: The human-facing explanation.
        retryable: Whether the identical call may later succeed.
        suggestions: Next actions derived from this failure.
        details: Structured context, or None when there is none.
    """

    model_config = ConfigDict(frozen=True)

    code: ErrorCode = Field(default=ErrorCode.INTERNAL_ERROR)
    legacy_code: ErrorCode | None = Field(default=None)
    message: str = Field(default="")
    retryable: bool = Field(default=False)
    suggestions: list[str] = Field(default_factory=list)
    # `None` rather than `{}` when there is nothing to add: the key is
    # absent from the envelope unless an error actually carries detail,
    # and `exclude_none` is what expresses that. An empty dict here
    # would publish `"details": {}`, which says something different.
    details: JsonObject | None = Field(default=None)

    @field_validator("details", mode="before")
    @classmethod
    def _empty_details_are_no_details(cls, value: JsonValue) -> JsonValue:
        """An empty detail map is the same as none.

        The `if self.details:` this replaces tested truthiness, so `{}`
        never reached the wire. `exclude_none` alone would publish
        `"details": {}`, which tells a consumer an error carried detail
        and then hands it nothing.

        Args:
            value: The raw details value.

        Returns:
            The value, with an empty mapping read as absent.
        """
        return None if value == {} else value

    @classmethod
    def for_code(
        cls,
        code: ErrorCode,
        message: str,
        *,
        details: JsonObject | None = None,
        suggestions: list[str] | None = None,
        command: str = "",
        legacy_code: ErrorCode | None = None,
    ) -> "MachineError":
        """The error object for a failure, with what the code implies filled in.

        Retryability comes from the code, and so do the suggestions unless
        the caller supplies better ones. This is the one place both are
        derived, so the CLI's envelope and a service failure's cannot
        disagree about them.

        Args:
            code: The stable machine error code.
            message: Human-facing explanation; free to change between releases.
            details: Optional structured context for the error.
            suggestions: Caller-supplied next actions; when omitted they are
                derived from the code and message.
            command: The invoked command, used to make derived suggestions
                name the real surface.
            legacy_code: The name a caller knew this failure by, when the
                code alone cannot say it (§7).

        Returns:
            The `error` object of the failure envelope.
        """
        return cls(
            code=code,
            legacy_code=legacy_code,
            message=message,
            retryable=code.is_retryable(),
            suggestions=(
                suggestions
                if suggestions is not None
                else code.suggestions_for(message, command)
            ),
            details=details,
        )

    def to_wire(self) -> JsonObject:
        """Serialize for the wire, omitting empty details.

        Restated all four required keys as strings after the model had
        already declared them, then poked the fifth back in — so which
        keys the envelope carries was written twice, and a renamed field
        would have gone on publishing under its old name.

        The code goes out under its standard name, with the name a caller
        knew it by as `legacy_code` whenever the two differ (§7).

        Returns:
            The JSON-ready error object: code, legacy_code when renamed,
            message, retryable, and suggestions (MIRI-CLI-013/014), plus
            details when the error carries any.
        """
        published = self.code.standard_name()
        legacy = self.legacy_code or (self.code if published is not self.code else None)
        wire: JsonObject = {ERROR_FIELD_CODE: published.value}
        if legacy is not None:
            wire[ERROR_FIELD_LEGACY_CODE] = legacy.value
        wire.update(
            self.model_dump(
                mode="json",
                exclude_none=True,
                exclude={ERROR_FIELD_CODE, ERROR_FIELD_LEGACY_CODE},
            )
        )
        return wire


def json_output_option(command: Callable[_P, _R]) -> Callable[_P, _R]:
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


def resolve_output_format(requested: str, json_flag: bool) -> OutputFormat:
    """Settle which format a command renders in.

    Two flags can select machine output — the shared `--json` and, on the
    commands that grew one first, `--format json`. `--json` is the
    spelling MIRI-CLI-009 names and the one every command accepts;
    `--format json` remains as a redundant alias on the three commands
    that had it, which is why resolution happens in one place rather than
    being re-derived per command.

    Args:
        requested: The `--format` value as given.
        json_flag: Whether the shared `--json` flag was passed.

    Returns:
        The format to render in. `--json` wins when both are given: it is
        the spelling the standard names, so it is the one a caller
        passing both most likely means.
    """
    if json_flag:
        return OutputFormat.JSON
    return OutputFormat(requested)


# Exit status for a lost optimistic lock. Distinct from 1 (the command
# ran and the answer was "no") because a conflict means the command did
# NOT run: the caller re-reads and retries, which is a different action
# from fixing a failure (MIRI-CLI-042).
EXIT_CONFLICT: Final[int] = 3


def expected_version_option(command: Callable[_P, _R]) -> Callable[_P, _R]:
    """Attach the shared optimistic-lock flag to a mutating command.

    Args:
        command: The click command being decorated.

    Returns:
        The command with `--expected-version` attached.
    """
    return click.option(
        "--expected-version",
        default="",
        help=(
            "Optimistic lock: proceed only if the metadata on disk was "
            "generated for this version. Refuses with a CONFLICT error "
            "otherwise, so a concurrent regeneration is not silently "
            "overwritten."
        ),
    )(command)


def guard_expected_version(
    expected: str, actual: str, command: str, target: str
) -> None:
    """Refuse to write when someone else moved the state first.

    The guard is deliberately opt-in and silent when unused: a caller who
    passes nothing gets the unconditional behaviour they had before. A
    caller who passes a version is asserting what they believe they are
    updating from, and that assertion is checked rather than assumed.

    A first run — nothing on disk to conflict with — is never a conflict.

    Args:
        expected: The version the caller asserted, empty when unused.
        actual: The version the state on disk records.
        command: The invoked command, for the error payload.
        target: What is being written, for the message.

    Raises:
        SystemExit: With EXIT_CONFLICT when the assertion does not hold.
    """
    if not expected or not actual or expected == actual:
        return
    emit_error(
        MachineError.for_code(
            ErrorCode.CONFLICT,
            (
                f"{target} records version {actual}, not the {expected} you "
                "expected — it changed since you last read it, and nothing "
                "was written"
            ),
            command=command,
        ),
        exit_code=EXIT_CONFLICT,
    )


def build_success_envelope(payload: BaseModel) -> JsonObject:
    """Wrap a command payload in the stamped success envelope.

    Args:
        payload: The command-specific payload model.

    Returns:
        The JSON-ready document: schema_version + ok + payload fields.
    """
    document: JsonObject = {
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


def build_error_envelope(error: MachineError) -> JsonObject:
    """Wrap an error object in the failure envelope without printing it.

    The CLI prints this document and exits; the MCP server returns the
    same document as a tool result, so both fronts publish one shape
    (MIRI-CLI-013).

    Args:
        error: The `error` object to publish.

    Returns:
        The failure envelope: the schema_version stamp, `ok: false` and
        the error object.
    """
    return {
        ENVELOPE_FIELD_SCHEMA_VERSION: SCHEMA_VERSION,
        ENVELOPE_FIELD_OK: False,
        ENVELOPE_FIELD_ERROR: error.to_wire(),
    }


def emit_error(error: MachineError, exit_code: int = 1) -> NoReturn:
    """Print a failure envelope on the machine channel and exit.

    Shape per MIRI-CLI-013/014: {"ok": false, "error": {"code", "message",
    "retryable", "suggestions"}} with the top-level schema_version stamp.
    It takes the error object whole, so a caller holding one passes it
    rather than its fields; `MachineError.for_code` builds one from a code
    and a message.

    Args:
        error: The `error` object to publish.
        exit_code: Process exit code to terminate with.

    Returns:
        Never returns; the process exits.
    """
    document = build_error_envelope(error)
    click.echo(json.dumps(document, indent=2, ensure_ascii=False, default=str))
    sys.exit(exit_code)
