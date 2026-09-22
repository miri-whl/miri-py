"""Integration tests for the Claude Code plugin bindings.

The binding these replace looked healthy and delivered nothing. It sent
every event in the `after` phase, and Agent Integration Contract §3.1
fixes one phase per event kind — so `dependency.version_change` was
rejected as malformed on every single firing. Nothing surfaced, because
a binding swallows its own failures by design: the silence that means
"no finding" and the silence that means "this binding is broken" look
exactly alike from outside.

These tests are the thing that tells them apart. The phase table is
checked against what `miri trigger` actually accepts, in both
directions, so a wrong phase fails here instead of failing invisibly in
a user's editor.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Final

import pytest

#: The plugin ships outside the package, so it is loaded by path.
_BINDING_PATH: Final[Path] = (
    Path(__file__).resolve().parents[2] / "plugins" / "miri" / "hooks" / "_binding.py"
)
#: A package known to carry findings for every kind under test.
_SUBJECT: Final[str] = "greet_adversarial"
_MALFORMED: Final[str] = "malformed"
_TIMEOUT: Final[int] = 60


def _load_binding() -> ModuleType:
    """Import the plugin's shared module from its shipped location.

    Returns:
        The loaded module.
    """
    spec = importlib.util.spec_from_file_location("_miri_binding", _BINDING_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _trigger(kind: str, phase: str) -> dict[str, object]:
    """Send one event to `miri trigger` and read the envelope.

    Args:
        kind: The agent-event-v1 kind.
        phase: The phase to send it in.

    Returns:
        The decoded response envelope.
    """
    event = {
        "schema_version": "1",
        "kind": kind,
        "phase": phase,
        "subject": {"package": _SUBJECT, "package_kind": "distribution"},
    }
    completed = subprocess.run(
        [sys.executable, "-m", "miri_py", "trigger"],
        input=json.dumps(event) + "\n",
        capture_output=True,
        text=True,
        timeout=_TIMEOUT,
    )
    return json.loads(completed.stdout)


binding = _load_binding()
OPPOSITE: Final[dict[str, str]] = {"before": "after", "after": "before"}


@pytest.mark.integration
class TestBindingPhases:
    """The phase each event kind must be sent in."""

    @pytest.mark.parametrize("kind", sorted(binding.PHASE_BY_KIND))
    def test_declared_phase_is_accepted(self, kind: str) -> None:
        """The phase the plugin sends is one the trigger accepts."""
        envelope = _trigger(kind, binding.PHASE_BY_KIND[kind])
        assert _MALFORMED not in str(envelope.get("reason", "")), (
            f"{kind} is sent in the {binding.PHASE_BY_KIND[kind]!r} phase and "
            f"the trigger rejects it: {envelope.get('reason')}"
        )

    @pytest.mark.parametrize("kind", sorted(binding.PHASE_BY_KIND))
    def test_opposite_phase_is_rejected(self, kind: str) -> None:
        """Each kind really is phase-bound, so the table is load-bearing.

        Without this the table could drift to a phase the trigger merely
        tolerates, and the guard above would keep passing.
        """
        envelope = _trigger(kind, OPPOSITE[binding.PHASE_BY_KIND[kind]])
        assert _MALFORMED in str(envelope.get("reason", "")), (
            f"{kind} was accepted in both phases; the phase table no longer "
            f"describes a real constraint."
        )


@pytest.mark.integration
class TestBindingSilence:
    """Silence is the product: no finding means no output."""

    def test_absent_answer_prints_nothing(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A package with no findings produces no output at all."""
        command = [sys.executable, "-m", "miri_py", "trigger"]
        binding.emit(command, tmp_path, "dependency.add", "requests", detail="1")
        assert capsys.readouterr().out == ""

    def test_finding_is_reported_once(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """The same finding is delivered on the first firing only."""
        command = [sys.executable, "-m", "miri_py", "trigger"]
        binding.emit(command, tmp_path, "dependency.add", _SUBJECT, detail="1.0.0")
        first = capsys.readouterr().out
        binding.emit(command, tmp_path, "dependency.add", _SUBJECT, detail="1.0.0")
        second = capsys.readouterr().out
        assert _SUBJECT in first
        assert second == ""

    def test_level_floor_withholds_weak_findings(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """An info-only answer stays silent under a SHOULD floor.

        This is what keeps a lockfile install from printing a line per
        replaced artifact.
        """
        command = [sys.executable, "-m", "miri_py", "trigger"]
        binding.emit(
            command,
            tmp_path,
            "package.replaced",
            "miri_standard_checks",
            detail="x",
            min_level=binding.LEVEL_SHOULD,
        )
        assert capsys.readouterr().out == ""
