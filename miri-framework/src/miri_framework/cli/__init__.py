"""The CLI kit: what every miri-* command-line tool shares.

The machine-output envelope (CLI Spec section 2.6 - the stamped
schema_version, the closed error-code vocabulary, emit_success and
emit_error), the shared context object, and the flag spellings the
standard names. A product wires its own commands; the kit guarantees the
wire shape cannot drift between them - or between products.
"""

from .context import MIRIContext
from .output import (
    ENVELOPE_FIELD_ERROR,
    ENVELOPE_FIELD_OK,
    ENVELOPE_FIELD_SCHEMA_VERSION,
    EXIT_CONFLICT,
    SCHEMA_VERSION,
    ErrorCode,
    MachineError,
    OutputFormat,
    build_error_envelope,
    build_success_envelope,
    emit_error,
    emit_success,
    expected_version_option,
    guard_expected_version,
    json_output_option,
    resolve_output_format,
)

__all__ = [
    "ENVELOPE_FIELD_ERROR",
    "ENVELOPE_FIELD_OK",
    "ENVELOPE_FIELD_SCHEMA_VERSION",
    "EXIT_CONFLICT",
    "SCHEMA_VERSION",
    "ErrorCode",
    "MIRIContext",
    "MachineError",
    "OutputFormat",
    "build_error_envelope",
    "build_success_envelope",
    "emit_error",
    "emit_success",
    "expected_version_option",
    "guard_expected_version",
    "json_output_option",
    "resolve_output_format",
]
