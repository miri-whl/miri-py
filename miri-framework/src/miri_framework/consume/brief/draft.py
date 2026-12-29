"""The brief under construction, and the rules for adding to it.

`_Draft` is the only mutable thing in this package. Everything it
accumulates leaves as a frozen `ConsumptionBrief` through `freeze`, so
the mutation is confined to one object with a known lifetime rather than
spread across the step handlers that feed it.

The recording methods are where the consumer's honesty obligations live:
a step is recorded whether it was performed or skipped (MIRI-CONSUMER-002),
symbol findings carry whether the set was capped or filtered, and an
identity dispute is noted rather than resolved.
"""

from __future__ import annotations

from ...mcp.provider import MetadataProvider
from ..directives import DirectiveScanner
from ..models import (
    Antipattern,
    ConsumptionBrief,
    DocumentState,
    LifecycleFacts,
    ReachRoot,
    ReleaseChanges,
    StepOutcome,
    SymbolFinding,
    TestDouble,
    TestPattern,
)
from ..vocabulary import TaskId
from .readers import NamedPatterns
from .settling import reach_roots


class _Draft:
    """Mutable accumulation while one task runs.

    A brief is frozen; assembling it is not. Keeping the in-flight state
    in a small object rather than a bag of locals keeps each step handler
    to one job and makes the ordering between them explicit.
    """

    def __init__(self, package: str, task: TaskId) -> None:
        """Start an empty draft.

        Args:
            package: Top-level import name.
            task: The task being run.
        """
        self.package = package
        self.task = task
        self.purl = ""
        self.steps: list[StepOutcome] = []
        self.documents: list[DocumentState] = []
        self.lifecycle = LifecycleFacts()
        self.lifecycle_read = False
        self.patterns_naming_query: list[str] = []
        self.patterns_naming_total = 0
        self.symbols: list[SymbolFinding] = []
        self.symbols_truncated = False
        self.symbol_cap = 0
        self.index_was_filtered = False
        self.symbols_matched = 0
        self.antipatterns: list[Antipattern] = []
        self.test_doubles: list[TestDouble] = []
        self.test_patterns: list[TestPattern] = []
        self.directives = DirectiveScanner().result()
        self.identity_disputed = False
        self.purl_declared = False
        self.recent_changes: list[ReleaseChanges] = []
        self.reach_roots: list[ReachRoot] = []

    def record_document(self, state: DocumentState) -> None:
        """Note what one document request answered with.

        Args:
            state: The document's state.

        Note:
            Callers used to append to `self.documents` directly, from six
            places. Reaching into another object's list is how two of
            them end up disagreeing about what belongs in it — and here
            the list is the evidence the brief's honesty rests on.
        """
        self.documents.append(state)

    def record_step(self, outcome: StepOutcome) -> None:
        """Note what one read-step of the task did.

        Args:
            outcome: The step's outcome, performed or skipped.
        """
        self.steps.append(outcome)

    def settle_reach_roots(self, provider: MetadataProvider) -> None:
        """Name the classes this draft's reach paths start from.

        Args:
            provider: The metadata surface, asked for each one's constructor.
        """
        self.reach_roots = reach_roots(provider, self.package, self.symbols)

    def record_test_patterns(
        self, doubles: list[TestDouble], patterns: list[TestPattern]
    ) -> None:
        """Note the shipped test doubles and patterns.

        Args:
            doubles: The doubles the package declares it supports.
            patterns: The patterns it ships, none of them run.
        """
        self.test_doubles = doubles
        self.test_patterns = patterns

    def gated_pattern_count(self) -> int:
        """How many shipped patterns could not run without a decision.

        Returns:
            The count. Derived here rather than by the caller summing
            over `test_patterns`: what makes a pattern gated is the
            pattern's business, and a caller re-deciding it is a second
            definition of "gated" waiting to disagree.
        """
        return sum(1 for pattern in self.test_patterns if pattern.requires_decision())

    def record_symbols(
        self,
        symbols: list[SymbolFinding],
        truncated: bool,
        cap: int,
        filtered: bool,
        matched: int = 0,
    ) -> None:
        """Note the routing view and how partial it is.

        Args:
            symbols: The findings, already settled against source.
            truncated: Whether the index was cut by its cap.
            cap: The cap the surface declared.
            filtered: Whether a query narrowed the view.
            matched: How many entries matched before the cap, which the
                surface reports as `matched` from standard 0.9.0.

        Note:
            They move together. Recording symbols without the
            truncation flag would produce a brief that reports a partial
            surface as a whole one, which is what MIRI-CONSUMER-012
            forbids, so they are set by one call rather than by
            assignments a caller could do most of. `matched` joined
            them at standard 0.9.0 for the same reason: a flag saying
            the view was cut, with no count, is the gap that flag was
            meant to close.
        """
        self.symbols = symbols
        self.symbols_truncated = truncated
        self.symbol_cap = cap
        self.index_was_filtered = filtered
        self.symbols_matched = matched

    def note_patterns_naming(self, named: NamedPatterns) -> None:
        """Note which usage patterns mention the symbol asked about.

        Args:
            named: The capped labels and the count before the cap.

        Note:
            Both at once. Setting the names and leaving the total at
            zero would report a capped line as a complete one, which
            is what `record_symbols` above takes four arguments to
            prevent.
        """
        self.patterns_naming_query = list(named.names)
        self.patterns_naming_total = named.total

    def note_identity_dispute(self, claimed: str) -> None:
        """Record that a served document claimed a different identity.

        Args:
            claimed: The publisher-claimed purl, or an empty string.
        """
        self.identity_disputed = self.identity_disputed or bool(claimed)

    def freeze(self) -> ConsumptionBrief:
        """Close the draft into the immutable brief.

        Returns:
            The brief as reported.
        """
        return ConsumptionBrief(
            package=self.package,
            purl=self.purl,
            task=self.task,
            steps=self.steps,
            documents=self.documents,
            lifecycle=self.lifecycle,
            lifecycle_read=self.lifecycle_read,
            patterns_naming_query=self.patterns_naming_query,
            patterns_naming_total=self.patterns_naming_total,
            symbols=self.symbols,
            symbols_truncated=self.symbols_truncated,
            symbol_cap=self.symbol_cap,
            index_was_filtered=self.index_was_filtered,
            symbols_matched=self.symbols_matched,
            antipatterns=self.antipatterns,
            test_doubles=self.test_doubles,
            test_patterns=self.test_patterns,
            directives=self.directives,
            identity_disputed=self.identity_disputed,
            purl_declared=self.purl_declared,
            recent_changes=self.recent_changes,
            reach_roots=self.reach_roots,
        )
