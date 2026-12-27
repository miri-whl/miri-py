"""Run all active checks against a wheel, producing a full outcome set.

Skip semantics are data-driven from the canonical definitions' `requirements`
field (never hardcoded): a capability the linter lacks skips the check with
the standard's fixed reason — network → network_unavailable, previous-release
→ previous_release_unavailable, execution → execution_disabled — forfeited and
reported. Checks with satisfied requirements but no implementation yet skip as
execution_disabled; per the standard, skipping a static check is
non-conforming behavior, which is exactly what the report should say during
rollout.
"""

from __future__ import annotations

from collections.abc import Collection
from typing import TYPE_CHECKING, Final

from pydantic import BaseModel, ConfigDict

from ..artifact import ArtifactContext
from .findings import CheckOutcome, SkipReason
from .models import Requirement
from .policy import get_policy
from .registry import CheckRegistry
from .rules import get_rules

if TYPE_CHECKING:
    from ..operators.cli_subject import CliSubject

REQUIREMENT_SKIP_REASONS: Final[dict[Requirement, SkipReason]] = {
    Requirement.NETWORK: SkipReason.NETWORK_UNAVAILABLE,
    Requirement.PREVIOUS_RELEASE: SkipReason.PREVIOUS_RELEASE_UNAVAILABLE,
    Requirement.EXECUTION: SkipReason.EXECUTION_DISABLED,
}

#: The blocker for a check the rule set has no implementation for. It
#: names the check because the report lists outcomes by id and a blocker
#: read out of context should still say what it is about.
NO_IMPLEMENTATION: Final[str] = (
    "no implementation is registered for {check_id} in this linter's rule set"
)


class LinterCapabilities(BaseModel):
    """Which operating capabilities this run has beyond static analysis.

    Defaults are the offline, no-execution posture — the safest mode and the
    one the standard's requirements field is designed around.

    Attributes:
        network: Live external endpoints may be contacted.
        previous_release: The prior release's artifact/metadata is available.
        execution: Artifact code may be executed (child process with the
            caller's privileges — not a security boundary).
    """

    model_config = ConfigDict(frozen=True)

    network: bool = False
    previous_release: bool = False
    execution: bool = False

    def with_previous_release(self) -> LinterCapabilities:
        """These capabilities, with a previous release available.

        Named here so a caller never spells the field as a string in
        `model_copy(update=...)`, which no type checker reads.

        Returns:
            The same capabilities with `previous_release` on.
        """
        return self.model_copy(update={"previous_release": True})

    def satisfies(self, requirement: Requirement) -> bool:
        """Whether this run provides the given capability.

        Args:
            requirement: A standard-declared requirement.

        Returns:
            True when the corresponding capability is enabled.
        """
        return {
            Requirement.NETWORK: self.network,
            Requirement.PREVIOUS_RELEASE: self.previous_release,
            Requirement.EXECUTION: self.execution,
        }[requirement]


def run_checks(
    context: ArtifactContext,
    registry: CheckRegistry,
    capabilities: LinterCapabilities | None = None,
) -> list[CheckOutcome]:
    """Execute every active check against one artifact.

    The engine loop, family-agnostic since Stage B2: the artifact
    arrives as a built context (each family constructs its own — see
    miri_py's `run_wheel_checks`), and everything else is data.

    Args:
        context: The artifact under analysis, behind the protocol.
        registry: The vendored check definitions.
        capabilities: This run's operating capabilities; defaults to
            the offline, no-execution posture.

    Returns:
        One outcome per active check — passes, failures with graded
        violations, and skips with standard reasons.
    """
    capabilities = capabilities or LinterCapabilities()
    rule_set = get_rules()
    # Checks with a normative offline fallback are handed to their
    # implementation even when a capability is missing — the full
    # precedence-rule rationale lives with the data, in the family's
    # policy/capabilities.yaml.
    offline_fallbacks = get_policy().offline_fallbacks
    outcomes: list[CheckOutcome] = []
    policy = get_policy()
    for definition in registry.active():
        # The condition first (0.5.0's precedence rule): a declaration in
        # the artifact that takes the check out of scope settles it, and
        # the capability is then irrelevant.
        exclusion = policy.exclusion_for(definition.id, context)
        if exclusion:
            outcomes.append(CheckOutcome.excluded(definition, exclusion))
            continue
        unsatisfied = [
            requirement
            for requirement in definition.requirements
            if not capabilities.satisfies(requirement)
        ]
        implementation = rule_set.implementation_for(definition.id)
        if unsatisfied and definition.id not in offline_fallbacks:
            outcomes.append(
                CheckOutcome.skipped(
                    definition, REQUIREMENT_SKIP_REASONS[unsatisfied[0]]
                )
            )
        elif implementation is None:
            # An implementation-coverage forfeit, and it used to report
            # as EXECUTION_DISABLED — which renders "re-run with
            # --execute" for a check no amount of re-running assesses.
            # The blocker names the gap, because the schema requires an
            # uncovered check to be a work item rather than a fog.
            outcomes.append(
                CheckOutcome.unimplemented(
                    definition, blocker=NO_IMPLEMENTATION.format(check_id=definition.id)
                )
            )
        else:
            outcomes.append(implementation(context, definition))
    return outcomes


def run_family_checks(
    family: str,
    subject: CliSubject | None = None,
    only: Collection[str] | None = None,
) -> list[CheckOutcome]:
    """Execute one non-primary family against a subject.

    The cli family (and later surface/consumer) is behavioural: rules
    invoke the subject rather than opening an artifact. A check with no
    rule yet reports skipped with its weight forfeited — coverage is
    visible, never silently passed.

    Args:
        family: The family name as configuration declares it.
        subject: The program to judge; the family's configured one when
            None. Every rule receives it as its context, so it answers
            `--describe` once for the whole run. It also carries what the
            run was given: the previous release's `--describe`, and
            whether the judge may reach the network.
        only: The checks to run, such as a conformance profile's; every
            check in the family when None. A check left out runs nothing
            and reports nothing.

    Returns:
        One outcome per check run, in id order.
    """
    from ..operators.cli_subject import CliSubject as Subject
    from .families import CheckTarget, checks_for
    from .rules import get_family_rules

    definitions = checks_for(CheckTarget(family)).checks
    rule_set = get_family_rules(family)
    context = subject or Subject.configured(family)
    # What the run was given decides what it can judge: a check that
    # needs the previous release, or the judge's own network, forfeits
    # without them, named by the standard's reason, whether or not a rule
    # exists. The subject's own network use is the subject's business.
    capabilities = LinterCapabilities(
        network=context.network, previous_release=context.previous is not None
    )
    outcomes: list[CheckOutcome] = []
    for check_id in sorted(definitions):
        if only is not None and check_id not in only:
            continue
        definition = definitions[check_id]
        implementation = rule_set.implementation_for(check_id)
        unsatisfied = [
            requirement
            for requirement in definition.requirements
            if not capabilities.satisfies(requirement)
        ]
        if unsatisfied:
            outcomes.append(
                CheckOutcome.skipped(
                    definition, REQUIREMENT_SKIP_REASONS[unsatisfied[0]]
                )
            )
        elif implementation is None:
            outcomes.append(
                CheckOutcome.unimplemented(
                    definition, blocker=NO_IMPLEMENTATION.format(check_id=check_id)
                )
            )
        else:
            outcomes.append(implementation(context, definition))
    return outcomes
