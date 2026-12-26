"""A finished tool run becomes a result in one place, `from_completed`.

Four wrappers each copied the verdict, the issues and the raw output of
a `subprocess.CompletedProcess` into `ExternalToolResult` by hand. The
copies were not the same: twine names stdout `output` and keeps no
stderr, and pyroma leaves `error` empty. Those keys reach the linter's
published report, so the shapes are pinned here per tool, and the one
constructor that now writes them is tested on its own.
"""

from __future__ import annotations

import importlib
import subprocess
from pathlib import Path
from typing import Final

import pytest

from miri_py.core.json_types import JsonObject
from miri_py.features.analyze.engine.integrations import (
    CheckWheelContentsIntegration,
    ExternalToolResult,
    PyDistCheckIntegration,
    PyromaIntegration,
    TwineCheckIntegration,
)
from miri_py.features.analyze.engine.integrations.protocol import RawOutput

pytestmark = pytest.mark.unit

STDOUT: Final[str] = "a line the tool printed\n"
STDERR: Final[str] = "something went wrong\n"
FAILING_EXIT: Final[int] = 1
MODULE_PREFIX: Final[str] = "miri_py.features.analyze.engine.integrations."
WHEEL: Final[Path] = Path("/nonexistent.whl")
#: pyroma refuses a wheel before it runs, so it is driven with a directory.
SOURCE_DIR: Final[Path] = Path("/nonexistent-dir")


def _completed(returncode: int = FAILING_EXIT) -> subprocess.CompletedProcess[str]:
    """A finished run with something on both streams.

    Args:
        returncode: The exit status.

    Returns:
        The run.
    """
    return subprocess.CompletedProcess(
        args=["tool"], returncode=returncode, stdout=STDOUT, stderr=STDERR
    )


class TestFromCompleted:
    """The constructor on its own."""

    def test_streams_carry_both_and_stderr_as_the_error(self) -> None:
        """The default shape, and the exit status as the verdict."""
        result = ExternalToolResult.from_completed(_completed(), ["one issue"])

        assert result.passed is False
        assert result.issues == ["one issue"]
        assert result.error == STDERR
        assert result.score is None
        assert result.model_extra == {
            "stdout": STDOUT,
            "stderr": STDERR,
            "returncode": FAILING_EXIT,
        }

    def test_a_zero_exit_passes(self) -> None:
        """Exit status zero is a pass when no verdict is given."""
        result = ExternalToolResult.from_completed(_completed(returncode=0), [])

        assert result.passed is True
        assert result.succeeded()

    def test_a_given_verdict_and_score_win_over_the_exit_status(self) -> None:
        """pyroma rates rather than fails, so its verdict is passed in."""
        result = ExternalToolResult.from_completed(
            _completed(),
            [],
            verdict=True,
            score=9,
            raw=RawOutput.STREAMS_WITHOUT_ERROR,
        )

        assert result.passed is True
        assert result.score == 9
        assert result.error == ""
        assert result.model_extra == {
            "stdout": STDOUT,
            "stderr": STDERR,
            "returncode": FAILING_EXIT,
        }

    def test_output_names_stdout_and_drops_stderr(self) -> None:
        """twine's shape: `output`, `error` and the exit status only."""
        result = ExternalToolResult.from_completed(
            _completed(), [], raw=RawOutput.OUTPUT
        )

        assert result.error == STDERR
        assert result.model_extra == {
            "output": STDOUT,
            "returncode": FAILING_EXIT,
        }


#: Each integration, what it runs against, and the raw keys its result
#: has always carried: `error` first, then the extras in order.
SHAPES: Final[list[tuple[type, str, Path, str, JsonObject]]] = [
    (
        CheckWheelContentsIntegration,
        "check_wheel_contents",
        WHEEL,
        STDERR,
        {"stdout": STDOUT, "stderr": STDERR, "returncode": FAILING_EXIT},
    ),
    (
        PyDistCheckIntegration,
        "pydistcheck",
        WHEEL,
        STDERR,
        {"stdout": STDOUT, "stderr": STDERR, "returncode": FAILING_EXIT},
    ),
    (
        PyromaIntegration,
        "pyroma",
        SOURCE_DIR,
        "",
        {"stdout": STDOUT, "stderr": STDERR, "returncode": FAILING_EXIT},
    ),
    (
        TwineCheckIntegration,
        "twine_check",
        WHEEL,
        STDERR,
        {"output": STDOUT, "returncode": FAILING_EXIT},
    ),
]


class TestEachToolKeepsItsShape:
    """The published keys are what each wrapper wrote before."""

    @pytest.mark.parametrize(
        ("integration", "module", "artifact", "error", "extras"), SHAPES
    )
    def test_the_raw_output_keys_are_unchanged(
        self,
        monkeypatch: pytest.MonkeyPatch,
        integration: type,
        module: str,
        artifact: Path,
        error: str,
        extras: JsonObject,
    ) -> None:
        """Drive the wrapper with a finished run and read its result.

        Args:
            monkeypatch: Patches availability and the subprocess call.
            integration: The wrapper class.
            module: Its module, whose `subprocess.run` is patched.
            artifact: What it runs against.
            error: The `error` it has always recorded.
            extras: The raw-output keys it has always published.
        """
        loaded = importlib.import_module(MODULE_PREFIX + module)
        monkeypatch.setattr(integration, "is_available", lambda self: True)

        def _run(*args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
            """Stand in for the tool.

            Args:
                *args: The command, ignored.
                **kwargs: The run options, ignored.

            Returns:
                A failing run with output on both streams.
            """
            return _completed()

        monkeypatch.setattr(loaded.subprocess, "run", _run)

        result = integration().validate(artifact)

        assert isinstance(result, ExternalToolResult)
        assert result.error == error
        assert result.model_extra == extras
        assert list(result.model_dump()) == [
            "passed",
            "available",
            "reason",
            "error",
            "suggestion",
            "issues",
            "score",
            *extras,
        ]
