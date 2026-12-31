"""The records of a brief answer questions about their own fields."""

import pytest

from miri_framework.consume.models import (
    ConsumptionBrief,
    LifecycleFacts,
    ReachRoot,
    StepOutcome,
    SymbolFinding,
)
from miri_framework.consume.pointers import DeclaredPointer
from miri_framework.consume.testing_models import TestPattern as ShippedPattern
from miri_framework.consume.urls import GuardedUrl
from miri_framework.consume.vocabulary import StepStatus

pytestmark = pytest.mark.unit

SUCCESSOR = "pkg:pypi/new"


@pytest.mark.parametrize(
    ("status", "shown"),
    [(StepStatus.PERFORMED, "note"), (StepStatus.SKIPPED, "")],
)
def test_a_skipped_step_shows_no_detail(status: StepStatus, shown: str) -> None:
    """The skip reason already says what there is to say.

    Args:
        status: What happened at the step.
        shown: The note printed under it.
    """
    assert StepOutcome(status=status, detail="note").shown_detail() == shown


@pytest.mark.parametrize(
    ("facts", "concern"),
    [
        (LifecycleFacts(), False),
        (LifecycleFacts(status="active"), False),
        (LifecycleFacts(status="Active"), False),
        (LifecycleFacts(status="eol"), True),
        (LifecycleFacts(status="active", replacement=SUCCESSOR), True),
    ],
)
def test_what_raises_a_concern(facts: LifecycleFacts, concern: bool) -> None:
    """A successor or an ended status does; silence and `active` don't.

    Args:
        facts: What the package declares.
        concern: Whether every reader must see it.
    """
    assert facts.raises_concern() is concern
    assert ConsumptionBrief(lifecycle=facts).shows_lifecycle() is concern
    assert ConsumptionBrief(lifecycle=facts, lifecycle_read=True).shows_lifecycle()


def test_a_redirection_needs_a_successor() -> None:
    """A namespace flag with no successor redirects nobody."""
    assert not LifecycleFacts(replacement_namespace_differs=True).redirects_elsewhere()
    assert not LifecycleFacts(replacement=SUCCESSOR).redirects_elsewhere()
    assert LifecycleFacts(
        replacement=SUCCESSOR, replacement_namespace_differs=True
    ).redirects_elsewhere()


def test_advisories_are_withheld_only_when_there_are_some() -> None:
    """A dispute over a package that declared none withholds nothing."""
    declared = LifecycleFacts(advisory_sources=[GuardedUrl.guard("https://osv.dev/x")])

    assert ConsumptionBrief(
        identity_disputed=True, lifecycle=declared
    ).withholds_advisories()
    assert not ConsumptionBrief(lifecycle=declared).withholds_advisories()
    assert not ConsumptionBrief(identity_disputed=True).withholds_advisories()


@pytest.mark.parametrize(("total", "cut"), [(0, False), (2, False), (3, True)])
def test_a_list_is_cut_when_the_total_is_higher(total: int, cut: bool) -> None:
    """Naming every match is not a cut, and nor is a missing total.

    Args:
        total: How many matched in all.
        cut: Whether two names are fewer than that.
    """
    brief = ConsumptionBrief(
        patterns_naming_query=["a", "b"], patterns_naming_total=total
    )
    finding = SymbolFinding(near_matches=("a", "b"), near_matches_total=total)

    assert brief.patterns_were_cut() is cut
    assert finding.near_matches_were_cut() is cut


def test_near_matches_give_way_to_a_known_owner() -> None:
    """Naming the class that declares it beats offering similar names."""
    assert SymbolFinding(near_matches=("a",)).offers_near_matches()
    assert not SymbolFinding().offers_near_matches()
    assert not SymbolFinding(
        near_matches=("a",), member_owners=("Holder.a",)
    ).offers_near_matches()


def test_one_definition_is_not_several() -> None:
    """Two are, and none or one are not."""
    assert [
        SymbolFinding(definitions=count).has_several_definitions() for count in range(3)
    ] == [False, False, True]


def test_a_miss_with_no_evidence_is_unresolvable() -> None:
    """The step never prints an empty line."""
    assert SymbolFinding().established() == "unresolvable"


@pytest.mark.parametrize(
    ("declared", "confined"),
    [("pkg/a.py", True), ("", False), ("../../etc/passwd", False)],
)
def test_only_a_path_inside_the_package_is_confined(
    declared: str, confined: bool
) -> None:
    """An undeclared path is no fault, and there is nothing to repeat.

    Args:
        declared: The path the index gives.
        confined: Whether it may be shown.
    """
    assert DeclaredPointer.classify(declared).is_confined() is confined


def test_labels_fall_back_to_the_name() -> None:
    """The fuller wording wins where there is one."""
    assert ReachRoot(name="Client", signature="Client(url)").label() == "Client(url)"
    assert ReachRoot(name="Client").label() == "Client"
    assert ShippedPattern(identifier="tp-1", name="ping").label() == "tp-1"
    assert ShippedPattern(name="ping").label() == "ping"
