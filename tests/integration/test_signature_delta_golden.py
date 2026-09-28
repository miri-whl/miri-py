"""Score a signature-change arm pair end to end against its golden.

`MIRI-PY-043`'s clause names three cases — added to, removed from, **or
changed in** `api_index` — and the standard's own fixture pack exercises
two. The third has never been exercised by anybody's artifact: the field
the clause compares is `signature`, which `sdk-manifest-v1` makes
optional and the standard's sample SDK omits on every entry, so a
conforming implementation could key on it and fire for nobody. The
committee records that as a defect of theirs, with the requirement and a
populated sample both landing in 0.8.0, and says 0.8.0 "owes an arm whose
`api_index` carries signatures that change".

This is that arm, built here rather than waited for. It lives outside
`tests/fixtures/python` because that tree is a vendored mirror of the
committee's pack and is never hand-edited; the layout deliberately
mirrors it — `data/<arm>/`, `expected/<case>.json`, the same
`linter_assertion` shape with `must_report_on` and `must_not_report_on` —
so the case can be offered upstream unchanged.

What makes the pair mean something is that both 1.1.0 arms carry the
IDENTICAL reshaped api_index. They differ only in whether the changelog
announces it. A linter reporting neither has implemented
additions-and-removals and called it a delta; one reporting both has
implemented change-detection without reading the changelog. Only an
implementation doing what the clause says passes.

Scoring runs through `python -m miri_py score` rather than by calling the
check, because the unit tests already call the check. What this adds is
the path a user actually takes: build, score, report.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Final

import pytest

from tests.unit.linter.checks.test_implementations import build_wheel

REPO_ROOT: Final[Path] = Path(__file__).resolve().parents[2]
PACK: Final[Path] = REPO_ROOT / "tests" / "fixtures" / "signature_delta"
DATA: Final[Path] = PACK / "data"
EXPECTED: Final[Path] = PACK / "expected"

CASE: Final[str] = "S1-signature-change-unannounced"
DELTA_CHECK: Final[str] = "MIRI-PY-043"
_FAILING: Final[str] = "fail"

#: Where an arm's documents land inside the built wheel.
_METADATA_DIR: Final[str] = "example_pkg/agent-metadata"

#: The arm ships one interface, so a measured delta over it is one unit.
_ONE_INTERFACE: Final[int] = 1


def _golden() -> dict:
    """The expected-findings document.

    Returns:
        The parsed golden.
    """
    return json.loads((EXPECTED / f"{CASE}.json").read_text())


def _wheel_for(arm: str, into: Path) -> Path:
    """Build the wheel for one arm from its data files.

    The wheel is otherwise the minimal conforming one the unit suite
    uses, so the only thing that varies between arms is the pair of
    documents under test.

    Args:
        arm: The arm directory name under `data/`.
        into: A directory unique to this arm.

    Returns:
        The built wheel.
    """
    source = DATA / arm
    overrides = {
        f"{_METADATA_DIR}/{document.name}": document.read_text()
        for document in sorted(source.glob("*.json"))
    }
    into.mkdir(parents=True, exist_ok=True)
    return build_wheel(into, overrides)


def _score(wheel: Path, previous: Path) -> dict[str, dict]:
    """Score a wheel against its prior release, through the CLI.

    Args:
        wheel: The wheel under test.
        previous: The prior release's wheel.

    Returns:
        Each outcome by check id.
    """
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "miri_py",
            "score",
            str(wheel),
            "--format",
            "json",
            "--previous-release",
            str(previous),
        ],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )
    assert completed.stdout, f"score produced nothing: {completed.stderr[:400]}"
    report = json.loads(completed.stdout)
    return {outcome["check_id"]: outcome for outcome in report["outcomes"]}


@pytest.fixture(name="arms", scope="module")
def _arms(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    """Every arm, built once for the module.

    Returns:
        Arm name to built wheel.
    """
    built = tmp_path_factory.mktemp("signature-delta")
    return {
        arm.name: _wheel_for(arm.name, built / arm.name)
        for arm in sorted(DATA.iterdir())
        if arm.is_dir()
    }


@pytest.mark.integration
class TestTheSignatureDeltaGolden:
    """The case the standard's own pack does not carry."""

    def test_the_unannounced_reshape_is_reported(self, arms: dict[str, Path]) -> None:
        """A changed signature nobody announced fails the MUST.

        This is the assertion a key-set delta cannot satisfy: `greet` is
        present in both releases, so a symmetric difference over names is
        empty and there is nothing to demand coverage for.
        """
        golden = _golden()
        assertion = golden["linter_assertion"]["must_report_on"]
        outcomes = _score(arms[assertion["arm"]], arms[golden["previous_release"]])

        outcome = outcomes.get(DELTA_CHECK)
        assert outcome is not None, f"{DELTA_CHECK} did not report at all"
        assert outcome["status"] == _FAILING, (
            f"{CASE}: {DELTA_CHECK} must report on {assertion['arm']} but was "
            f"{outcome['status']!r} — {golden['note'][:200]}"
        )
        assert outcome["population"] == _ONE_INTERFACE

    def test_the_violation_names_the_symbol_and_the_changelog(
        self, arms: dict[str, Path]
    ) -> None:
        """A finding a reader cannot act on is half a finding.

        The golden names `changelog.json` as the evidence location
        deliberately: the api_index is not wrong, it is unannounced, so
        pointing at the manifest would send the reader to fix the wrong
        file.
        """
        golden = _golden()
        assertion = golden["linter_assertion"]["must_report_on"]
        outcomes = _score(arms[assertion["arm"]], arms[golden["previous_release"]])

        detail = outcomes[DELTA_CHECK]["violation_detail"]
        assert len(detail) == _ONE_INTERFACE
        assert "greet" in detail[0]["message"]
        assert detail[0]["location"] in assertion["evidence"][DELTA_CHECK]

    def test_the_announced_control_stays_silent(self, arms: dict[str, Path]) -> None:
        """The half that makes the pair mean something.

        The control's api_index is byte-identical to the arm's, reshaped
        signature included. Only its changelog differs. A linter that
        fires on any measured change — rather than on an unannounced one
        — fails here while passing the assertion above.
        """
        golden = _golden()
        control = golden["linter_assertion"]["must_not_report_on"]
        outcomes = _score(arms[control["arm"]], arms[golden["previous_release"]])

        outcome = outcomes.get(DELTA_CHECK)
        assert outcome is not None
        assert outcome["status"] != _FAILING, (
            f"{CASE}: {DELTA_CHECK} must stay silent on {control['arm']} — "
            f"{control['note'][:200]}"
        )

    def test_the_two_arms_differ_only_in_their_changelog(self) -> None:
        """The pair's premise, asserted rather than trusted.

        If the arms' manifests ever drift apart, the control stops being
        a control: it would pass for the wrong reason and the case would
        silently stop testing anything. This is the fixture equivalent of
        the anti-vacuity clauses the standard asks checks to carry.
        """
        golden = _golden()
        arm = DATA / golden["linter_assertion"]["must_report_on"]["arm"]
        control = DATA / golden["paired_control"]

        assert (arm / "sdk-manifest.json").read_text() == (
            control / "sdk-manifest.json"
        ).read_text(), "the arm and its control must ship the same api_index"
        assert (arm / "changelog.json").read_text() != (
            control / "changelog.json"
        ).read_text(), "the changelog is the only thing that may differ"

    def test_the_golden_describes_the_change_it_makes(self) -> None:
        """The `shape` block must match what the arms actually do.

        A golden whose prose has drifted from its data is worse than no
        golden: it tells a reader the case covers something it does not.
        """
        golden = _golden()
        shape = golden["shape"]
        field = shape["changed_field"]

        def signature(arm: str) -> str:
            document = json.loads((DATA / arm / "sdk-manifest.json").read_text())
            return document["api_index"]["greet"][field]

        assert signature(golden["previous_release"]) == shape["before"]
        assert (
            signature(golden["linter_assertion"]["must_report_on"]["arm"])
            == (shape["after"])
        )
