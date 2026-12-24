"""A `usage-patterns.json` the schema rejects still gets a substance row, not a crash.

MIRI-PY-008 fails such a document on its schema. The substance table's
usage-patterns row reads it too, and until it moved onto a `Foreign`
reader it walked `patterns` as whatever it was: a number or `true` raised
`TypeError` out of the whole `miri score` run, a string counted each of
its characters as a pattern, and an object counted its keys. These tests
pin that the row counts only a list's patterns, every one written.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Final

import pytest

from miri_framework.json_types import JsonValue
from miri_py.features.score.engine.context import WheelContext
from miri_py.features.score.engine.substance import measure_substance
from tests.unit.linter.checks.test_implementations import VALID_PATTERNS, build_wheel

PATTERNS_PATH: Final[str] = "example_pkg/agent-metadata/usage-patterns.json"
#: A pattern that names the fixture package's one function.
NAMING: Final[dict[str, str]] = {"id": "greet_basic", "code": "greet('ada')"}


def _counts(tmp_path: Path, patterns: JsonValue) -> tuple[int, int]:
    """Measure a wheel whose usage-patterns document lists these patterns.

    Args:
        tmp_path: The test's directory.
        patterns: The `patterns` value, as written.

    Returns:
        The row's pattern count, and how many name a surface symbol.
    """
    document = dict(VALID_PATTERNS, patterns=patterns)
    wheel = build_wheel(tmp_path, {PATTERNS_PATH: json.dumps(document)})
    metrics = measure_substance(WheelContext(wheel, network_allowed=False))
    return metrics.patterns_total, metrics.patterns_naming_real


@pytest.mark.unit
class TestTheRowCounts:
    """What the usage-patterns row counts, by the shape of `patterns`."""

    @pytest.mark.parametrize(
        "patterns",
        [
            pytest.param(5, id="number"),
            pytest.param(True, id="true"),
            pytest.param("greet", id="string"),
            pytest.param({"greet": NAMING}, id="object"),
        ],
    )
    def test_patterns_that_are_not_a_list_count_none(
        self, tmp_path: Path, patterns: JsonValue
    ) -> None:
        """The run finishes, and no pattern is counted.

        Args:
            tmp_path: The test's directory.
            patterns: `patterns` as written.
        """
        assert _counts(tmp_path, patterns) == (0, 0)

    def test_every_pattern_written_counts(self, tmp_path: Path) -> None:
        """One that isn't an object counts, and names what its text names.

        Args:
            tmp_path: The test's directory.
        """
        patterns: list[JsonValue] = [NAMING, "call greet", 3, {"code": "1 + 1"}]

        assert _counts(tmp_path, patterns) == (4, 2)
