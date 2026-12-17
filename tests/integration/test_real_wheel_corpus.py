"""The linter must survive wheels it did not grow up on.

Before this file the whole suite had ONE example fixture: two files,
flat, no subdirectories. Every artifact under test was small, flat and
PyPI-shaped. Coverage was 84% and the defects a producer kept finding
were in covered, executing code, because what our fixtures lacked was
not lines but SHAPE: grouped examples, namespace packages, 2000-file
archives, a single module with no package directory (miri-py #58).

The corpus is eight real wheels pinned by URL and SHA-256 in
`tests/fixtures/real_wheels/MANIFEST.json`, from 11 KB to 16 MB.

It pins behaviour, not scores. None of these adopt the standard, so all
of them fail the same MUSTs, and the numbers would move every release.
What must hold is that every active check returns an outcome, that the
report is well formed, and that two runs of the same artifact agree bit
for bit, which is the standard's purity clause measured on real input
rather than on a fixture we wrote to pass.

Nothing here is executed. These are third-party archives, read as
archives, and `--execute` is never passed to them.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Final

import pytest

PROJECT_ROOT: Final[Path] = Path(__file__).resolve().parents[2]
MANIFEST: Final[Path] = (
    PROJECT_ROOT / "tests" / "fixtures" / "real_wheels" / "MANIFEST.json"
)
CORPUS_DIR: Final[Path] = PROJECT_ROOT / ".tmp" / "real-wheels"
FETCH_HINT: Final[str] = (
    "run `poetry run python scripts/fetch_real_wheels.py` to fetch the corpus"
)


def _entries() -> list[dict]:
    """The manifest's wheel entries, smallest first.

    Returns:
        Pinned corpus entries.
    """
    return json.loads(MANIFEST.read_text(encoding="utf-8"))["wheels"]


def _present(entry: dict) -> Path:
    """The local wheel for an entry, skipping when it is absent.

    The corpus is fetched rather than committed, so a developer who has
    not fetched it sees skips with a hint instead of failures.

    Args:
        entry: A manifest entry.

    Returns:
        The wheel's path.
    """
    path = CORPUS_DIR / entry["filename"]
    if not path.is_file():
        pytest.skip(f"{entry['filename']} not fetched - {FETCH_HINT}")
    return path


def _score(wheel: Path) -> dict:
    """Score a wheel offline and return the report.

    Args:
        wheel: The wheel to score.

    Returns:
        The parsed lint-report-v1 document.
    """
    from miri_framework.reporting.report import build_lint_report
    from miri_py.features.score.engine import get_registry
    from miri_py.features.score.engine.runner import LinterCapabilities, run_checks

    registry = get_registry()
    outcomes = run_checks(
        wheel, registry, LinterCapabilities(execution=False, network=False)
    )
    report = build_lint_report(outcomes, registry, wheel.name, "0")
    return json.loads(report.model_dump_json(exclude_none=True))


IDS: Final[list[str]] = [entry["name"] for entry in _entries()]


@pytest.mark.integration
@pytest.mark.slow
@pytest.mark.parametrize("entry", _entries(), ids=IDS)
class TestEveryRealWheelIsAssessed:
    """One class per property, run against each pinned wheel."""

    def test_every_active_check_returns_an_outcome(self, entry: dict):
        """A check that silently declines to answer is invisible."""
        from miri_py.features.score.engine import get_registry

        report = _score(_present(entry))
        active = {check.id for check in get_registry().active()}
        answered = {outcome["check_id"] for outcome in report["outcomes"]}
        assert answered == active, (
            f"{entry['name']} ({entry['shape']}): "
            f"unanswered {sorted(active - answered)}"
        )

    def test_no_outcome_is_a_bare_verdict(self, entry: dict):
        """A fail must say what failed; a skip must say why."""
        report = _score(_present(entry))
        mute: list[str] = []
        for outcome in report["outcomes"]:
            if outcome["status"] == "fail" and not outcome.get("violation_detail"):
                mute.append(f"{outcome['check_id']} failed with no violation")
            if outcome["status"] == "skip" and not outcome.get("skip_reason"):
                mute.append(f"{outcome['check_id']} skipped with no reason")
        assert not mute, f"{entry['name']}: {mute}"

    def test_the_same_wheel_scores_identically_twice(self, entry: dict):
        """The purity clause, on real input.

        The standard requires two conformant linters to reach the same
        verdict on every check, bit for bit. One linter run twice is the
        weakest form of that and the cheapest to hold.
        """
        wheel = _present(entry)
        first, second = _score(wheel), _score(wheel)
        for report in (first, second):
            report.pop("generated_at", None)
        assert first == second, f"{entry['name']} is not deterministic"
