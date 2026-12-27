"""The brief's records build the results that repeat them.

Three branches of the symbol check copied the publisher's claim into a
finding by hand, and two helpers copied a step into its outcome. The
claim and the step now do it themselves, so these tests hold what each
result has to carry.
"""

from __future__ import annotations

from typing import Final

import pytest

from miri_framework.consume.brief.settling import IndexClaim, NearMatches
from miri_framework.consume.brief.steps import StepAction, StepSpec
from miri_framework.consume.vocabulary import (
    RetrievalMode,
    SkipReason,
    StepStatus,
    SymbolStatus,
    TaskId,
    Vehicle,
)
from miri_framework.mcp.envelope import Resolution

SYMBOL: Final[str] = "Device"
DECLARED: Final[str] = "thing/device.py"
OUTSIDE: Final[str] = "../../etc/passwd"
CLAIM: Final[IndexClaim] = IndexClaim(
    purpose="A device",
    file=DECLARED,
    signature="Device()",
    raised_when="never",
    matched_member="reboot",
    indexed=True,
)
STEP: Final[StepSpec] = StepSpec(
    task=TaskId.FIRST_USE,
    ordinal=2,
    action=StepAction.RESOLVE,
    vehicle=Vehicle.SERVED,
    purpose="settle a symbol",
)


@pytest.mark.unit
class TestAClaimBuildsItsFinding:
    """Every finding repeats the claim it was checked against."""

    def test_each_branch_carries_the_claim(self) -> None:
        """No branch drops what the publisher said about the symbol."""
        for finding in (
            CLAIM.refused(SYMBOL, NearMatches()),
            CLAIM.found(SYMBOL, Resolution(found=True, file=DECLARED, line=3)),
            CLAIM.not_found(SYMBOL, Resolution()),
        ):
            assert (finding.name, finding.purpose) == (SYMBOL, "A device")
            assert (finding.raised_when, finding.matched_member) == ("never", "reboot")
            assert finding.indexed

    def test_a_refused_query_offers_names_and_their_count(self) -> None:
        """The reader gets somewhere to look, and how much was cut."""
        finding = CLAIM.refused(SYMBOL, NearMatches(names=("Devices",), total=9))

        assert finding.status is SymbolStatus.UNVERIFIED
        assert (finding.near_matches, finding.near_matches_total) == (("Devices",), 9)

    @pytest.mark.parametrize(
        ("found_in", "status"),
        [
            (DECLARED, SymbolStatus.VERIFIED_PRESENT),
            ("thing/other.py", SymbolStatus.VERIFIED_ELSEWHERE),
        ],
    )
    def test_a_different_file_is_marked(
        self, found_in: str, status: SymbolStatus
    ) -> None:
        """A name found in another file isn't vouched for as declared."""
        finding = CLAIM.found(SYMBOL, Resolution(found=True, file=found_in, line=3))

        assert finding.status is status
        assert finding.location == f"{found_in}:3"
        assert finding.declared_file == DECLARED

    def test_a_path_outside_the_package_is_never_carried(self) -> None:
        """A hostile pointer is classified and left out of the finding."""
        claim = IndexClaim(file=OUTSIDE)

        finding = claim.found(SYMBOL, Resolution(found=True, file=DECLARED, line=3))

        assert finding.declared_file == ""
        assert finding.pointer_is_a_finding()
        assert finding.status is SymbolStatus.VERIFIED_PRESENT


@pytest.mark.unit
class TestAStepRecordsItsOutcome:
    """An outcome names the step it came from."""

    def test_a_skipped_step_gives_its_reason(self) -> None:
        """MIRI-CONSUMER-002: the task, the step and the reason."""
        outcome = STEP.skipped(SkipReason.ABSENT, "no document")

        assert outcome.is_skipped()
        assert outcome.label() == f"{TaskId.FIRST_USE.value} step 2"
        assert (outcome.purpose, outcome.vehicle) == (STEP.purpose, STEP.vehicle)
        assert (outcome.skip_reason, outcome.detail) == (
            SkipReason.ABSENT,
            "no document",
        )
        assert outcome.retrieval is RetrievalMode.NOT_RETRIEVED

    def test_a_performed_step_says_how_much_it_read(self) -> None:
        """MIRI-CONSUMER-042: the retrieval travels with the step."""
        outcome = STEP.performed(RetrievalMode.DERIVED_VIEW, "one symbol")

        assert outcome.status is StepStatus.PERFORMED
        assert outcome.label() == f"{TaskId.FIRST_USE.value} step 2"
        assert (outcome.retrieval, outcome.detail) == (
            RetrievalMode.DERIVED_VIEW,
            "one symbol",
        )
