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


_PEP621: Final[str] = """
[project]
name = "sample"
dependencies = [
    "click>=8.0.0,<9",
    "pydantic>=2.5.0,<3",
    "miri-standard-checks (==0.7.1)",
]

[project.optional-dependencies]
docs = ["mkdocs>=1.6"]
dev = ["pytest>=8.0"]

[tool.poetry.dependencies]
python = "^3.11"
miri-standard-checks = {source = "miri-whl"}

[tool.poetry.group.dev.dependencies]
ruff = "^0.5.0"
"""


@pytest.mark.integration
class TestManifestReading:
    """What the binding sees when it reads a pyproject.

    The first reader matched `name = "spec"` lines inside tables, which
    is Poetry's shape and not PEP 621's. On this repo's own manifest it
    therefore found the docs and server extras and *none* of the eleven
    runtime dependencies — so adding `requests` fired nothing at all.
    """

    def test_pep621_array_dependencies_are_seen(self) -> None:
        """The `[project] dependencies` array is read."""
        found = binding.declared_dependencies(_PEP621)
        assert "click" in found
        assert "pydantic" in found

    def test_poetry_table_dependencies_are_seen(self) -> None:
        """Poetry's table shape still works alongside it."""
        found = binding.declared_dependencies(_PEP621)
        assert "miri-standard-checks" in found

    def test_python_is_not_a_dependency(self) -> None:
        """The interpreter constraint is not a package."""
        assert "python" not in binding.declared_dependencies(_PEP621)

    def test_dev_groups_are_skipped(self) -> None:
        """A dev-only tool moving is not worth interrupting for."""
        found = binding.declared_dependencies(_PEP621)
        assert "pytest" not in found
        assert "ruff" not in found

    def test_non_dev_extras_are_kept(self) -> None:
        """Other optional groups are real dependencies."""
        assert "mkdocs" in binding.declared_dependencies(_PEP621)

    def test_two_declarations_both_count(self) -> None:
        """A dependency declared twice keeps both constraints.

        The Poetry table used to overwrite the PEP 621 entry, so a bump
        to the pinned version left the recorded text unchanged and the
        version-change event never fired.
        """
        base = binding.declared_dependencies(_PEP621)
        bumped = binding.declared_dependencies(
            _PEP621.replace("(==0.7.1)", "(==0.8.0)")
        )
        assert base["miri-standard-checks"] != bumped["miri-standard-checks"]

    def test_fallback_reader_matches_the_toml_reader(self) -> None:
        """Hosts without tomllib degrade, rather than going blind."""
        full = binding.declared_dependencies(_PEP621)
        fallback = binding._fallback_dependencies(_PEP621)
        assert set(full) - set(fallback) == set()


@pytest.mark.integration
class TestSnapshotKeying:
    """One snapshot, many manifests.

    A repository holds more than one pyproject — this one holds nine.
    They all wrote to a single snapshot, so editing a second manifest
    overwrote the first, and the next edit of the first reported every
    one of its dependencies as newly added.
    """

    def test_manifests_do_not_clobber_each_other(self, tmp_path: Path) -> None:
        """Each manifest keeps its own recorded state."""
        binding.record_snapshot(tmp_path, "pyproject.toml", {"click": ">=8"})
        binding.record_snapshot(tmp_path, "sub/pyproject.toml", {"jinja2": ">=3"})
        assert binding.snapshot_for(tmp_path, "pyproject.toml") == {"click": ">=8"}
        assert binding.snapshot_for(tmp_path, "sub/pyproject.toml") == {"jinja2": ">=3"}

    def test_unseen_manifest_reads_as_unrecorded(self, tmp_path: Path) -> None:
        """An unknown manifest is None, not an empty set of deps.

        The difference decides whether the first edit seeds silently or
        announces every dependency as new.
        """
        binding.record_snapshot(tmp_path, "pyproject.toml", {"click": ">=8"})
        assert binding.snapshot_for(tmp_path, "other/pyproject.toml") is None

    def test_manifest_outside_the_project_has_no_key(self, tmp_path: Path) -> None:
        """A manifest elsewhere is not this project's state."""
        outside = tmp_path.parent / "elsewhere" / "pyproject.toml"
        assert binding.manifest_key(tmp_path, outside) is None

    def test_legacy_flat_snapshot_is_dropped(self, tmp_path: Path) -> None:
        """The old single-manifest format re-seeds instead of migrating.

        Which manifest it described was never recorded, so adopting it
        for one would resurrect the bug it replaces.
        """
        binding.write_json(tmp_path / binding.SNAPSHOT_FILE, {"click": ">=8"})
        assert binding.snapshot_for(tmp_path, "pyproject.toml") is None
        binding.record_snapshot(tmp_path, "pyproject.toml", {"rich": ">=13"})
        assert binding.snapshot_for(tmp_path, "pyproject.toml") == {"rich": ">=13"}
