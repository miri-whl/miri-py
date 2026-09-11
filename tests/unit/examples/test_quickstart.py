"""The shipped example has to run.

It is the first code a consumer of this package executes, and nothing
imported it — so a read of `report["scores"]["health"]["score"]` sat in
it shipping: `health` *is* the score, a float, and subscripting it
raised `TypeError` on every run, after the conformance line had already
printed. Running it is the whole test.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from miri_py.examples.quickstart import score_wheel

WHEEL_GLOB = "miri_py-*.whl"


@pytest.fixture(scope="module")
def wheel() -> Path:
    """A built wheel of this project, or skip."""
    built = sorted(Path("dist").glob(WHEEL_GLOB))
    if not built:
        pytest.skip("no wheel in dist/ — run `make build` first")
    return built[-1]


@pytest.mark.unit
def test_the_example_runs_to_completion(wheel: Path) -> None:
    """Every line of output the example promises actually prints."""
    result = subprocess.run(
        [sys.executable, "-m", "miri_py.examples.quickstart", str(wheel)],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode in (0, 1), result.stderr
    assert not result.stderr, result.stderr
    lines = result.stdout.splitlines()
    assert len(lines) == 3, result.stdout
    assert lines[0].startswith("Conformance:")
    assert lines[1].startswith("Health:")
    assert lines[2].startswith("Checklist ")


@pytest.mark.unit
def test_it_returns_the_report_as_a_model(wheel: Path) -> None:
    """The example hands back something a caller can read by field."""
    report = score_wheel(wheel)

    assert report.scores.conformance_detail.score >= 0
    assert isinstance(report.scores.health, float)
    assert report.checklist.checks_commit_sha
