"""A fix that never reaches the reader is not a fix.

Reported as C9 to C12 by a coding agent re-running one real task. The
striking one is C9: `reached_by` had been built, tested and shipped,
and the reader never saw it, because the brief copied it onto the
UNVERIFIED finding only. That is the opposite of when it is wanted. A
symbol that resolved is one they are about to call, and they still
need the object to call it on.

The rest are the same kind of gap between a capability and a reader:
a search that could not take the query a person types first, a row
contradicting the line beneath it, and a routing result that said a
class matched without saying which member matched it.
"""

from __future__ import annotations

import io

import pytest
from rich.console import Console

from miri_framework.consume.brief.builder import _settled
from miri_framework.consume.models import ConsumptionBrief, SymbolFinding
from miri_framework.consume.vocabulary import SymbolStatus
from miri_py.features.consume.cli.render import render_brief


def _rendered(brief: ConsumptionBrief) -> str:
    """The terminal rendering of a brief, as plain text.

    Args:
        brief: The brief to render.

    Returns:
        What a reader would see.
    """
    out = io.StringIO()
    render_brief(Console(file=out, width=200, no_color=True), brief)
    return out.getvalue()


def _verified(**fields: object) -> ConsumptionBrief:
    """A brief holding one verified symbol.

    Args:
        fields: Overrides for the finding.

    Returns:
        The brief.
    """
    finding = SymbolFinding(
        name="TypedAlertResource.create_tenant_alert",
        kind="method",
        status=SymbolStatus.VERIFIED_PRESENT,
        evidence="static-source",
        location="resources/typed.py:12",
        signature="create_tenant_alert(alert_data)",
        **fields,  # type: ignore[arg-type]
    )
    return ConsumptionBrief(package="sdk", symbols=[finding])


@pytest.mark.unit
class TestTheReachPathReachesAVerifiedSymbol:
    """C9: carried on the unverified finding only, which is backwards."""

    def test_a_verified_symbol_shows_its_path(self) -> None:
        """The case the reporter ran, and saw nothing for."""
        shown = _rendered(_verified(reached_by=("ModularClient().typed.alerts",)))

        assert "ModularClient().typed.alerts" in shown

    def test_the_json_channel_carries_it_too(self) -> None:
        """#16's rule: a fact reaches both channels or neither."""
        brief = _verified(reached_by=("ModularClient().typed.alerts",))

        assert brief.symbols[0].model_dump()["reached_by"] == (
            "ModularClient().typed.alerts",
        )

    def test_the_root_names_its_class(self) -> None:
        """`modularclient.` left a reader guessing what it was."""
        shown = _rendered(_verified(reached_by=("ModularClient().typed.alerts",)))

        assert "modularclient.typed" not in shown


@pytest.mark.unit
class TestTheRowAgreesWithTheLineBelowIt:
    """C12: `unverified · not-in-source` above "here is where it is"."""

    def test_a_member_lookup_does_not_read_as_a_contradiction(self) -> None:
        """Both halves were true of the NAME and read as a conflict."""
        brief = ConsumptionBrief(
            package="sdk",
            symbols=[
                SymbolFinding(
                    name="create_tenant_alert",
                    status=SymbolStatus.UNVERIFIED,
                    evidence="not-in-source",
                    member_owners=("AlertResource.create_tenant_alert",),
                )
            ],
        )

        shown = _rendered(brief)

        assert "declared on a class" in shown
        assert "unverified" not in shown.split("declared on a class")[0][-80:]

    def test_a_name_with_no_owners_still_reads_unverified(self) -> None:
        """The honest answer where nothing was found survives."""
        brief = ConsumptionBrief(
            package="sdk",
            symbols=[
                SymbolFinding(
                    name="definitely_absent",
                    status=SymbolStatus.UNVERIFIED,
                    evidence="not-in-source",
                )
            ],
        )

        assert "unverified" in _rendered(brief)


@pytest.mark.unit
class TestRoutingSaysWhichMemberMatched:
    """C11: a class was listed with no indication of why."""

    def test_the_matched_member_is_named(self) -> None:
        """The method name was what the reader was searching for."""
        shown = _rendered(_verified(matched_member="create_tenant_alert"))

        assert "matched create_tenant_alert" in shown

    def test_an_entry_matching_on_its_own_name_says_nothing_extra(self) -> None:
        """Noise on every row would be worse than the gap."""
        shown = _rendered(_verified())

        assert "matched" not in shown


@pytest.mark.unit
class TestTheStepDetailSaysWhatItEstablished:
    """C12's other half, which the table row fix did not cover.

    The resolve step reported `finding.evidence` verbatim, so a
    lookup that found the declaring classes printed "not-in-source"
    two lines under the answer naming them. Both statements are true
    of the NAME; reading them together reads as a contradiction, and
    the reporter filed the row and the step line as one item. Only
    the row was fixed.
    """

    def test_a_member_lookup_reports_what_was_found(self) -> None:
        """Not the evidence value, which says nothing useful here."""
        settled = _settled(
            SymbolFinding(
                name="create_tenant_alert",
                evidence="not-in-source",
                member_owners=(
                    "AlertResource.create_tenant_alert",
                    "TypedAlertResource.create_tenant_alert",
                ),
            )
        )

        assert settled == "no module-level definition; declared on 2 classes"

    def test_one_owner_is_not_pluralised(self) -> None:
        """A line that says "1 classes" reads as generated."""
        settled = _settled(
            SymbolFinding(
                name="only_here",
                evidence="not-in-source",
                member_owners=("Holder.only_here",),
            )
        )

        assert settled == "no module-level definition; declared on 1 class"

    def test_near_matches_are_reported_as_such(self) -> None:
        """A query that found nothing, with somewhere to go next."""
        settled = _settled(
            SymbolFinding(
                name="tenant alert",
                evidence="not-in-source",
                near_matches=("AlertResource.create_tenant_alert",),
            )
        )

        assert "near matches offered" in settled

    def test_a_plain_miss_still_reports_its_evidence(self) -> None:
        """Nothing was established, so the evidence is what there is."""
        settled = _settled(SymbolFinding(name="absent", evidence="not-in-source"))

        assert settled == "not-in-source"

    def test_a_found_symbol_reports_its_evidence(self) -> None:
        """The ordinary path is untouched."""
        settled = _settled(SymbolFinding(name="Greeter", evidence="static-source"))

        assert settled == "static-source"
