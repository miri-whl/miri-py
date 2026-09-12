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

from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict

from .bindings import get_bindings
from .constants import (
    CHECK_ID_GRACE_PERIOD,
    CHECK_ID_MIGRATION_GUIDE,
    CHECK_ID_NO_SILENT_REMOVALS,
    CHECK_ID_PUBLISH_ATTESTATIONS,
    CHECK_ID_RUNTIME_WARNINGS,
)
from .context import WheelContext
from .findings import CheckOutcome, SkipReason
from .models import Requirement
from .registry import CheckRegistry

REQUIREMENT_SKIP_REASONS: Final[dict[Requirement, SkipReason]] = {
    Requirement.NETWORK: SkipReason.NETWORK_UNAVAILABLE,
    Requirement.PREVIOUS_RELEASE: SkipReason.PREVIOUS_RELEASE_UNAVAILABLE,
    Requirement.EXECUTION: SkipReason.EXECUTION_DISABLED,
}

# Checks that decide for themselves when a capability is missing, rather
# than taking a blanket requirement skip.
#
# 0.5.0's precedence rule: where a check is both conditional and
# capability-gated, EVALUATE THE CONDITION FIRST. A condition that
# provably does not apply excludes the check and the capability is
# irrelevant; only a condition that applies, or cannot be settled, is a
# forfeit. The runner cannot make that call — establishing the condition
# is the implementation's work — so for these it hands the check over
# and lets the returned `skip_reason` say which it was.
#
# The distinction is not academic: an exclusion says the obligation did
# not exist, a forfeit says nobody checked, and a forfeited MUST leaves
# conformance `undetermined`. Skipping these at the runner reported
# ignorance where the linter could have established scope.
#
# - 009 applies the standard's offline fallback (absent guide offline →
#   condition-not-applicable) per the check-requirements response §2.
# - 030 and 034 ask the index whether any prior release exists. An index
#   that answers "none" settles the condition; an unreachable one does
#   not, and they forfeit.
# - 035 is not applicable to a wheel that marks nothing deprecated,
#   which is decidable statically and does not need execution.
#
# - 005 excludes a private distribution, which has no public index to
#   host attestations, and forfeits a public one it cannot reach. It was
#   held out of this set while its implementation reported an
#   unreachable index as a VIOLATION; gating it here masked that rather
#   than fixing it, and the implementation is what changed.
#
# All five dual-flagged checks now decide for themselves, which is what
# the precedence rule asks for.
NORMATIVE_OFFLINE_FALLBACKS: Final[frozenset[str]] = frozenset(
    {
        CHECK_ID_PUBLISH_ATTESTATIONS,
        CHECK_ID_MIGRATION_GUIDE,
        CHECK_ID_NO_SILENT_REMOVALS,
        CHECK_ID_GRACE_PERIOD,
        CHECK_ID_RUNTIME_WARNINGS,
    }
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
    wheel_path: Path,
    registry: CheckRegistry,
    capabilities: LinterCapabilities | None = None,
    previous_wheel_path: Path | None = None,
    previous_wheel_paths: list[Path] | None = None,
) -> list[CheckOutcome]:
    """Execute every active check against the wheel at ``wheel_path``.

    Args:
        wheel_path: Path to the wheel archive to lint.
        registry: The vendored check definitions.
        capabilities: This run's operating capabilities; defaults to the
            offline, no-execution posture.
        previous_wheel_path: The prior release's wheel, enabling the
            previous-release capability for silent-removal detection.
        previous_wheel_paths: Ordered prior releases, newest first; two or
            more enable the grace-period check (034). Supersedes
            previous_wheel_path when given.

    Returns:
        One outcome per active check — passes, failures with graded
        violations, and skips with standard reasons.
    """
    capabilities = capabilities or LinterCapabilities()
    chain_paths = previous_wheel_paths or (
        [previous_wheel_path] if previous_wheel_path is not None else []
    )
    if chain_paths and capabilities.previous_release is False:
        capabilities = capabilities.model_copy(update={"previous_release": True})
    previous_chain: WheelContext | None = None
    for chain_path in reversed(chain_paths):
        previous_chain = WheelContext(chain_path, previous_wheel=previous_chain)
    context = WheelContext(
        wheel_path,
        previous_wheel=previous_chain,
        network_allowed=capabilities.network,
    )
    bindings = get_bindings(registry)
    outcomes: list[CheckOutcome] = []
    for definition in registry.active():
        unsatisfied = [
            requirement
            for requirement in definition.requirements
            if not capabilities.satisfies(requirement)
        ]
        implementation = bindings.get(definition.id)
        if unsatisfied and definition.id not in NORMATIVE_OFFLINE_FALLBACKS:
            outcomes.append(
                CheckOutcome.skipped(
                    definition, REQUIREMENT_SKIP_REASONS[unsatisfied[0]]
                )
            )
        elif implementation is None:
            outcomes.append(
                CheckOutcome.skipped(definition, SkipReason.EXECUTION_DISABLED)
            )
        else:
            outcomes.append(implementation(context, definition))
    return outcomes
