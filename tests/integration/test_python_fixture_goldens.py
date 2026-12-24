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

A golden may carry a third half, and until 0.7.3 we ignored it. P11's
`tier` block states what each side of the pair EARNS — `arm_earns: T0`,
`control_earns: T1` — and pass/fail attribution cannot check that: both
sides of a tiered check can land on the right verdict for the wrong
price. Grading the price is what catches a scorer that pays full weight
for a thin example, which is the failure mode tiers exist to prevent and
the one our own first reading of scoring-v2 had.
"""

from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

import pytest
from scripts.sync_python_fixtures import pack_digest

from miri_py.features.score.engine import get_registry

REPO_ROOT: Final[Path] = Path(__file__).resolve().parents[2]
PACK: Final[Path] = REPO_ROOT / "tests" / "fixtures" / "python"
EXPECTED: Final[Path] = PACK / "expected"
BUILT: Final[Path] = REPO_ROOT / ".generated" / "python-fixtures"

#: A git commit sha, so the recorded value is checked for being one
#: rather than merely for being forty characters long.
_SHA_LENGTH: Final[int] = 40
_HEX: Final[str] = "0123456789abcdef"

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
    # 0.8.0. The reverse-direction clause on MIRI-PY-036: a public
    # definition the package exposes that api_index omits, paired
    # against an arm that declares the same omission through
    # surface_coverage. Claimed on arrival rather than left to the
    # unclaimed guard, because it is the case this linter creates
    # for anyone using [tool.miri] exclude.
    "P12-undeclared-surface-gap",
)

#: Goldens that grade a skip rather than a finding (0.11.0). They carry
#: `must_skip_with` instead of `must_report_on`, so they run in
#: `TestSkipDispositions`, not in the two finding tests above.
SKIP_CLAIMED: Final[tuple[str, ...]] = ("P13-excluded-is-not-forfeited",)

#: A position scored with no previous release names its arm with this
#: suffix: the same artifact, judged by a linter that was not given one.
_NO_PREVIOUS: Final[str] = "@no-previous-release"
_SKIPPED: Final[str] = "skipped"
_FORFEITED: Final[str] = "forfeited"

_FAILING: Final[str] = "fail"

#: Earned weight is compared to the places the committee's worked
#: examples carry (5 x 5/7 is 3.5714, not 3.5715), so a golden states a
#: number a reader can check by hand rather than a float literal.
_WEIGHT_TOLERANCE: Final[float] = 5e-4


@dataclass(frozen=True)
class Graded:
    """One check's outcome as a golden can grade it.

    Pass/fail alone cannot express what the `tier` block asserts, so the
    harness carries the price beside the verdict.

    Attributes:
        status: The wire status — pass, fail or skipped.
        tier_earned: How far up the ladder the artifact got, empty for a
            check that declares no tiers.
        earned: The weight this check contributed to the numerator, or
            None where it contributed to neither sum (a gate, a skip).
        tiers_unassessable: Tiers this run could not judge, which left
            the ladder before the shares renormalized.
        skip_reason: Why a skipped check was skipped, empty otherwise.
        forfeited: Whether a skip is a forfeit (reported, conformance
            undetermined) rather than an exclusion (out of scope).
    """

    status: str = ""
    tier_earned: str = ""
    earned: float | None = None
    tiers_unassessable: tuple[str, ...] = field(default_factory=tuple)
    skip_reason: str = ""
    forfeited: bool = False

    @classmethod
    def of(cls, entry: dict) -> Graded:
        """Read one report outcome off the wire.

        Args:
            entry: An `outcomes[]` object from a lint report.

        Returns:
            The gradeable slice of it.
        """
        return cls(
            status=entry["status"],
            tier_earned=entry.get("tier_earned") or "",
            earned=entry.get("earned"),
            tiers_unassessable=tuple(entry.get("tiers_unassessable") or ()),
            skip_reason=entry.get("skip_reason") or "",
            forfeited=bool(entry.get("forfeited")),
        )


def _wheel_for(arm: str) -> Path | None:
    """The built wheel for one arm, if the fixtures have been built.

    Args:
        arm: The arm directory name.

    Returns:
        The wheel path, or None when it has not been built.
    """
    candidates = sorted((BUILT / arm / "dist").glob("*.whl"))
    return candidates[0] if candidates else None


#: Scoring a wheel is a subprocess, and the tier tests ask about the same
#: two arms the verdict tests already scored. Keyed by (arm, previous)
#: because the prior release changes which tiers are assessable at all —
#: dropping it from the key would let a cached tier-less run answer for a
#: run that had one, which is the bug this harness exists to catch.
_CACHE: dict[tuple[str, str], dict[str, Graded]] = {}


def _score(wheel: Path, previous: str | None = None) -> dict[str, Graded]:
    """Score one wheel and return each check's gradeable outcome.

    A golden that names a `previous_release` is asserting checks that
    compare against it — MIRI-PY-030 and 043 among them. Scoring
    without it leaves those skipped as `previous_release_unavailable`,
    which is not the same as passing and must not read as one.

    Args:
        wheel: The wheel to score.
        previous: The arm to supply as the prior release, if any.

    Returns:
        Check id to its graded outcome.
    """
    key = (str(wheel), previous or "")
    if key in _CACHE:
        return _CACHE[key]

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
    graded = {o["check_id"]: Graded.of(o) for o in report["outcomes"]}
    _CACHE[key] = graded
    return graded


def _golden(case: str) -> dict:
    """One expected-findings document.

    Args:
        case: The golden's case name.

    Returns:
        The parsed document.
    """
    return json.loads((EXPECTED / f"{case}.json").read_text())


def _tiered_cases() -> tuple[str, ...]:
    """The claimed goldens that state what a tier ladder should earn.

    Returns:
        Case names carrying a `tier` block, in CLAIMED order.
    """
    return tuple(case for case in CLAIMED if _golden(case).get("tier"))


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

        graded = _score(wheel, golden.get("previous_release"))
        for check_id in assertion["evidence"]:
            actual = graded.get(check_id)
            assert actual is not None and actual.status == _FAILING, (
                f"{case}: {check_id} must report on {assertion['arm']} "
                f"but was {actual.status if actual else None!r} — {golden['note'][:160]}"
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

        graded = _score(wheel, golden.get("previous_release"))
        for check_id in control["checks"]:
            actual = graded.get(check_id)
            assert actual is None or actual.status != _FAILING, (
                f"{case}: {check_id} must stay silent on the control "
                f"{control['arm']} but reported"
            )


def _skip_positions() -> list[tuple[str, dict]]:
    """Every position a skip golden states, with the case it belongs to.

    Returns:
        (case, position) pairs, in the golden's order.
    """
    return [
        (case, position)
        for case in SKIP_CLAIMED
        for position in _golden(case)["linter_assertion"]["must_skip_with"]
    ]


@pytest.mark.integration
class TestSkipDispositions:
    """An excluded check and a forfeited one are told apart (P13).

    Both leave the numerator and the denominator, so no finding test can
    see the difference. An exclusion says the obligation never arose; a
    forfeit says it arose and went unassessed. A linter that reports
    `condition_not_applicable` everywhere passes every other golden.
    """

    @pytest.mark.parametrize(
        ("case", "position"),
        _skip_positions(),
        ids=[f"{case}:{position['arm']}" for case, position in _skip_positions()],
    )
    def test_each_position_skips_with_the_stated_reason(
        self, case: str, position: dict
    ) -> None:
        """The check skips with the golden's reason and disposition.

        Args:
            case: The golden.
            position: One `must_skip_with` entry.
        """
        arm, _, _ = position["arm"].partition("@")
        previous = None
        if not position["arm"].endswith(_NO_PREVIOUS):
            previous = _golden(case).get("previous_release")
        wheel = _wheel_for(arm)
        assert wheel is not None, f"{arm} is not built"

        actual = _score(wheel, previous).get(position["check"])

        assert actual is not None, f"{position['check']} not reported on {arm}"
        assert (actual.status, actual.skip_reason, actual.forfeited) == (
            _SKIPPED,
            position["skip_reason"],
            position["disposition"] == _FORFEITED,
        ), f"{case} on {position['arm']}: {position['why'][:200]}"

    @pytest.mark.parametrize("case", SKIP_CLAIMED)
    def test_the_positions_do_not_collapse_onto_one_reason(self, case: str) -> None:
        """A golden's positions need more than one reason between them.

        Args:
            case: The golden.
        """
        positions = _golden(case)["linter_assertion"]["must_skip_with"]

        assert len({position["skip_reason"] for position in positions}) > 1


@pytest.mark.integration
class TestGradedTiers:
    """What each side of the pair EARNS, not just how it is judged.

    A golden's `tier` block is the half a pass/fail harness throws away.
    `control_earns: T1` on P11 says the honest-but-thin control stops at
    T1 — so it must be paid for T0 and T1 and no more, over a ladder
    that still holds an assessable T3. That is the row the committee's
    per-run liveness rule prices at 3.5714 of 5, and the row our own
    first reading paid 5.0 for.
    """

    @pytest.mark.parametrize("case", _tiered_cases())
    def test_each_side_of_the_pair_earns_the_stated_tier(self, case: str) -> None:
        """The arm and the control each reach exactly the tier declared."""
        golden = _golden(case)
        tier = golden["tier"]
        previous = golden.get("previous_release")
        sides = (
            ("arm_earns", golden["linter_assertion"]["must_report_on"]["arm"]),
            ("control_earns", golden.get("paired_control", "")),
        )

        for key, arm in sides:
            expected = tier.get(key)
            if not expected or not arm:
                continue
            wheel = _wheel_for(arm)
            assert wheel is not None, f"{arm} is not built"
            for check_id in golden["checks"]:
                actual = _score(wheel, previous).get(check_id)
                assert actual is not None, f"{case}: {check_id} absent from {arm}"
                assert actual.tier_earned == expected, (
                    f"{case}: {check_id} on {arm} earned "
                    f"{actual.tier_earned or 'no tier'}, golden says {expected} — "
                    f"{tier.get('note', '')[:200]}"
                )

    @pytest.mark.parametrize("case", _tiered_cases())
    def test_the_conformance_boundary_is_where_the_golden_puts_it(
        self, case: str
    ) -> None:
        """Verdict and tier must agree, on both sides of the pair.

        Tiers and pass/fail are two views of one fact: a side that earns
        below the conformance tier fails, and a side that reaches it
        passes. A linter can get either view right alone — thinness read
        as failure passes the tier assertion and fails this one — so the
        two are asserted together.
        """
        golden = _golden(case)
        tier = golden["tier"]
        boundary = tier["conformance_tier"]
        previous = golden.get("previous_release")
        sides = (
            ("arm_earns", golden["linter_assertion"]["must_report_on"]["arm"]),
            ("control_earns", golden.get("paired_control", "")),
        )

        for key, arm in sides:
            expected = tier.get(key)
            if not expected or not arm:
                continue
            wheel = _wheel_for(arm)
            assert wheel is not None, f"{arm} is not built"
            reaches = int(expected[1]) >= int(boundary[1])
            for check_id in golden["checks"]:
                actual = _score(wheel, previous).get(check_id)
                assert actual is not None, f"{case}: {check_id} absent from {arm}"
                assert (actual.status != _FAILING) is reaches, (
                    f"{case}: {check_id} on {arm} earns {expected} against a "
                    f"boundary of {boundary}, so it must "
                    f"{'pass' if reaches else 'fail'} — it was {actual.status}"
                )

    @pytest.mark.parametrize("case", _tiered_cases())
    def test_the_earned_weight_matches_when_the_golden_states_one(
        self, case: str
    ) -> None:
        """A golden may price a side, and then the price is asserted.

        Tier alone does not pin the weight: `tier_earned: T1` is worth
        all of a check's weight when the run could not judge T3 and part
        of it when the run could. `<side>_earned_weight` states which,
        and `<side>_tiers_unassessable` states why. Both are optional —
        no golden carries them yet — so this asserts what is declared
        and skips what is not, rather than inventing an expectation.
        """
        golden = _golden(case)
        tier = golden["tier"]
        previous = golden.get("previous_release")
        sides = (
            ("arm", golden["linter_assertion"]["must_report_on"]["arm"]),
            ("control", golden.get("paired_control", "")),
        )

        asserted = 0
        for side, arm in sides:
            weight = tier.get(f"{side}_earned_weight")
            dropped = tier.get(f"{side}_tiers_unassessable")
            if weight is None and dropped is None or not arm:
                continue
            wheel = _wheel_for(arm)
            assert wheel is not None, f"{arm} is not built"
            for check_id in golden["checks"]:
                actual = _score(wheel, previous).get(check_id)
                assert actual is not None, f"{case}: {check_id} absent from {arm}"
                if weight is not None:
                    assert (
                        actual.earned == pytest.approx(weight, abs=_WEIGHT_TOLERANCE)
                    ), f"{case}: {check_id} on {arm} earned {actual.earned}, golden says {weight}"
                    asserted += 1
                if dropped is not None:
                    assert actual.tiers_unassessable == tuple(dropped), (
                        f"{case}: {check_id} on {arm} dropped "
                        f"{list(actual.tiers_unassessable)}, golden says {dropped}"
                    )
                    asserted += 1

        if not asserted:
            pytest.skip(f"{case} prices no side of the pair")


@pytest.mark.integration
class TestPackIntegrity:
    """The pack itself, so a bad sync is not read as a passing run."""

    def test_every_claimed_golden_exists(self) -> None:
        """A claimed case that vanished upstream must not skip quietly."""
        missing = [c for c in CLAIMED if not (EXPECTED / f"{c}.json").exists()]
        assert not missing, f"claimed goldens absent from the pack: {missing}"

    def test_the_pack_records_where_it_came_from(self) -> None:
        """The vendored pack names its upstream commit.

        `len(commit_sha) == 40` was the whole assertion, which forty
        zeroes satisfy. It also sat at a 0.7.2-era commit while the
        checks were pinned at 0.7.4, and nothing noticed, because the
        length of a string says nothing about where it came from.
        """
        provenance = json.loads((PACK / "PROVENANCE.json").read_text())
        commit = provenance["commit_sha"]

        assert len(commit) == _SHA_LENGTH, f"not a commit sha: {commit!r}"
        assert all(c in _HEX for c in commit), f"not hexadecimal: {commit!r}"
        assert provenance["arms"], "no arms vendored"

    def test_the_vendored_files_are_the_ones_the_digest_names(self) -> None:
        """Nothing verified the pack's contents at all.

        A vendored golden edited in place — to make a failing run pass —
        changed no commit, no filename and no count, so every assertion
        in this class held. The digest is recomputed from the files on
        disk by the same function that wrote it.
        """
        provenance = json.loads((PACK / "PROVENANCE.json").read_text())
        recorded = provenance.get("content_sha256", "")

        assert recorded, (
            "PROVENANCE.json carries no content_sha256 — re-run "
            "scripts/sync_python_fixtures.py to record one"
        )
        assert pack_digest(PACK) == recorded, (
            "the vendored pack does not match the digest it records: a file "
            "was edited in place, or the sync was interrupted. Re-run "
            "scripts/sync_python_fixtures.py rather than updating the digest"
        )

    def test_the_pack_and_the_checks_agree_on_the_commit(self) -> None:
        """Both are vendored from one repo, so a split is a sync error.

        The pack sat five weeks and one minor version behind the checks.
        Its content happened to be unchanged across that range, so the
        suite was sound — but that was luck, not a property, and the
        goldens encode behaviour the checks define.
        """
        provenance = json.loads((PACK / "PROVENANCE.json").read_text())

        assert provenance["commit_sha"] == get_registry().provenance.commit_sha, (
            "the fixture pack and the check definitions are vendored from "
            "different commits of miri-whl/miri-standard; re-run "
            "scripts/sync_python_fixtures.py"
        )

    def test_no_golden_goes_unrun(self) -> None:
        """Every case the pack ships is claimed by this suite.

        A golden nobody runs is coverage the pack believes it has and
        does not. Failing here when upstream adds one is the point.
        """
        shipped = {p.stem for p in EXPECTED.glob("*.json")}
        unclaimed = sorted(shipped - set(CLAIMED) - set(SKIP_CLAIMED))
        assert len(shipped) == 13, f"the pack now ships {len(shipped)} goldens"
        assert not unclaimed, (
            f"the pack ships cases this suite does not run: {unclaimed} — "
            "claim them or say here why not"
        )

    def test_a_tier_block_is_actually_graded(self) -> None:
        """The tier half must not silently stop being asserted.

        `TestGradedTiers` parametrizes over the goldens that carry a
        `tier` block. An empty parametrization is a green suite that
        checks nothing, which is exactly the state this file was in
        before 0.7.3 — P11 shipped its tier block and we read past it.
        """
        assert _tiered_cases(), (
            "no claimed golden carries a `tier` block — either the pack "
            "dropped one or CLAIMED no longer names the case that has it"
        )
