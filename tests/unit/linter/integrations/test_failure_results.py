"""Every integration reports a timeout and a launch failure the same way.

Four wrappers each built these two results by hand — same fields, same
sentences — and each named its own timeout constant, three names across
four files (`TOOL_TIMEOUT_SECONDS`, `CHECK_TIMEOUT_SECONDS`,
`DEFAULT_TOOL_TIMEOUT`). The *values* legitimately differ per tool and
still do; the caller passes its own. What was duplicated was the
sentence, and a sentence written four times is four chances for three
of them to stop matching.

`ExternalToolResult.timed_out` and `.execution_failed` are now the only
places either is spelled. pyroma attaches its own `score` on top, which
is what `ExternalToolResult`'s `extra="allow"` exists for — its
docstring names "pyroma's score" specifically.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from miri_py.features.analyze.engine.integrations import (
    CheckWheelContentsIntegration,
    ExternalToolResult,
    PyDistCheckIntegration,
    PyromaIntegration,
    TwineCheckIntegration,
)
from miri_py.features.analyze.engine.integrations.protocol import REASON_TIMED_OUT

pytestmark = pytest.mark.unit

# pyroma refuses a `.whl` before it ever reaches subprocess — it only
# takes source distributions — so driving it with a wheel exercises the
# refusal path and says nothing about the failure path. Each entry
# carries the artifact its tool will actually try to run against.
WHEEL = Path("/nonexistent.whl")
SOURCE_DIR = Path("/nonexistent-dir")

INTEGRATIONS = [
    (
        "pydistcheck",
        PyDistCheckIntegration,
        "miri_py.features.analyze.engine.integrations.pydistcheck",
        WHEEL,
    ),
    (
        "pyroma",
        PyromaIntegration,
        "miri_py.features.analyze.engine.integrations.pyroma",
        SOURCE_DIR,
    ),
    (
        "check_wheel_contents",
        CheckWheelContentsIntegration,
        "miri_py.features.analyze.engine.integrations.check_wheel_contents",
        WHEEL,
    ),
    (
        "twine_check",
        TwineCheckIntegration,
        "miri_py.features.analyze.engine.integrations.twine_check",
        WHEEL,
    ),
]


def _run_with(
    monkeypatch: pytest.MonkeyPatch,
    integration: type,
    module: str,
    artifact: Path,
    raises: BaseException,
) -> ExternalToolResult:
    """Drive one wrapper's failure path.

    The wrappers short-circuit on availability before reaching
    subprocess, so that has to be patched too — without it this
    exercises the not-installed path and measures nothing.
    """
    import importlib

    loaded = importlib.import_module(module)
    monkeypatch.setattr(integration, "is_available", lambda self: True)

    def _raise(*args: object, **kwargs: object) -> None:
        raise raises

    monkeypatch.setattr(loaded.subprocess, "run", _raise)
    return integration().validate(artifact)


class TestEveryIntegrationAgrees:
    """One sentence each, from one place."""

    @pytest.mark.parametrize(
        ("name", "integration", "module", "artifact"), INTEGRATIONS
    )
    def test_a_timeout_reports_the_shared_reason(
        self,
        monkeypatch: pytest.MonkeyPatch,
        name: str,
        integration: type,
        module: str,
        artifact: Path,
    ) -> None:
        """All four say the same thing, because one place says it.

        No verdict, not a rejection: this pinned `passed is False`,
        which scored a tool that ran out of time as one that failed
        the wheel.
        """
        result = _run_with(
            monkeypatch,
            integration,
            module,
            artifact,
            subprocess.TimeoutExpired(cmd="x", timeout=1),
        )
        assert result.passed is None
        assert result.available is True
        assert not result.ran()
        assert result.reason == REASON_TIMED_OUT
        assert result.error == REASON_TIMED_OUT
        assert len(result.issues) == 1
        assert result.issues[0].startswith("Validation timed out after ")

    @pytest.mark.parametrize(
        ("name", "integration", "module", "artifact"), INTEGRATIONS
    )
    def test_a_launch_failure_reports_the_shared_reason(
        self,
        monkeypatch: pytest.MonkeyPatch,
        name: str,
        integration: type,
        module: str,
        artifact: Path,
    ) -> None:
        """The other half of the same duplication, also with no verdict."""
        result = _run_with(monkeypatch, integration, module, artifact, OSError("boom"))
        assert result.passed is None
        assert not result.ran()
        assert result.reason == "boom"
        assert result.error == "boom"
        assert result.issues == ["Tool execution failed: boom"]

    def test_each_tool_keeps_its_own_timeout_value(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The message is shared; the number is not.

        pydistcheck and twine allow 60 seconds, pyroma and
        check-wheel-contents 30. Collapsing the sentence must not
        collapse the limits.
        """
        seconds = {}
        for name, integration, module, artifact in INTEGRATIONS:
            result = _run_with(
                monkeypatch,
                integration,
                module,
                artifact,
                subprocess.TimeoutExpired(cmd="x", timeout=1),
            )
            seconds[name] = result.issues[0].split()[-2]
        assert seconds == {
            "pydistcheck": "60",
            "pyroma": "30",
            "check_wheel_contents": "30",
            "twine_check": "60",
        }

    def test_a_pyroma_that_never_ran_gave_no_rating(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """No rating, rather than a rating of 0 it never gave.

        This test used to pin `score == 0` here: the shared factory's
        result was copied with a score attached, and 0 was the default.
        A package pyroma never looked at was published as rated 0/10.
        """
        result = _run_with(
            monkeypatch,
            PyromaIntegration,
            "miri_py.features.analyze.engine.integrations.pyroma",
            SOURCE_DIR,
            OSError("boom"),
        )
        assert result.score is None
        assert not result.ran()
