"""The engine's records answer questions about their own fields."""

from __future__ import annotations

from typing import Final

import pytest

from miri_framework.artifact import ArtifactContext
from miri_framework.engine import CheckOutcome, get_registry
from miri_framework.engine.findings import SkipReason
from miri_framework.engine.models import CheckDefinition, Requirement
from miri_framework.engine.policy import CheckPolicy, DeclaredExclusion
from miri_framework.engine.rules import OPERATOR_NATIVE, Rule, RuleSet
from miri_framework.engine.runner import LinterCapabilities
from miri_framework.json_types import JsonObject

pytestmark = pytest.mark.unit

CORE: Final[str] = "MIRI-PY-001"
OTHER: Final[str] = "MIRI-PY-002"
WEIGHT: Final[int] = 8


class _Artifact(ArtifactContext):
    """An artifact whose every document declares one kind."""

    def __init__(self, kind: str) -> None:
        """Set the kind.

        Args:
            kind: The `artifact_kind` it declares.
        """
        self.kind = kind

    def document(self, basename: str) -> tuple[JsonObject | None, str | None]:
        """The declaration, whichever document is asked for.

        Args:
            basename: The document's name.

        Returns:
            The document, and no problem reading it.
        """
        return {"artifact_kind": self.kind}, None


def _definition(*requirements: Requirement) -> CheckDefinition:
    """A check asking for some capabilities.

    Args:
        *requirements: What it needs, in the order the definition lists them.

    Returns:
        The definition.
    """
    return (
        get_registry().get(CORE).model_copy(update={"requirements": list(requirements)})
    )


@pytest.mark.parametrize(
    ("reason", "excluded"),
    [(reason, reason is SkipReason.CONDITION_NOT_APPLICABLE) for reason in SkipReason],
)
def test_a_skip_is_excluded_or_forfeited(reason: SkipReason, excluded: bool) -> None:
    """Never both, and only an absent condition excludes.

    Args:
        reason: Why the check did not run.
        excluded: Whether it leaves the score instead of forfeiting.
    """
    unimplemented = reason is SkipReason.NOT_IMPLEMENTED
    outcome = CheckOutcome.skipped(
        _definition(), reason, blocker="a tool" if unimplemented else ""
    )

    assert outcome.is_excluded() is excluded
    assert outcome.is_forfeited() is not excluded
    assert outcome.is_unimplemented() is unimplemented
    assert outcome.earned_weight(WEIGHT) == outcome.assessable_weight(WEIGHT) == 0


def test_only_a_pass_earns() -> None:
    """A failure is assessed and earns nothing; a tier earns its share."""
    failed = CheckOutcome.failed(_definition(), [])
    partial = CheckOutcome.passed(_definition()).model_copy(
        update={"earned_share": 0.25, "assessable_share": 0.5}
    )

    assert not failed.is_excluded() and not failed.is_forfeited()
    assert (failed.earned_weight(WEIGHT), failed.assessable_weight(WEIGHT)) == (0, 8)
    assert (partial.earned_weight(WEIGHT), partial.assessable_weight(WEIGHT)) == (2, 4)


def test_a_run_names_the_first_capability_it_lacks() -> None:
    """In the definition's order, passing over the ones it has."""
    definition = _definition(Requirement.NETWORK, Requirement.EXECUTION)

    assert definition.needs(Requirement.NETWORK)
    assert not definition.needs(Requirement.PREVIOUS_RELEASE)
    assert [
        LinterCapabilities(network=network, execution=execution).reason_to_skip(
            definition
        )
        for network, execution in ((False, False), (True, False), (True, True))
    ] == [SkipReason.NETWORK_UNAVAILABLE, SkipReason.EXECUTION_DISABLED, None]


@pytest.mark.parametrize("requirement", list(Requirement))
def test_every_requirement_has_a_reason(requirement: Requirement) -> None:
    """A capability without one would crash the run that lacks it.

    Args:
        requirement: One capability of the standard's set.
    """
    assert SkipReason.for_missing(requirement).recovery_flag


def test_the_policy_answers_about_one_check() -> None:
    """Each list is asked by name."""
    policy = CheckPolicy(
        core_profile=frozenset({CORE}),
        offline_fallbacks=frozenset({CORE}),
        metadata_artifact_checks=frozenset({CORE}),
    )

    assert policy.is_core(CORE) and not policy.is_core(OTHER)
    assert policy.has_offline_fallback(CORE) and not policy.has_offline_fallback(OTHER)
    assert policy.judges_metadata(CORE) and not policy.judges_metadata(OTHER)


def test_a_declaration_excludes_only_the_checks_it_lists() -> None:
    """And only on an artifact that makes the declaration."""
    exclusion = DeclaredExclusion(
        document="lifecycle.json",
        field="artifact_kind",
        equals="tool",
        reason="a tool",
        checks=frozenset({CORE}),
    )

    assert exclusion.excludes(CORE, _Artifact("tool"))
    assert not exclusion.excludes(OTHER, _Artifact("tool"))
    assert not exclusion.excludes(CORE, _Artifact("library"))


def test_only_a_native_rule_names_a_function() -> None:
    """A declarative rule has no binding to read."""

    def implementation(
        _context: ArtifactContext, definition: CheckDefinition
    ) -> CheckOutcome:
        """Pass whatever it is given.

        Args:
            _context: The artifact.
            definition: The check.

        Returns:
            A pass.
        """
        return CheckOutcome.passed(definition)

    native = Rule(CORE, OPERATOR_NATIVE, implementation, "a.yaml", "pkg.mod:check_it")
    declarative = Rule(OTHER, "cli.invoke", implementation, "b.yaml")

    assert native.native_function() == "check_it"
    assert declarative.native_function() == ""
    assert RuleSet({CORE: native, OTHER: declarative}).native_bindings() == {
        "check_it": CORE
    }
