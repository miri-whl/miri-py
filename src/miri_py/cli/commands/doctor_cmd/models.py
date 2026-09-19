"""Shim - the doctor record models crossed to the framework.

Existing dotted paths keep working; new code imports from
miri_framework.cli.doctor directly.
"""

from miri_framework.cli.doctor import (  # noqa: F401
    CheckStatus,
    DiagnosticCheck,
    DiagnosticResult,
    DoctorPayload,
    Section,
)
