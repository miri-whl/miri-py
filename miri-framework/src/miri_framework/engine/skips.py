"""Why a check did not run, and what that costs the score.

The reasons are the standard's closed set. Each one says whether the
check leaves the score or forfeits its weight, which words a report uses
for it, and which flag would let the check run.
"""

from __future__ import annotations

from enum import Enum
from typing import Final

from .models import Requirement

# How a skipped check reads in a report.
NOT_APPLICABLE_TEXT: Final[str] = "not applicable"
NOT_ASSESSED_TEXT: Final[str] = "not assessed"
NOT_IMPLEMENTED_TEXT: Final[str] = (
    "not assessed — this linter implements no check for it"
)
INCOMPARABLE_TEXT: Final[str] = (
    "not assessed — what was supplied could not answer the comparison"
)


class SkipReason(str, Enum):
    """Why a check did not execute, with its conformance-scoring treatment.

    An EXCLUSION (`condition_not_applicable`) leaves both sums: the weight
    enters neither `earned` nor `effective_denominator`, so the score reads
    as though the check did not exist. A FORFEIT (the capability reasons,
    and `not_implemented`) leaves the denominator in place and earns
    nothing, which is what makes a forfeited MUST `undetermined`.

    This said excluded checks "score their full weight automatically",
    which describes a different model and an inflating one: adding weight
    to both sums moves the ratio toward 100, where removing it from both
    is neutral. `ConformanceScore` has always done the latter, and a
    measured run confirms it — 100 total, 28 excluded, 16 forfeited, and
    an `effective_denominator` of exactly 56. The sentence was read as
    normative in an exchange with the standard body and produced a false
    report of credited weight, so it is corrected rather than deleted.
    """

    CONDITION_NOT_APPLICABLE = "condition_not_applicable"
    PREVIOUS_RELEASE_UNAVAILABLE = "previous_release_unavailable"
    #: A FORFEIT, added at 0.8.0: the inputs a comparison needed were
    #: SUPPLIED and could not support it, which is not the same as
    #: their being unavailable. A pre-Miri predecessor carrying no
    #: metadata, or an empty delta measured over an index whose
    #: collisions make it meaningless (MIRI-PY-043). We asked for it
    #: because we were emitting PREVIOUS_RELEASE_UNAVAILABLE knowingly
    #: for want of a right answer, and that states something false: the
    #: release was supplied and was readable.
    COMPARISON_NOT_POSSIBLE = "comparison_not_possible"
    NETWORK_UNAVAILABLE = "network_unavailable"
    EXECUTION_DISABLED = "execution_disabled"
    #: An implementation-COVERAGE forfeit: this linter ships no
    #: verification for the check. Distinct in kind from the three
    #: capability forfeits above, which describe the RUN — no flag
    #: recovers this one, and the engine reported it as
    #: EXECUTION_DISABLED, so a reader was told to "re-run with
    #: --execute" for a check no amount of re-running would assess. The
    #: wire has permitted this value all along; we simply never sent it.
    NOT_IMPLEMENTED = "not_implemented"

    @classmethod
    def for_missing(cls, requirement: Requirement) -> SkipReason:
        """The reason the standard fixes for a capability a run lacks.

        Args:
            requirement: What the check needs and the run doesn't have.

        Returns:
            The reason to skip with.
        """
        return REQUIREMENT_SKIP_REASONS[requirement]

    @property
    def forfeits_weight(self) -> bool:
        """Whether the check's weight is lost from the conformance score.

        Returns:
            True for every reason except condition_not_applicable, which
            scores full weight per the checklist.
        """
        return self is not SkipReason.CONDITION_NOT_APPLICABLE

    def describe(self, detail: str = "") -> str:
        """Why the check did not run, for a person reading a report.

        Two renderers said this differently about the same outcome. The
        PDF said "not applicable" and "not assessed — re-run with
        --network"; the terminal table printed the enum value with its
        underscores swapped for spaces, giving "condition not
        applicable" and "network" — the raw vocabulary, and no mention
        of the flag that would answer it. The reason knows.

        Args:
            detail: What the run still needs, where the flag alone would
                tell the reader to do what they just did.

        Returns:
            "not applicable" when the check had nothing to examine, and
            otherwise what to re-run with.
        """
        if self is SkipReason.CONDITION_NOT_APPLICABLE:
            return NOT_APPLICABLE_TEXT
        if self is SkipReason.COMPARISON_NOT_POSSIBLE:
            # No flag recovers this one either, and for the opposite
            # reason to NOT_IMPLEMENTED: the inputs arrived, and they
            # cannot settle the question. Re-running with more of them
            # changes nothing.
            return INCOMPARABLE_TEXT
        if self is SkipReason.NOT_IMPLEMENTED:
            # Says whose gap it is. Every other reason describes the run
            # or the artifact; this one describes us, and a reader who
            # cannot tell the difference will go looking for a flag.
            return NOT_IMPLEMENTED_TEXT
        flag = self.recovery_flag
        if flag:
            return f"{NOT_ASSESSED_TEXT} — {detail or f're-run with {flag}'}"
        return self.name.lower().replace("_", " ")

    @property
    def recovery_flag(self) -> str:
        """The `miri score` flag that would let the check run.

        The PDF renderer held this as an `ENVIRONMENTAL_SKIP_FLAGS`
        dict keyed by the reason's wire string, so a renamed reason
        would have dropped its flag and rendered the raw reason with
        its underscores swapped for spaces.

        Returns:
            The flag, or "" for a reason no flag recovers — a check
            whose trigger is simply absent has nothing to enable.
        """
        if self is SkipReason.NETWORK_UNAVAILABLE:
            return "--network"
        if self is SkipReason.EXECUTION_DISABLED:
            return "--execute"
        if self is SkipReason.PREVIOUS_RELEASE_UNAVAILABLE:
            return "--previous-release"
        return ""


REQUIREMENT_SKIP_REASONS: Final[dict[Requirement, SkipReason]] = {
    Requirement.NETWORK: SkipReason.NETWORK_UNAVAILABLE,
    Requirement.PREVIOUS_RELEASE: SkipReason.PREVIOUS_RELEASE_UNAVAILABLE,
    Requirement.EXECUTION: SkipReason.EXECUTION_DISABLED,
}
