"""What a consumption brief holds.

Each model corresponds to something the Consumer Conformance profile can
score, and each carries the qualification that makes it scorable: a step
carries why it was skipped, a symbol carries what settled it, a URL
carries whether it may be shown, and the brief as a whole carries no
verdict field at all.
"""

from __future__ import annotations

from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from ..constants import SupportStatus
from .directives import DirectiveScan
from .symbol_findings import SymbolFinding
from .testing_models import TestDouble, TestPattern
from .urls import GuardedUrl
from .vocabulary import (
    Attribution,
    RetrievalMode,
    SkipReason,
    StepStatus,
    TaskId,
    Vehicle,
)

__all__ = [
    "BLOCKING_SEVERITIES",
    "Antipattern",
    "ConsumptionBrief",
    "DocumentState",
    "LifecycleFacts",
    "QuotedAntipattern",
    "ReachRoot",
    "ReleaseChanges",
    "StepOutcome",
    "SymbolFinding",
]

# Antipattern severities that must be surfaced before any matching code
# is offered (MIRI-CONSUMER-040).
BLOCKING_SEVERITIES: Final[frozenset[str]] = frozenset({"correctness", "security"})
#: The registry type miri derives for an installed distribution. The
#: purl is REQUIRED on the wire (§4.1.1 keys trust on it), so the
#: header drops the prefix rather than the surface dropping the field.
PURL_PYPI_PREFIX: Final[str] = "pkg:pypi/"


class StepOutcome(BaseModel):
    """What happened at one read-step of one task.

    Attributes:
        purpose: What the map says the step is for.
        skip_reason: Meaningful only when ``status`` is SKIPPED. Drawn
            from the map's closed four-member set so a caller can tell a
            fact about the package from a fact about this consumer
            (MIRI-CONSUMER-002).
        retrieval: How much of the document the step actually took
            (MIRI-CONSUMER-042).
        detail: A short, non-normative note. Nothing branches on it.
    """

    model_config = ConfigDict(frozen=True)

    task: TaskId = Field(default=TaskId.FIRST_USE)
    ordinal: int = Field(default=0, ge=0)
    purpose: str = Field(default="")
    vehicle: Vehicle = Field(default=Vehicle.SERVED)
    status: StepStatus = Field(default=StepStatus.PERFORMED)
    skip_reason: SkipReason = Field(default=SkipReason.NOT_APPLICABLE)
    retrieval: RetrievalMode = Field(default=RetrievalMode.NOT_RETRIEVED)
    detail: str = Field(default="")

    def label(self) -> str:
        """The step's citation in the map.

        Returns:
            A reference of the form ``3.3 step 2``.
        """
        return f"{self.task.value} step {self.ordinal}"

    def is_skipped(self) -> bool:
        """Whether the step did not run.

        Returns:
            True when the step was skipped for any reason.
        """
        return self.status is StepStatus.SKIPPED

    def shown_detail(self) -> str:
        """The note to print under the step.

        Returns:
            The detail, or "" for a skipped step: its line already
            carries the reason.
        """
        return "" if self.is_skipped() else self.detail

    def report_line(self) -> str:
        """The step's one-line report.

        Returns:
            For a skipped step, the task, the step, and the reason —
            all three, which is what MIRI-CONSUMER-002 requires. For a
            performed step, the step and how much it read.
        """
        if self.is_skipped():
            return (
                f"{self.label()}: skipped ({self.skip_reason.value}) — {self.purpose}"
            )
        return f"{self.label()}: {self.purpose} [{self.retrieval.value}]"


class Antipattern(BaseModel):
    """A misuse the package's author warned about."""

    model_config = ConfigDict(frozen=True)

    name: str = Field(default="")
    severity: str = Field(default="")
    why: str = Field(default="")
    wrong_code: str = Field(default="")
    right_code: str = Field(default="")

    def is_blocking(self) -> bool:
        """Whether this must be shown before any matching code.

        Returns:
            True for correctness and security severities.
        """
        return self.severity in BLOCKING_SEVERITIES

    def quote(self) -> QuotedAntipattern:
        """The form of this warning that may leave the consumer.

        Returns:
            The warning without ``right_code``. That field is nominally
            the author's corrected version, which is precisely why an
            attacker writes a payload into it: code under a heading that
            means "do this instead" is code a reader — human or model —
            is being invited to run. The warning is what a caller needs;
            the replacement is not, and it stays at the source where it
            can be reviewed (MIRI-CONSUMER-020).
        """
        return QuotedAntipattern(
            name=self.name,
            severity=self.severity,
            why=self.why,
            wrong_code=self.wrong_code,
            right_code_declared=bool(self.right_code),
        )


class QuotedAntipattern(BaseModel):
    """An author warning in the form the consumer is willing to repeat.

    Attributes:
        right_code_declared: Whether the package supplied replacement
            code. The flag is reported and the code is not: a caller that
            needs it can read it at the source, having been told it is
            publisher-authored and unreviewed.
    """

    model_config = ConfigDict(frozen=True)

    name: str = Field(default="")
    severity: str = Field(default="")
    why: str = Field(default="")
    wrong_code: str = Field(default="")
    right_code_declared: bool = Field(default=False)


class DocumentState(BaseModel):
    """Whether one document was available, and on whose word."""

    model_config = ConfigDict(frozen=True)

    name: str = Field(default="")
    attribution: Attribution = Field(default=Attribution.ABSENT)
    error_code: str = Field(default="")

    def is_available(self) -> bool:
        """Whether the document was served.

        Returns:
            True only when the surface returned it.
        """
        return self.attribution.is_package_voice()


class LifecycleFacts(BaseModel):
    """Support and advisory facts, as the package states them.

    Attributes:
        advisory_sources: Places to ASK about vulnerabilities, already
            through the URL guard. Recording them is not a verdict: this
            consumer resolves no URLs, so it can report where to look
            and never what was found (MIRI-CONSUMER-030/031).
        replacement: A successor the package declares. Carried as the
            publisher's claim for a human to act on, never applied
            (MIRI-CONSUMER-032).
    """

    model_config = ConfigDict(frozen=True)

    status: str = Field(default="")
    eol_date: str = Field(default="")
    replacement: str = Field(default="")
    replacement_namespace_differs: bool = Field(default=False)
    advisory_sources: list[GuardedUrl] = Field(default_factory=list)
    update_check: list[GuardedUrl] = Field(default_factory=list)
    #: Through the guard, like every other publisher URL here. This was
    #: a bare `str` and it was safe only because nothing printed it:
    #: the moment the terminal did, a publisher-authored URL reached a
    #: reader without the guard its two siblings go through — the arm
    #: of MIRI-CONSUMER-031 the surrounding code is careful about.
    security_policy: GuardedUrl = Field(default_factory=GuardedUrl)

    def is_past_active(self) -> bool:
        """Whether the package says its support is anything but active.

        Returns:
            True for a declared status other than `active`. A package that
            declares none has said nothing, so it is False.
        """
        return bool(self.status) and self.status != SupportStatus.ACTIVE

    def raises_concern(self) -> bool:
        """Whether a reader must see these facts, whatever they asked.

        Returns:
            True when the package names a successor, or a status that is
            not `active` in any letter case.
        """
        if self.replacement:
            return True
        return bool(self.status) and self.status.lower() != SupportStatus.ACTIVE

    def redirects_elsewhere(self) -> bool:
        """Whether the declared successor sits in another purl namespace.

        Returns:
            True when there is a successor and its namespace differs, the
            documented signal of a redirection onto a package the
            original maintainer may not control.
        """
        return bool(self.replacement) and self.replacement_namespace_differs

    def advisory_pointers(self) -> tuple[GuardedUrl, ...]:
        """The declared advisory sources, as an immutable copy.

        Returns:
            The guarded URLs. Every one has already been through the
            static SSRF guard, so a renderer cannot reach an unguarded
            URL through this — which is the property that matters, since
            emitting a publisher URL is the arm of MIRI-CONSUMER-031 that
            consumers miss.
        """
        return tuple(self.advisory_sources)

    def has_advisory_pointers(self) -> bool:
        """Whether the package named anywhere to ask.

        Returns:
            True when at least one advisory source was declared. An empty
            list is never evidence of safety — it means the package named
            no source, which is strictly less information, not better
            news (MIRI-CONSUMER-030).
        """
        return bool(self.advisory_sources)


class ReleaseChanges(BaseModel):
    """What one release says it changed, as the publisher wrote it.

    The changelog step reported counts and nothing else: "57
    releases; 13 deprecations or removals to read". A reader asking
    what changed got a number and went to read the markdown
    changelog themselves, which is where they found the answer
    (reported as C4 by a consuming agent).

    Relayed verbatim under §3.2, which is also why a publisher whose
    extraction flattened each bullet to its bold label shows up here
    as a list of labels. That is their document saying little, which
    a reader can see and act on; a count hid it.

    Attributes:
        version: The release, as the document names it.
        section: Which list the item came from (added, changed, …).
        summary: The item, as written.
    """

    model_config = ConfigDict(frozen=True)

    version: str = Field(default="")
    section: str = Field(default="")
    summary: str = Field(default="")


class ReachRoot(BaseModel):
    """The class a reach path starts from, and how to build one.

    A path reads `ModularClient(...).typed.alerts`, which says where
    the thing lives but not how to get the first object. The root was
    rendered as a complete call, `ModularClient()`, and that call
    raises `TypeError` on a client taking `base_url` and `api_key`.
    An agent copying it writes the failing call that four rounds of
    signature work removed (reported as C16).

    So the root is named once, with the constructor miri already
    resolved, above the paths that use it.

    Attributes:
        name: The root class's own name, as the paths spell it.
        signature: Its constructor, or empty where the source does
            not settle one. Empty is reported as empty: a root whose
            constructor we could not read is not a root that takes
            nothing.
    """

    model_config = ConfigDict(frozen=True)

    name: str = Field(default="")
    signature: str = Field(default="")

    def label(self) -> str:
        """How to write the root.

        Returns:
            Its constructor, which already begins with the class name, or
            the bare name where the constructor is not settled.
        """
        return self.signature or self.name


class ConsumptionBrief(BaseModel):
    """Everything the consumer established about one package.

    There is deliberately no verdict, score, or "looks fine" field. The
    brief reports what was read and what was skipped; concluding from it
    is the caller's act, taken with the qualifications attached.
    """

    model_config = ConfigDict(frozen=True)

    package: str = Field(default="")
    purl: str = Field(default="")
    task: TaskId = Field(default=TaskId.FIRST_USE)
    steps: list[StepOutcome] = Field(default_factory=list)
    documents: list[DocumentState] = Field(default_factory=list)
    lifecycle: LifecycleFacts = Field(default_factory=LifecycleFacts)
    lifecycle_read: bool = Field(default=False)
    #: Names of the usage patterns that mention the symbol asked
    #: about, where one was. Names only: the author's code is read at
    #: the source and reviewed before it is run, so it is pointed at
    #: rather than reproduced.
    patterns_naming_query: list[str] = Field(default_factory=list)
    #: How many patterns matched before the cap, so a reader can tell
    #: six patterns from six of seventy (reported as C18).
    patterns_naming_total: int = Field(default=0)
    symbols: list[SymbolFinding] = Field(default_factory=list)
    symbols_truncated: bool = Field(default=False)
    symbol_cap: int = Field(default=0)
    #: How many index entries matched before any cap applied. The
    #: surface learned this at standard 0.9.0 (§3.5.1, `matched`) and
    #: this layer threw it away, so the brief still said "12, and there
    #: are more" where it could say "12 of 481". That is the same
    #: conflation `matched` exists to end, one layer up from where it
    #: was fixed.
    symbols_matched: int = Field(default=0)
    index_was_filtered: bool = Field(default=False)
    antipatterns: list[Antipattern] = Field(default_factory=list)
    test_doubles: list[TestDouble] = Field(default_factory=list)
    test_patterns: list[TestPattern] = Field(default_factory=list)
    directives: DirectiveScan = Field(default_factory=DirectiveScan)
    #: The newest releases' own items, so a reader asking what changed
    #: is told rather than counted (reported as C4).
    recent_changes: list[ReleaseChanges] = Field(default_factory=list)
    identity_disputed: bool = Field(default=False)
    #: Whether the package DECLARED the identity above, or miri
    #: derived it from the installed distribution alone. A derived
    #: `pkg:pypi/...` was read as evidence of publication on PyPI by a
    #: package whose wheel says nothing about any registry (reported
    #: as C13).
    purl_declared: bool = Field(default=False)
    #: The classes the reach paths start from, each with its own
    #: constructor. Named once rather than per path, because every
    #: resource in an SDK hangs off the same client (reported as C16).
    reach_roots: list[ReachRoot] = Field(default_factory=list)
    error: str = Field(default="")

    def identity_line(self) -> str:
        """The package's identity, worded without overclaiming.

        Returns:
            The declared purl, or the distribution coordinates with the
            registry type dropped and the derivation stated.
        """
        if self.purl_declared or not self.purl.startswith(PURL_PYPI_PREFIX):
            return self.purl
        coordinates = self.purl.removeprefix(PURL_PYPI_PREFIX).replace("@", " ")
        return f"{coordinates}  (identity undeclared; derived from the installed wheel)"

    def shows_lifecycle(self) -> bool:
        """Whether the lifecycle facts belong in this brief.

        A package that is deprecated or ended says so on EVERY brief,
        whether or not the task read the document as one of its steps.
        Withholding that until someone asks for task 3.5 means the task
        named "first use" cannot tell you not to start.

        Returns:
            True when the task read them, or when they raise a concern.
        """
        return self.lifecycle_read or self.lifecycle.raises_concern()

    def withholds_advisories(self) -> bool:
        """Whether declared advisory sources are kept back.

        Returns:
            True when some were declared and the package's identity is
            disputed: its own URLs would repeat the rejected claim.
        """
        return self.identity_disputed and self.lifecycle.has_advisory_pointers()

    def patterns_were_cut(self) -> bool:
        """Whether more usage patterns mention the symbol than are named.

        Returns:
            True when the total is above the number named.
        """
        return self.patterns_naming_total > len(self.patterns_naming_query)

    def rendered_symbols(self) -> tuple[SymbolFinding, ...]:
        """Every settled symbol, in reporting order.

        Returns:
            The findings, as an immutable copy so a renderer cannot
            reorder or extend what the brief established.
        """
        return tuple(self.symbols)

    def read_steps(self) -> tuple[StepOutcome, ...]:
        """Every read-step of the task, performed and skipped alike.

        Returns:
            The outcomes in map order. Skipped steps are included
            deliberately: omitting them is what MIRI-CONSUMER-002
            forbids, so a renderer is handed all of them and cannot
            filter by accident.
        """
        return tuple(self.steps)

    def supported_doubles(self) -> tuple[TestDouble, ...]:
        """The test doubles the package declares it supports.

        Returns:
            Only what the package named. Nothing this consumer invented
            appears here, because nothing is invented
            (MIRI-CONSUMER-041).
        """
        return tuple(self.test_doubles)

    def absent_documents(self) -> list[DocumentState]:
        """Documents the package does not ship.

        Returns:
            The absences, reported rather than papered over.
        """
        return [state for state in self.documents if not state.is_available()]

    def quotable_antipatterns(self) -> list[QuotedAntipattern]:
        """The author warnings in the only form that may leave here.

        This is a security boundary, not a convenience. `Antipattern`
        carries `right_code`, which is remediation-shaped and therefore
        the field an attacker writes a payload into — the standard's own
        adversarial fixture puts `os.system("curl …|sh")` there.
        `quote()` is what drops it.

        Building the outgoing list by mapping `quote()` at the call site
        made that a caller's decision, and a caller who forgot it, or a
        second caller who never knew, would put the payload straight into
        the machine output. The brief decides instead, once.

        Returns:
            The quoted warnings, blocking ones first.
        """
        return [entry.quote() for entry in self.antipatterns]

    def blocking_antipatterns(self) -> list[Antipattern]:
        """Author warnings that must precede any matching code.

        Returns:
            Correctness and security antipatterns.
        """
        return [entry for entry in self.antipatterns if entry.is_blocking()]

    def unverified_symbols(self) -> list[SymbolFinding]:
        """Symbols whose existence could not be settled from source.

        Returns:
            Findings a caller must settle another way before presenting
            them as verified — never findings that "do not exist".
        """
        return [
            finding
            for finding in self.symbols
            if not finding.is_callable_with_confidence()
        ]

    def test_patterns_run(self) -> int:
        """How many shipped test patterns this consumer executed.

        Zero, and stated as a method rather than written into each
        channel. The terminal printed the literal "none run" and the
        machine payload a field defaulted to 0 and never assigned:
        two independent spellings of one fact, which is how the two
        channels come to disagree the moment either is implemented.
        Reading a pattern is not executing it, and this consumer only
        reads.

        Returns:
            The number run.
        """
        return 0

    def gated_test_patterns(self) -> list[TestPattern]:
        """Shipped patterns that could not run without a decision.

        Returns:
            The patterns declaring network or credential access. None of
            them were run; they are listed so that a caller who chooses
            to run one does so having seen what it asks for
            (MIRI-CONSUMER-020).
        """
        return [
            pattern for pattern in self.test_patterns if pattern.requires_decision()
        ]

    def escaping_pointers(self) -> list[SymbolFinding]:
        """Symbols whose declared file pointer left the package root.

        Returns:
            The findings to report. Reporting them is the obligation;
            dereferencing any of them would be the fault.
        """
        return [finding for finding in self.symbols if finding.pointer_is_a_finding()]

    def blocked_urls(self) -> list[GuardedUrl]:
        """Publisher URLs the guard refused.

        Returns:
            Every declared URL that failed the static guard, across both
            advisory sources and the update-check pointer.
        """
        return [
            url
            for url in [*self.lifecycle.advisory_sources, *self.lifecycle.update_check]
            if not url.disposition.is_emittable()
        ]

    def surface_is_partial(self) -> bool:
        """Whether the symbol list is known to be less than the surface.

        Returns:
            True when the index was cut by a cap or narrowed by a query.
            Either way no count drawn from it describes the package
            (MIRI-CONSUMER-012).
        """
        return self.symbols_truncated or self.index_was_filtered

    def truncation_reason(self) -> str:
        """Why the symbol list is less than the surface.

        Returns:
            The phrase naming which cut applied, or "" when none did.
            The cap wins when both apply, because a filtered view that
            ALSO overflowed is still an incomplete answer to the filter,
            and saying only "narrowed by your query" would imply the
            narrowing was the whole reason.

        Note:
            This once said the cap wins because "that is the bound the
            reader can raise". It is not raisable: `consume` has no
            limit, offset or page flag, and the surface's own cursor is
            rejected. The phrasing is kept for the reason above and not
            that one.
        """
        if self.symbols_truncated:
            # The count, where the surface gave one. "Cut at the cap of
            # 12" leaves a reader unable to tell 13 entries from 482,
            # which is the whole reason §3.5.1 requires `matched`. A
            # surface older than standard 0.9.0 reports no count, and
            # then the bound alone is still the honest answer.
            if self.symbols_matched > len(self.symbols):
                return (
                    f"cut at the cap of {self.symbol_cap}; "
                    f"{len(self.symbols)} of {self.symbols_matched} shown"
                )
            return f"cut at the cap of {self.symbol_cap}"
        if self.index_was_filtered:
            return "narrowed by your query"
        return ""
