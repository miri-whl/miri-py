"""Error messages, codes, and status constants."""

from enum import IntEnum
from typing import Final


# Exit Codes
class ExitCode(IntEnum):
    """Standard exit codes."""

    SUCCESS = 0
    GENERAL_ERROR = 1
    INVALID_USAGE = 2
    FILE_NOT_FOUND = 3
    PERMISSION_DENIED = 4
    VALIDATION_FAILED = 5
    GENERATION_FAILED = 6
    BUILD_FAILED = 7
    SCHEMA_ERROR = 8
    CONFIGURATION_ERROR = 9


# Error Messages
ERROR_FILE_NOT_FOUND: Final[str] = "File not found: {path}"
ERROR_INVALID_JSON: Final[str] = "Invalid JSON format in file: {path}"


# The error codes each command can raise, in the names a caller sees on
# the wire: USAGE_ERROR is published as VALIDATION, EXECUTE_NOT_CONFIRMED
# as CONFIRMATION_REQUIRED (ErrorCode.standard_name). `--describe` lists
# them per command (describe-v2's `error_codes`), so an agent learns the
# set without a side table. The table may list a code a command no longer
# raises, and never miss one it does:
# `tests/unit/cli/test_command_error_codes.py` reads each command's
# feature code for the ErrorCode members it uses and fails on a gap.
#: Any command can raise these: a usage error, and a crash.
SHARED_ERROR_CODES: Final[frozenset[str]] = frozenset({"VALIDATION", "INTERNAL_ERROR"})
#: The codes a command raises beyond the shared ones.
COMMAND_ERROR_CODES: Final[dict[str, frozenset[str]]] = {
    "analyze-code": frozenset({"ANALYSIS_FAILED"}),
    "build": frozenset(
        {
            "BUILD_FAILED",
            "CONFLICT",
            "GENERATION_FAILED",
            "VALIDATION_ERROR",
            "VERIFICATION_FAILED",
        }
    ),
    "doctor": frozenset({"DIAGNOSTICS_FAILED"}),
    "generate": frozenset({"CONFLICT", "GENERATION_FAILED"}),
    "init": frozenset({"CONFLICT", "INIT_FAILED"}),
    "score": frozenset({"CONFIRMATION_REQUIRED", "RENDER_FAILED"}),
    "trigger": frozenset({"VALIDATION_ERROR"}),
    "upgrade-metadata": frozenset({"NOT_IMPLEMENTED"}),
    "validate": frozenset({"VALIDATION_ERROR"}),
}
#: What a gated MCP tool adds to its command's codes: the gate's refusal,
#: and the refusal while another gated run is under way (BUSY, published
#: as TRANSIENT). `miri_describe` lists them for each gated tool.
GATED_TOOL_ERROR_CODES: Final[frozenset[str]] = frozenset(
    {"CONFIRMATION_REQUIRED", "TRANSIENT"}
)
