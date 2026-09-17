"""Shim - the machine-output envelope kit crossed to the framework.

Existing dotted paths keep working; new code imports from
miri_framework.cli.output directly.
"""

from miri_framework.cli.output import (  # noqa: F401
    ENVELOPE_FIELD_ERROR,
    ENVELOPE_FIELD_OK,
    ENVELOPE_FIELD_SCHEMA_VERSION,
    EXIT_CONFLICT,
    SCHEMA_VERSION,
    ErrorCode,
    MachineError,
    OutputFormat,
    build_success_envelope,
    emit_error,
    emit_success,
    expected_version_option,
    guard_expected_version,
    json_output_option,
    resolve_output_format,
)
