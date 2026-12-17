"""The diagnostics service: progress per probe, and a raising probe is an error.

`miri doctor` and the MCP server both run `run_diagnostics`. A probe that
raises leaves the report incomplete, so it surfaces as DIAGNOSTICS_FAILED
rather than as an unhealthy machine.
"""

import pytest

from miri_framework.cli.doctor import DiagnosticResult
from miri_framework.cli.output import ErrorCode
from miri_py.features.doctor import service as doctor
from miri_py.service.core import ServiceError


class RecordingSink:
    """A progress sink that keeps every report.

    Attributes:
        totals: The total each task was started with.
        completed: Every `completed` value reported, in order.
        descriptions: Every new description reported, in order.
    """

    def __init__(self) -> None:
        """Start with nothing reported."""
        self.totals: list[float | None] = []
        self.completed: list[float] = []
        self.descriptions: list[str] = []

    def task(self, description: str, total: float | None = None) -> int:
        """Record a started task.

        Args:
            description: What the work is.
            total: How many steps it has.

        Returns:
            The task's handle.
        """
        self.totals.append(total)
        self.descriptions.append(description)
        return len(self.totals)

    def update(
        self,
        task: int,
        *,
        description: str | None = None,
        completed: float | None = None,
    ) -> None:
        """Record a progress report.

        Args:
            task: The task's handle.
            description: A new description, if any.
            completed: Steps done, if reported.
        """
        if description is not None:
            self.descriptions.append(description)
        if completed is not None:
            self.completed.append(completed)


def _quiet_probe(result: DiagnosticResult) -> None:
    """A probe that records nothing.

    Args:
        result: The run it would record into.
    """


def _broken_probe(result: DiagnosticResult) -> None:
    """A probe that raises.

    Args:
        result: The run it would record into.

    Raises:
        RuntimeError: Always.
    """
    raise RuntimeError("probe exploded")


class TestRunDiagnostics:
    """Each probe reports progress; a raising probe stops the run."""

    def test_each_probe_moves_the_progress(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The task's total is the probe count and each probe completes a step.

        Args:
            monkeypatch: Swaps in probes that touch nothing.
        """
        monkeypatch.setattr(doctor, "PROBES", (_quiet_probe, _quiet_probe))
        sink = RecordingSink()

        result = doctor.run_diagnostics(sink)

        assert result.is_healthy is True
        assert sink.totals == [2]
        assert sink.completed == [1, 2]
        assert sink.descriptions[-1] == doctor.PROGRESS_DONE

    def test_a_raising_probe_is_a_diagnostics_failure(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The probe's exception becomes DIAGNOSTICS_FAILED, cause attached.

        Args:
            monkeypatch: Swaps in a probe that raises.
        """
        monkeypatch.setattr(doctor, "PROBES", (_quiet_probe, _broken_probe))

        with pytest.raises(ServiceError) as raised:
            doctor.run_diagnostics()

        assert raised.value.code is ErrorCode.DIAGNOSTICS_FAILED
        assert raised.value.message == "probe exploded"
        assert isinstance(raised.value.__cause__, RuntimeError)

    def test_the_payload_carries_the_result(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """`diagnose` publishes what the run found.

        Args:
            monkeypatch: Swaps in probes that touch nothing.
        """
        monkeypatch.setattr(doctor, "PROBES", (_quiet_probe,))

        payload = doctor.diagnose()

        assert payload.command == "doctor"
        assert payload.is_healthy is True
        assert payload.issues == []
