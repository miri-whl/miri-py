"""Unit tests for post-build wheel enhancement."""

import json
import zipfile
from pathlib import Path

import pytest

from miri_py.core.wheel_enhancer import (
    WheelEnhanceError,
    build_examples_index,
    enhance_wheel,
)
from tests.unit.linter.checks.test_implementations import DIST_INFO, build_wheel


@pytest.mark.unit
class TestExamplesIndex:
    """Index derivation from wheel members."""

    def test_index_lists_example_basenames(self):
        """Only example .py files (not __init__) are indexed."""
        members = [
            "pkg/examples/quickstart.py",
            "pkg/examples/__init__.py",
            "pkg/examples/advanced.py",
            "pkg/core.py",
        ]
        index = build_examples_index(members)
        assert [entry["file"] for entry in index["examples"]] == [
            "advanced.py",
            "quickstart.py",
        ]


@pytest.mark.unit
class TestEnhanceWheel:
    """Injection keeps the archive RECORD-coherent."""

    def test_injects_index_and_record_entry(self, tmp_path: Path):
        """AGENT_EXAMPLES.json lands in dist-info with a RECORD line."""
        wheel = build_wheel(
            tmp_path, {"example_pkg/examples/quickstart.py": "print('hi')\n"}
        )
        enhance_wheel(wheel)
        with zipfile.ZipFile(wheel) as archive:
            index_member = f"{DIST_INFO}/AGENT_EXAMPLES.json"
            index = json.loads(archive.read(index_member))
            assert index["examples"][0]["file"] == "quickstart.py"
            record = archive.read(f"{DIST_INFO}/RECORD").decode()
            assert index_member in record

    def test_enhanced_wheel_passes_structure_and_index_checks(self, tmp_path: Path):
        """The enhanced wheel satisfies 001 (RECORD) and 016 (coherence)."""
        from miri_py.linter.checks import CheckRegistry, OutcomeStatus
        from tests.unit.linter.checks.test_implementations import outcome_map

        wheel = build_wheel(
            tmp_path, {"example_pkg/examples/quickstart.py": "print('hi')\n"}
        )
        enhance_wheel(wheel)
        registry = CheckRegistry.load()
        outcomes = outcome_map(wheel, registry)
        assert outcomes["MIRI-PY-001"].status is OutcomeStatus.PASSED
        assert outcomes["MIRI-PY-016"].status is OutcomeStatus.PASSED

    def test_idempotent(self, tmp_path: Path):
        """Enhancing twice changes nothing."""
        wheel = build_wheel(
            tmp_path, {"example_pkg/examples/quickstart.py": "print('hi')\n"}
        )
        enhance_wheel(wheel)
        first = wheel.read_bytes()
        enhance_wheel(wheel)
        assert wheel.read_bytes() == first

    def test_wheel_without_record_raises(self, tmp_path: Path):
        """A record-less archive is refused, not silently mangled."""
        bogus = tmp_path / "x-1.0-py3-none-any.whl"
        with zipfile.ZipFile(bogus, "w") as archive:
            archive.writestr("x/__init__.py", "")
        with pytest.raises(WheelEnhanceError, match="dist-info"):
            enhance_wheel(bogus)
