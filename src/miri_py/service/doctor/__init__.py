"""System diagnostics behind `miri doctor`.

Seven probes look at this machine (the Python environment, the miri
install, dependencies, external tools, configuration, the file system
and import time) and record what they find into one `DiagnosticResult`.
Nothing here prints or writes: the CLI renders the result for a person,
and both fronts publish `DoctorPayload` for a machine.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Final

from miri_framework.cli.doctor import DiagnosticResult, DoctorPayload
from miri_framework.cli.output import ErrorCode

from ..core import NullProgressSink, ProgressSink, ServiceError
from .probes import (
    check_configuration,
    check_dependencies,
    check_external_tools,
    check_file_system,
    check_miri_installation,
    check_performance,
    check_python_environment,
)

# Every probe, in the order the report presents them.
PROBES: Final[tuple[Callable[[DiagnosticResult], None], ...]] = (
    check_python_environment,
    check_miri_installation,
    check_dependencies,
    check_external_tools,
    check_configuration,
    check_file_system,
    check_performance,
)

PROGRESS_RUNNING: Final[str] = "Running diagnostics..."
PROGRESS_DONE: Final[str] = "✅ Diagnostics complete"


def run_diagnostics(progress: ProgressSink | None = None) -> DiagnosticResult:
    """Run every probe against this machine.

    An unhealthy machine is a result, not an error: the result says so.
    A probe that raises is an error, because the report it would have
    contributed to is incomplete.

    Args:
        progress: Where to report each probe as it finishes.

    Returns:
        What the probes found.

    Raises:
        ServiceError: DIAGNOSTICS_FAILED when a probe raises.
    """
    sink = progress or NullProgressSink()
    task = sink.task(PROGRESS_RUNNING, total=len(PROBES))
    result = DiagnosticResult()
    for done, probe in enumerate(PROBES, start=1):
        try:
            probe(result)
        except Exception as error:
            raise ServiceError(ErrorCode.DIAGNOSTICS_FAILED, str(error)) from error
        sink.update(task, completed=done)
    sink.update(task, description=PROGRESS_DONE)
    return result


def doctor_payload(result: DiagnosticResult) -> DoctorPayload:
    """The machine payload for a diagnostics run.

    Args:
        result: What `run_diagnostics` found.

    Returns:
        The payload `miri doctor --json` publishes.
    """
    return DoctorPayload(
        is_healthy=result.is_healthy,
        checks=result.as_document(),
        issues=list(result.issues),
        fixes_applied=list(result.fixes_applied),
        recommendations=list(result.recommendations),
    )


def diagnose(progress: ProgressSink | None = None) -> DoctorPayload:
    """Run the diagnostics and return what `miri doctor --json` publishes.

    Args:
        progress: Where to report each probe as it finishes.

    Returns:
        The diagnostics payload.

    Raises:
        ServiceError: DIAGNOSTICS_FAILED when a probe raises.
    """
    return doctor_payload(run_diagnostics(progress))


__all__ = ["PROBES", "diagnose", "doctor_payload", "run_diagnostics"]
