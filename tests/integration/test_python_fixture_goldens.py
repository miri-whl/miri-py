"""Score the standard's own MIRI-PY arms against its expected findings.

Until this existed, every wheel our MIRI-PY checks were tested against
was one we wrote. That is the arrangement the standard calls grading your
own homework: a check and its fixture written by the same hand agree by
construction, and the agreement proves nothing about the check.

These arms and their expected findings come from the committee's fixture
pack, vendored at the pinned commit. Several goldens name the wrong
implementation they exist to catch, and one of them caught ours:
`native-mismatch` bundles `libgreet` and ships a schema-valid CycloneDX
document covering `libssl`, and MIRI-PY-024 passed it, because the check
tested that `.dist-info/sboms/` existed rather than that it covered
anything. The golden's own note predicted exactly that — "the clause a
linter is most likely to skip, because checking a directory exists is
cheap and checking coverage is not".

Each golden carries two halves and both are asserted. `must_report_on`
names the arm and the checks that have to fire; `must_not_report_on`
names a paired control that bundles the same library and must stay
silent, so a linter cannot earn a case by reporting on anything that
looks vaguely wrong.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Final

import pytest

REPO_ROOT: Final[Path] = Path(__file__).resolve().parents[2]
PACK: Final[Path] = REPO_ROOT / "tests" / "fixtures" / "python"
EXPECTED: Final[Path] = PACK / "expected"
BUILT: Final[Path] = REPO_ROOT / ".generated" / "python-fixtures"

#: Every golden the pack ships. All eleven are claimed: adopting one is
#: a deliberate edit here rather than something that drifts, and a case
#: that vanishes upstream fails `test_every_claimed_golden_exists`
#: rather than skipping quietly.
CLAIMED: Final[tuple[str, ...]] = (
    "P1-version-skew",
    "P2-vacuous-documents",
    "P3-silent-removal",
    "P4-stale-stamps",
    "P5-identity-claims",
    "P6-empty-migration-guide",
    "P7-no-agent-metadata",
    "P8-sbom-absent",
    "P9-sbom-covers-nothing",
    "P10-sbom-purl-unparseable",
    "P11-example-names-absent-symbol",
)

_FAILING: Final[str] = "fail"


def _wheel_for(arm: str) -> Path | None:
    """The built wheel for one arm, if the fixtures have been built.

    Args:
        arm: The arm directory name.

    Returns:
        The wheel path, or None when it has not been built.
    """
    candidates = sorted((BUILT / arm / "dist").glob("*.whl"))
    return candidates[0] if candidates else None


def _score(wheel: Path, previous: str | None = None) -> dict[str, str]:
    """Score one wheel and return each check's status.

    A golden that names a `previous_release` is asserting checks that
    compare against it — MIRI-PY-030 and 043 among them. Scoring
    without it leaves those skipped as `previous_release_unavailable`,
    which is not the same as passing and must not read as one.

    Args:
        wheel: The wheel to score.
        previous: The arm to supply as the prior release, if any.

    Returns:
        Check id to outcome status.
    """
    command = [sys.executable, "-m", "miri_py", "score", str(wheel), "--format", "json"]
    prior = _wheel_for(previous) if previous else None
    if prior is not None:
        command += ["--previous-release", str(prior)]
    completed = subprocess.run(
        command,
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )
    report = json.loads(completed.stdout)
    return {o["check_id"]: o["status"] for o in report["outcomes"]}


def _golden(case: str) -> dict:
    """One expected-findings document.

    Args:
        case: The golden's case name.

    Returns:
        The parsed document.
    """
    return json.loads((EXPECTED / f"{case}.json").read_text())


pytestmark = pytest.mark.skipif(
    not BUILT.exists(),
    reason="fixture wheels not built — poetry run python scripts/build_python_fixtures.py",
)


@pytest.mark.integration
class TestClaimedGoldens:
    """Every golden this implementation claims to satisfy."""

    @pytest.mark.parametrize("case", CLAIMED)
    def test_the_named_checks_fire_on_the_defective_arm(self, case: str) -> None:
        """The arm carrying the defect reports every check the golden names."""
        golden = _golden(case)
        assertion = golden["linter_assertion"]["must_report_on"]
        wheel = _wheel_for(assertion["arm"])
        assert wheel is not None, f"{assertion['arm']} is not built"

        statuses = _score(wheel, golden.get("previous_release"))
        for check_id in assertion["evidence"]:
            assert statuses.get(check_id) == _FAILING, (
                f"{case}: {check_id} must report on {assertion['arm']} "
                f"but was {statuses.get(check_id)!r} — {golden['note'][:160]}"
            )

    @pytest.mark.parametrize("case", CLAIMED)
    def test_the_paired_control_stays_silent(self, case: str) -> None:
        """The control bundles the same library and must not be reported.

        This is the half that makes a golden mean something: without it,
        a linter that fired on every wheel containing a `.so` would earn
        every SBOM case.
        """
        golden = _golden(case)
        control = golden["linter_assertion"].get("must_not_report_on")
        if control is None:
            pytest.skip(f"{case} declares no paired control")
        wheel = _wheel_for(control["arm"])
        assert wheel is not None, f"{control['arm']} is not built"

        statuses = _score(wheel, golden.get("previous_release"))
        for check_id in control["checks"]:
            assert statuses.get(check_id) != _FAILING, (
                f"{case}: {check_id} must stay silent on the control "
                f"{control['arm']} but reported"
            )


@pytest.mark.integration
class TestPackIntegrity:
    """The pack itself, so a bad sync is not read as a passing run."""

    def test_every_claimed_golden_exists(self) -> None:
        """A claimed case that vanished upstream must not skip quietly."""
        missing = [c for c in CLAIMED if not (EXPECTED / f"{c}.json").exists()]
        assert not missing, f"claimed goldens absent from the pack: {missing}"

    def test_the_pack_records_where_it_came_from(self) -> None:
        """The vendored pack names its upstream commit."""
        provenance = json.loads((PACK / "PROVENANCE.json").read_text())
        assert len(provenance["commit_sha"]) == 40
        assert provenance["arms"], "no arms vendored"

    def test_no_golden_goes_unrun(self) -> None:
        """Every case the pack ships is claimed by this suite.

        A golden nobody runs is coverage the pack believes it has and
        does not. Failing here when upstream adds one is the point.
        """
        shipped = {p.stem for p in EXPECTED.glob("*.json")}
        unclaimed = sorted(shipped - set(CLAIMED))
        assert len(shipped) == 11, f"the pack now ships {len(shipped)} goldens"
        assert not unclaimed, (
            f"the pack ships cases this suite does not run: {unclaimed} — "
            "claim them or say here why not"
        )
