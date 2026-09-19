"""The README's scoreboard must match what the tool measures.

Its `python-wheel` row said 90/100 gold with health 99 while the tool
reported 79/100 silver by default, `cli` said 41/43 after both remaining
checks gained tests, and `consumer` said 15 checks after the 0.4.0
re-pin added two. The claim is public and the numbers were written by
hand, so nothing noticed.
"""

import json
import re
from pathlib import Path

import pytest

from miri_py.linter.checks import CheckRegistry

PROJECT_ROOT = Path(__file__).resolve().parents[2]
README = PROJECT_ROOT / "README.md"

# (family, subdirectory under checks/data)
FAMILIES = (("cli", "cli"), ("surface", "surface"), ("consumer", "consumer"))


def scoreboard_row(family_marker: str) -> str:
    """The README table row naming a family."""
    for line in README.read_text(encoding="utf-8").splitlines():
        if line.startswith("|") and family_marker in line:
            return line
    raise AssertionError(f"no scoreboard row for {family_marker}")


# A marker may claim several ids at once —
# `@pytest.mark.conformance("MIRI-CLI-025", "MIRI-CLI-027")` — so match
# the whole call and pull every id out of it. Reading only the first
# argument reported 41 of 43 for a family that pins all 43.
CONFORMANCE_MARKER = re.compile(r"@pytest\.mark\.conformance\(([^)]*)\)", re.S)
CHECK_ID = re.compile(r'"(MIRI-[A-Z]+-\d{3})"')


def _vendored_ids(subdir: str) -> set[str]:
    """Every check id the vendored mirror carries for one family.

    Args:
        subdir: The family's directory under `checks/data`.

    Returns:
        The ids, from the definition filenames.
    """
    data = PROJECT_ROOT / "src/miri_py/linter/checks/data" / subdir
    return {path.stem for path in data.glob("MIRI-*.yaml")}


def _claimed_ids() -> set[str]:
    """Every check id some test claims conformance to.

    Read from the markers directly rather than by running collection:
    `scripts/conformance_map.py` gets the same set by invoking pytest,
    which is not something a test can do to itself.

    Returns:
        The claimed ids.
    """
    claimed: set[str] = set()
    test_roots = (
        PROJECT_ROOT / "tests",
        PROJECT_ROOT / "miri-framework" / "tests",
    )
    for root in test_roots:
        for path in root.rglob("*.py"):
            for call in CONFORMANCE_MARKER.findall(path.read_text(encoding="utf-8")):
                claimed.update(CHECK_ID.findall(call))
    return claimed


@pytest.mark.unit
class TestScoreboardCounts:
    """Every check count is the number of definitions we vendor."""

    @pytest.mark.parametrize(("family", "subdir"), FAMILIES)
    def test_the_row_states_the_vendored_count(self, family: str, subdir: str):
        """A re-pin that adds checks must move the README with it."""
        vendored = len(
            list(
                (PROJECT_ROOT / "src/miri_py/linter/checks/data" / subdir).glob(
                    "MIRI-*.yaml"
                )
            )
        )
        row = scoreboard_row(f"MIRI-{family.upper()}-*")
        assert f"| {vendored} |" in row, (family, vendored, row)

    @pytest.mark.parametrize(("family", "subdir"), FAMILIES)
    def test_the_row_states_the_coverage_it_actually_has(
        self, family: str, subdir: str
    ):
        """The pinned column is measured, not assumed.

        This asserted `{vendored}/{vendored} pinned` — that coverage is
        always complete. So when MIRI-CONSUMER-052 arrived unpinned at
        0.5.0, the test did not catch the README overstating: it
        *required* the overstatement, and the row claimed 18/18 against
        a real 17/18. A guard that can only be satisfied by one answer
        does not check that answer.
        """
        vendored = _vendored_ids(subdir)
        pinned = vendored & _claimed_ids()
        row = scoreboard_row(f"MIRI-{family.upper()}-*")

        assert f"{len(pinned)}/{len(vendored)} pinned" in row, (
            family,
            f"measured {len(pinned)}/{len(vendored)}",
            sorted(vendored - pinned),
            row,
        )

    def test_the_python_wheel_row_states_the_vendored_count(self):
        """python-wheel is scored, not pinned, but the count still counts."""
        vendored = len(list(CheckRegistry.load().active()))
        assert f"| {vendored} |" in scoreboard_row("MIRI-PY-*")


@pytest.mark.unit
class TestScoreboardScore:
    """The headline is the default run, not the best case."""

    def test_the_row_leads_with_the_offline_score(self):
        """A reader reproduces the headline with `miri score`, no flags.

        The row led with the capability ceiling, which is a number no
        default run produces.
        """
        row = scoreboard_row("MIRI-PY-*")
        _, _, rest = row.partition("by default")
        assert rest, "the row must name a default score"
        # `N/100, band` until 0.5.0. A score is now a percentage of the
        # weight that was assessed, so the denominator travels with it —
        # 100% of 55 and 100% of 64 are the same score over different
        # amounts of evidence — and a run with an unassessed MUST has a
        # grade of `undetermined` rather than a band.
        assert re.search(r"\*\*\d+% of \d+\*\* by default", row), row
        assert "undetermined" in row, row

    def test_the_claimed_scores_are_the_measured_ones(self):
        """Both numbers in the row come from a real run.

        Read from the report we generate for our own wheel rather than
        re-running `miri score` here: the ladder is verified in the
        dogfood gate, and this test pins that the README quotes it.
        """
        report = PROJECT_ROOT / ".generated/json/miri_py-0.2.0-py3-none-any.json"
        if not report.exists():
            pytest.skip("no generated report; run `miri score --format json`")
        scores = json.loads(report.read_text(encoding="utf-8"))["scores"]
        row = scoreboard_row("MIRI-PY-*")
        assert (
            f"**{scores['conformance']}% of {scores['effective_denominator']}**" in row
        )
        assert f"grade **{scores['grade']}**" in row
        assert f"health {scores['health']:.0f}" in row
