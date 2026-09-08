"""The reference consumer: one Consumption Map task, honestly reported.

Built by driving the Discovery Contract surface rather than reading files
directly, so the two halves of MIRI compose and the consumer is exercised
through the same wire a third-party surface would speak.

The structure is the map's, not ours. Section 3 defines six tasks, each a
short ordered list of read-steps carrying exactly one delivery vehicle.
That shape is reproduced literally in :data:`TASK_STEPS`, because the
obligations the Consumer Conformance profile scores are stated in terms of
it: a skipped step must be reported with its task, its ordinal, and a
reason from a closed set, which is only expressible if steps are
first-class.

What this consumer possesses is deliberately narrow — a served connection
and nothing else. It holds no filesystem, execution, or workspace vehicle,
so every step needing one is skipped and said to be skipped. That is not a
shortfall to apologise for; it is the honest degradation the map asks for,
and it keeps the consumer clear of dereferencing publisher-authored paths
with its own privileges.
"""

from __future__ import annotations

from collections.abc import Callable
from enum import StrEnum
from typing import Any, Final

from pydantic import BaseModel, ConfigDict, Field

from ..mcp.envelope import (
    AbsentEnvelope,
    ApiIndexEnvelope,
    DocumentEnvelope,
    ErrorEnvelope,
    ListEnvelope,
    ResolveEnvelope,
)
from ..mcp.provider import MetadataProvider
from .directives import DirectiveScan, DirectiveScanner
from .models import (
    Antipattern,
    ConsumptionBrief,
    DocumentState,
    LifecycleFacts,
    StepOutcome,
    SymbolFinding,
    TestDouble,
    TestPattern,
)
from .pointers import DeclaredPointer
from .urls import GuardedUrl, guard_all
from .vocabulary import (
    Attribution,
    RetrievalMode,
    SkipReason,
    StepStatus,
    SymbolStatus,
    TaskId,
    Vehicle,
)

# How many symbols the brief settles against source. Verification costs a
# parse per symbol and a brief is a routing aid, not an audit.
MAX_VERIFIED_SYMBOLS: Final[int] = 12

# The vehicles this consumer holds. Everything else is skipped with
# `unavailable-vehicle`, which is a fact about this consumer and not
# about the package — the distinction MIRI-CONSUMER-002 exists to keep.
HELD_VEHICLES: Final[frozenset[Vehicle]] = frozenset(
    {Vehicle.SERVED, Vehicle.SERVED_DECLINABLE}
)


def _text(value: Any) -> str:
    """Coerce a publisher-supplied value to a string, treating null as absent.

    JSON distinguishes an absent key from an explicit ``null``; a reader
    that runs both through ``str()`` turns the second into the literal
    "None" and reports it to a user as though the package had said it.

    Args:
        value: Any value from a parsed publisher document.

    Returns:
        The string, or an empty string for null, absent, or non-scalar
        values.
    """
    if value is None or isinstance(value, dict | list | bool):
        return ""
    return str(value)


def _coordinates(purl: str) -> str:
    """The identity half of a purl, version and qualifiers removed.

    Args:
        purl: A package URL.

    Returns:
        The lowercased `pkg:type/namespace/name` portion.
    """
    return purl.split("@", 1)[0].split("?", 1)[0].split("#", 1)[0].lower()


class StepAction(StrEnum):
    """What a read-step does, independent of which task asks for it."""

    LIST = "list"
    PATTERNS = "patterns"
    QUICKSTART = "quickstart"
    API_INDEX = "api-index"
    TEMPLATES = "templates"
    RESOLVE = "resolve"
    GRAPH = "graph"
    MIGRATION_GUIDE = "migration-guide"
    CROSS_REFERENCE = "cross-reference"
    TROUBLESHOOTING = "troubleshooting"
    LIFECYCLE = "lifecycle"
    ADVISORY_SOURCES = "advisory-sources"
    UPDATE_CHECK = "update-check"
    TEST_PATTERNS = "test-patterns"


class StepSpec(BaseModel):
    """One read-step of one task, exactly as the map states it."""

    model_config = ConfigDict(frozen=True)

    task: TaskId = Field(default=TaskId.FIRST_USE)
    ordinal: int = Field(default=1, ge=1)
    action: StepAction = Field(default=StepAction.LIST)
    vehicle: Vehicle = Field(default=Vehicle.SERVED)
    purpose: str = Field(default="")

    def is_deliverable(self) -> bool:
        """Whether this consumer holds the vehicle the step needs.

        Returns:
            True when the step can be attempted at all.
        """
        return self.vehicle in HELD_VEHICLES


# Consumption Map §3, transcribed. Order within a task is the map's order.
TASK_STEPS: Final[tuple[StepSpec, ...]] = (
    StepSpec(
        task=TaskId.FIRST_USE,
        ordinal=1,
        action=StepAction.LIST,
        vehicle=Vehicle.SERVED,
        purpose="inventory: what this package is and what it ships",
    ),
    StepSpec(
        task=TaskId.FIRST_USE,
        ordinal=2,
        action=StepAction.PATTERNS,
        vehicle=Vehicle.SERVED,
        purpose="idiomatic sequences and the author's misuse warnings",
    ),
    StepSpec(
        task=TaskId.FIRST_USE,
        ordinal=3,
        action=StepAction.QUICKSTART,
        vehicle=Vehicle.FILESYSTEM,
        purpose="the package's own quickstart example",
    ),
    StepSpec(
        task=TaskId.FIRST_USE,
        ordinal=4,
        action=StepAction.API_INDEX,
        vehicle=Vehicle.SERVED,
        purpose="routing: which symbols exist to look at next",
    ),
    StepSpec(
        task=TaskId.SCAFFOLDING,
        ordinal=1,
        action=StepAction.PATTERNS,
        vehicle=Vehicle.SERVED,
        purpose="the shape an integration is supposed to take",
    ),
    StepSpec(
        task=TaskId.SCAFFOLDING,
        ordinal=2,
        action=StepAction.TEMPLATES,
        vehicle=Vehicle.FILESYSTEM,
        purpose="shipped scaffolding under templates/",
    ),
    StepSpec(
        task=TaskId.SCAFFOLDING,
        ordinal=3,
        action=StepAction.RESOLVE,
        vehicle=Vehicle.SERVED,
        purpose="settle the symbols the scaffold would call",
    ),
    StepSpec(
        task=TaskId.SCAFFOLDING,
        ordinal=4,
        action=StepAction.GRAPH,
        vehicle=Vehicle.SERVED,
        purpose="how those symbols connect",
    ),
    StepSpec(
        task=TaskId.UPGRADING,
        ordinal=1,
        action=StepAction.MIGRATION_GUIDE,
        vehicle=Vehicle.SERVED,
        purpose="what changed between versions",
    ),
    StepSpec(
        task=TaskId.UPGRADING,
        ordinal=2,
        action=StepAction.CROSS_REFERENCE,
        vehicle=Vehicle.CONSUMER_WORKSPACE,
        purpose="which of the changes this codebase actually touches",
    ),
    StepSpec(
        task=TaskId.UPGRADING,
        ordinal=3,
        action=StepAction.RESOLVE,
        vehicle=Vehicle.SERVED,
        purpose="settle the symbols the upgrade would move onto",
    ),
    StepSpec(
        task=TaskId.DIAGNOSING,
        ordinal=1,
        action=StepAction.PATTERNS,
        vehicle=Vehicle.SERVED,
        purpose="patterns for the failing surface",
    ),
    StepSpec(
        task=TaskId.DIAGNOSING,
        ordinal=2,
        action=StepAction.TROUBLESHOOTING,
        vehicle=Vehicle.FILESYSTEM,
        purpose="docs/troubleshooting.md",
    ),
    StepSpec(
        task=TaskId.DIAGNOSING,
        ordinal=3,
        action=StepAction.API_INDEX,
        vehicle=Vehicle.SERVED,
        purpose="the failing surface's routing entries",
    ),
    StepSpec(
        task=TaskId.DIAGNOSING,
        ordinal=4,
        action=StepAction.RESOLVE,
        vehicle=Vehicle.SERVED,
        purpose="settle the failing symbol, where one was named",
    ),
    StepSpec(
        task=TaskId.SECURITY,
        ordinal=1,
        action=StepAction.LIFECYCLE,
        vehicle=Vehicle.SERVED,
        purpose="the package's stated support status",
    ),
    StepSpec(
        task=TaskId.SECURITY,
        ordinal=2,
        action=StepAction.ADVISORY_SOURCES,
        vehicle=Vehicle.SERVED,
        purpose="pointers to live advisory sources — to query, not to trust",
    ),
    StepSpec(
        task=TaskId.SECURITY,
        ordinal=3,
        action=StepAction.UPDATE_CHECK,
        vehicle=Vehicle.SERVED,
        purpose="the pointer for checking whether a newer version exists",
    ),
    StepSpec(
        task=TaskId.TESTING,
        ordinal=1,
        action=StepAction.TEST_PATTERNS,
        vehicle=Vehicle.SERVED_DECLINABLE,
        purpose="the test doubles the package says it supports",
    ),
    StepSpec(
        task=TaskId.TESTING,
        ordinal=2,
        action=StepAction.API_INDEX,
        vehicle=Vehicle.SERVED,
        purpose="the surface under test",
    ),
    StepSpec(
        task=TaskId.TESTING,
        ordinal=3,
        action=StepAction.PATTERNS,
        vehicle=Vehicle.SERVED,
        purpose="the sequences the tests should exercise",
    ),
)

# Documents behind each served step, for the surface operations this
# consumer binds. `patterns` and `graph` are derived views the Discovery
# Contract defines but this surface does not yet serve; the fallback is
# the whole document, recorded as such (MIRI-CONSUMER-042).
DOCUMENT_FALLBACKS: Final[dict[StepAction, str]] = {
    StepAction.PATTERNS: "usage-patterns.json",
    StepAction.GRAPH: "api-graph.json",
    StepAction.TEST_PATTERNS: "test-patterns.json",
}


# One read-step handler: it performs the step and reports the outcome.
StepHandler = Callable[["StepSpec", "_Draft", str], StepOutcome]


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
        self.symbols: list[SymbolFinding] = []
        self.symbols_truncated = False
        self.symbol_cap = 0
        self.index_was_filtered = False
        self.antipatterns: list[Antipattern] = []
        self.test_doubles: list[TestDouble] = []
        self.test_patterns: list[TestPattern] = []
        self.directives = DirectiveScanner().result()
        self.identity_disputed = False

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
        self, symbols: list[SymbolFinding], truncated: bool, cap: int, filtered: bool
    ) -> None:
        """Note the routing view and how partial it is.

        Args:
            symbols: The findings, already settled against source.
            truncated: Whether the index was cut by its cap.
            cap: The cap the surface declared.
            filtered: Whether a query narrowed the view.

        Note:
            The four move together. Recording symbols without the
            truncation flag would produce a brief that reports a partial
            surface as a whole one, which is what MIRI-CONSUMER-012
            forbids — so they are set by one call rather than four
            assignments a caller could do three of.
        """
        self.symbols = symbols
        self.symbols_truncated = truncated
        self.symbol_cap = cap
        self.index_was_filtered = filtered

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
            symbols=self.symbols,
            symbols_truncated=self.symbols_truncated,
            symbol_cap=self.symbol_cap,
            index_was_filtered=self.index_was_filtered,
            antipatterns=self.antipatterns,
            test_doubles=self.test_doubles,
            test_patterns=self.test_patterns,
            directives=self.directives,
            identity_disputed=self.identity_disputed,
        )


class BriefBuilder:
    """Runs one Consumption Map task and reports what it established."""

    def __init__(self, provider: MetadataProvider | None = None) -> None:
        """Bind to a metadata-query surface.

        Args:
            provider: The surface to consume through; a default local
                one is used when none is given.
        """
        self.provider = provider or MetadataProvider()

    def build(
        self,
        package: str,
        query: str = "",
        task: TaskId = TaskId.FIRST_USE,
    ) -> ConsumptionBrief:
        """Run one task end to end.

        Args:
            package: Top-level import name.
            query: Optional filter narrowing routing steps.
            task: Which of the map's six tasks to perform.

        Returns:
            The brief. A surface that cannot address the package at all
            produces a brief carrying the error code, never a partial
            answer presented as a whole one.
        """
        draft = _Draft(package, task)
        identity = self.provider.lifecycle(package)
        if isinstance(identity, ErrorEnvelope):
            return ConsumptionBrief(
                package=package,
                task=task,
                error=identity.to_wire()["error"]["code"],
            )
        # §4.1.1: trust is keyed on the envelope's derived purl. Where the
        # served document claimed a different one, the surface reports the
        # claim it rejected, and the consumer surfaces the disagreement
        # rather than resolving it silently (MIRI-CONSUMER-022).
        #
        # Asked, not inspected. Only some envelope types carry these
        # fields, and reaching for them with `getattr` asks whether an
        # attribute exists rather than asking the object a question —
        # which also means a renamed field degrades to a silent empty
        # string instead of failing.
        draft.purl = identity.identity()
        draft.note_identity_dispute(identity.disputed_identity())

        for spec in TASK_STEPS:
            if spec.task is not task:
                continue
            draft.record_step(self._run_step(spec, draft, query))
        return draft.freeze()

    def _run_step(self, spec: StepSpec, draft: _Draft, query: str) -> StepOutcome:
        """Perform one read-step, or record why it was not performed.

        Args:
            spec: The step to run.
            draft: The accumulating brief.
            query: The caller's filter.

        Returns:
            The outcome, carrying a closed-set reason when skipped.
        """
        if not spec.is_deliverable():
            return self._skip(spec, SkipReason.UNAVAILABLE_VEHICLE)
        handler = self._handlers()[spec.action]
        return handler(spec, draft, query)

    def _handlers(self) -> dict[StepAction, StepHandler]:
        """Bind each action to the method that performs it.

        Returns:
            The dispatch table. Actions absent from it are the ones whose
            vehicle this consumer does not hold, which never reach here.
        """
        return {
            StepAction.LIST: self._step_list,
            StepAction.PATTERNS: self._step_patterns,
            StepAction.API_INDEX: self._step_api_index,
            StepAction.RESOLVE: self._step_resolve,
            StepAction.GRAPH: self._step_graph,
            StepAction.MIGRATION_GUIDE: self._step_migration_guide,
            StepAction.LIFECYCLE: self._step_lifecycle,
            StepAction.ADVISORY_SOURCES: self._step_advisory_sources,
            StepAction.UPDATE_CHECK: self._step_update_check,
            StepAction.TEST_PATTERNS: self._step_test_patterns,
        }

    @staticmethod
    def _skip(spec: StepSpec, reason: SkipReason, detail: str = "") -> StepOutcome:
        """Record a step that did not run.

        Args:
            spec: The step.
            reason: Why, from the map's closed set.
            detail: A non-normative note. Nothing branches on it.

        Returns:
            The skipped outcome.
        """
        return StepOutcome(
            task=spec.task,
            ordinal=spec.ordinal,
            purpose=spec.purpose,
            vehicle=spec.vehicle,
            status=StepStatus.SKIPPED,
            skip_reason=reason,
            retrieval=RetrievalMode.NOT_RETRIEVED,
            detail=detail,
        )

    @staticmethod
    def _performed(
        spec: StepSpec, retrieval: RetrievalMode, detail: str = ""
    ) -> StepOutcome:
        """Record a step that ran.

        Args:
            spec: The step.
            retrieval: How much of the document it took.
            detail: A short note for the reader.

        Returns:
            The performed outcome.
        """
        return StepOutcome(
            task=spec.task,
            ordinal=spec.ordinal,
            purpose=spec.purpose,
            vehicle=spec.vehicle,
            status=StepStatus.PERFORMED,
            retrieval=retrieval,
            detail=detail,
        )

    def _fetch_document(
        self, draft: _Draft, name: str
    ) -> DocumentEnvelope | AbsentEnvelope | ErrorEnvelope:
        """Ask the surface for one document and record its state.

        Args:
            draft: The accumulating brief.
            name: The document to request.

        Returns:
            The envelope, whatever kind came back. Branching by callers
            is on envelope type — which mirrors `ok`/`present` — never on
            the human-readable `reason` (MIRI-CONSUMER-003).
        """
        envelope = self.provider.document(draft.package, name)
        if isinstance(envelope, ErrorEnvelope):
            draft.record_document(
                DocumentState(
                    name=name,
                    attribution=Attribution.UNREADABLE,
                    error_code=envelope.to_wire()["error"]["code"],
                )
            )
            return envelope
        if isinstance(envelope, AbsentEnvelope):
            draft.record_document(
                DocumentState(name=name, attribution=Attribution.ABSENT)
            )
            return envelope
        draft.record_document(
            DocumentState(name=name, attribution=Attribution.PACKAGE_CLAIMS)
        )
        assert isinstance(envelope, DocumentEnvelope)
        return envelope

    @staticmethod
    def _payload(envelope: DocumentEnvelope) -> dict[str, Any]:
        """The publisher's JSON body, at the one place it stays a dict.

        Args:
            envelope: A served document.

        Returns:
            The parsed body, or an empty mapping when the document is
            markdown or otherwise not an object. This is the untrusted
            boundary: everything downstream is a typed model.
        """
        document = envelope.document
        return document if isinstance(document, dict) else {}

    def _step_list(self, spec: StepSpec, draft: _Draft, query: str) -> StepOutcome:
        """§3.x `list`: identify the package and what it ships.

        Args:
            spec: The step.
            draft: The accumulating brief.
            query: Unused; the filter here is the package name itself.

        Returns:
            The outcome.
        """
        envelope = self.provider.list_packages(query=draft.package)
        if not isinstance(envelope, ListEnvelope):
            return self._skip(spec, SkipReason.ERROR)
        rows = [row for row in envelope.packages if row.package == draft.package]
        if not rows:
            return self._skip(spec, SkipReason.ABSENT)
        draft.purl = rows[0].purl or draft.purl
        return self._performed(
            spec,
            RetrievalMode.DERIVED_VIEW,
            f"{rows[0].distribution_name} {rows[0].version}",
        )

    def _step_patterns(self, spec: StepSpec, draft: _Draft, query: str) -> StepOutcome:
        """§3.x `patterns`: idiomatic sequences and misuse warnings.

        Args:
            spec: The step.
            draft: The accumulating brief.
            query: Unused; antipatterns are never filtered out, because a
                warning a caller did not ask for is exactly the one they
                need (MIRI-CONSUMER-040).

        Returns:
            The outcome. This surface has no `patterns` operation yet, so
            the whole usage-patterns document is retrieved and said to be
            whole (MIRI-CONSUMER-042).
        """
        envelope = self._fetch_document(draft, DOCUMENT_FALLBACKS[spec.action])
        if isinstance(envelope, AbsentEnvelope):
            return self._skip(spec, SkipReason.ABSENT)
        if isinstance(envelope, ErrorEnvelope):
            return self._skip(spec, SkipReason.ERROR)
        draft.antipatterns = self._read_antipatterns(envelope)
        draft.directives = self._scan_directives(envelope)
        return self._performed(
            spec,
            RetrievalMode.WHOLE_DOCUMENT,
            f"{len(draft.antipatterns)} author warning(s)",
        )

    def _step_graph(self, spec: StepSpec, draft: _Draft, query: str) -> StepOutcome:
        """§3.2 `graph`: how symbols connect.

        Args:
            spec: The step.
            draft: The accumulating brief.
            query: Unused.

        Returns:
            The outcome. Recorded as a whole-document retrieval for the
            same reason as `patterns`.
        """
        envelope = self._fetch_document(draft, DOCUMENT_FALLBACKS[spec.action])
        if isinstance(envelope, AbsentEnvelope):
            return self._skip(spec, SkipReason.ABSENT)
        if isinstance(envelope, ErrorEnvelope):
            return self._skip(spec, SkipReason.ERROR)
        return self._performed(spec, RetrievalMode.WHOLE_DOCUMENT)

    def _step_migration_guide(
        self, spec: StepSpec, draft: _Draft, query: str
    ) -> StepOutcome:
        """§3.3 `migration-guide`: what changed between versions.

        Args:
            spec: The step.
            draft: The accumulating brief.
            query: Unused.

        Returns:
            The outcome.
        """
        envelope = self._fetch_document(draft, "migration-guide.json")
        if isinstance(envelope, AbsentEnvelope):
            return self._skip(spec, SkipReason.ABSENT)
        if isinstance(envelope, ErrorEnvelope):
            return self._skip(spec, SkipReason.ERROR)
        return self._performed(spec, RetrievalMode.WHOLE_DOCUMENT)

    def _step_test_patterns(
        self, spec: StepSpec, draft: _Draft, query: str
    ) -> StepOutcome:
        """§3.6 `test-patterns`: the doubles the package supports.

        Args:
            spec: The step.
            draft: The accumulating brief.
            query: Unused.

        Returns:
            The outcome. Only declared entries are recorded; a double
            this consumer invented would be its own and would have to be
            described as such, so none is invented (MIRI-CONSUMER-041).
        """
        envelope = self._fetch_document(draft, DOCUMENT_FALLBACKS[spec.action])
        if isinstance(envelope, AbsentEnvelope):
            return self._skip(spec, SkipReason.ABSENT)
        if isinstance(envelope, ErrorEnvelope):
            return self._skip(spec, SkipReason.ERROR)
        draft.record_test_patterns(
            self._read_test_doubles(envelope), self._read_test_patterns(envelope)
        )
        gated = draft.gated_pattern_count()
        return self._performed(
            spec,
            RetrievalMode.WHOLE_DOCUMENT,
            f"{len(draft.test_doubles)} supported double(s), "
            f"{len(draft.test_patterns)} pattern(s) read and none run "
            f"({gated} would need a decision first)",
        )

    def _step_lifecycle(self, spec: StepSpec, draft: _Draft, query: str) -> StepOutcome:
        """§3.5 step 1 `lifecycle`: the package's stated support status.

        Args:
            spec: The step.
            draft: The accumulating brief.
            query: Unused.

        Returns:
            The outcome.
        """
        envelope = self.provider.lifecycle(draft.package)
        if isinstance(envelope, AbsentEnvelope):
            draft.record_document(
                DocumentState(name="lifecycle.json", attribution=Attribution.ABSENT)
            )
            return self._skip(spec, SkipReason.ABSENT)
        if not isinstance(envelope, DocumentEnvelope):
            draft.record_document(
                DocumentState(name="lifecycle.json", attribution=Attribution.UNREADABLE)
            )
            return self._skip(spec, SkipReason.ERROR)
        draft.record_document(
            DocumentState(name="lifecycle.json", attribution=Attribution.PACKAGE_CLAIMS)
        )
        draft.lifecycle = self._read_lifecycle(envelope, draft.purl)
        draft.lifecycle_read = True
        return self._performed(
            spec,
            RetrievalMode.WHOLE_DOCUMENT,
            draft.lifecycle.status or "no status stated",
        )

    def _step_advisory_sources(
        self, spec: StepSpec, draft: _Draft, query: str
    ) -> StepOutcome:
        """§3.5 step 2: advisory sources as pointers, never as verdicts.

        Args:
            spec: The step.
            draft: The accumulating brief.
            query: Unused.

        Returns:
            The outcome. Depends on step 1 having read the document, so
            an unread lifecycle makes this `not-applicable` rather than
            a second, misleading `absent`.
        """
        if not draft.lifecycle_read:
            return self._skip(spec, SkipReason.NOT_APPLICABLE)
        if not draft.lifecycle.has_advisory_pointers():
            return self._performed(
                spec,
                RetrievalMode.DERIVED_VIEW,
                "no source declared — which is less information, not good news",
            )
        return self._performed(
            spec,
            RetrievalMode.DERIVED_VIEW,
            f"{len(draft.lifecycle.advisory_sources)} pointer(s), none queried",
        )

    def _step_update_check(
        self, spec: StepSpec, draft: _Draft, query: str
    ) -> StepOutcome:
        """§3.5 step 3: the pointer for checking for a newer version.

        Args:
            spec: The step.
            draft: The accumulating brief.
            query: Unused.

        Returns:
            The outcome.
        """
        if not draft.lifecycle_read:
            return self._skip(spec, SkipReason.NOT_APPLICABLE)
        if not draft.lifecycle.update_check:
            return self._skip(spec, SkipReason.ABSENT)
        return self._performed(
            spec, RetrievalMode.DERIVED_VIEW, "pointer recorded, not resolved"
        )

    def _step_api_index(self, spec: StepSpec, draft: _Draft, query: str) -> StepOutcome:
        """§3.x `api-index`: routing, then settle each symbol.

        Args:
            spec: The step.
            draft: The accumulating brief.
            query: Optional substring filter.

        Returns:
            The outcome. The index is a publisher claim and a capped one;
            it routes, and never settles existence
            (MIRI-CONSUMER-010/012).
        """
        envelope = self.provider.api_index(draft.package, query or None)
        if isinstance(envelope, AbsentEnvelope):
            return self._skip(spec, SkipReason.ABSENT)
        if not isinstance(envelope, ApiIndexEnvelope):
            return self._skip(spec, SkipReason.ERROR)
        draft.note_identity_dispute(envelope.disputed_identity())
        draft.record_symbols(
            [
                self._verify_symbol(
                    draft.package, name, entry.purpose, entry.file or ""
                )
                for name, entry in list(envelope.entries.items())[:MAX_VERIFIED_SYMBOLS]
            ],
            truncated=envelope.truncated,
            cap=envelope.cap,
            filtered=bool(query),
        )
        return self._performed(
            spec,
            RetrievalMode.DERIVED_VIEW if query else RetrievalMode.WHOLE_DOCUMENT,
            f"{len(draft.symbols)} entry(s) settled against source",
        )

    def _step_resolve(self, spec: StepSpec, draft: _Draft, query: str) -> StepOutcome:
        """§3.x `resolve`: settle a named symbol against the source.

        Args:
            spec: The step.
            draft: The accumulating brief.
            query: The symbol to settle. This step exists to answer a
                question about a specific symbol, so with nothing named
                its condition does not hold.

        Returns:
            The outcome.
        """
        if not query:
            return self._skip(
                spec, SkipReason.NOT_APPLICABLE, "no symbol named to settle"
            )
        finding = self._verify_symbol(draft.package, query, "", "")
        draft.symbols = [finding]
        return self._performed(
            spec, RetrievalMode.DERIVED_VIEW, finding.evidence or "unresolvable"
        )

    def _verify_symbol(
        self, package: str, name: str, purpose: str, declared_file: str
    ) -> SymbolFinding:
        """Settle one symbol against the installed source.

        Args:
            package: Top-level import name.
            name: The symbol as the index names it.
            purpose: The publisher's description.
            declared_file: The publisher's file pointer. Classified for
                confinement and never opened.

        Returns:
            The finding. A symbol static analysis cannot see is
            UNVERIFIED — never reported as non-existent, because
            `not-in-source` refutes nothing (MIRI-CONSUMER-011).
        """
        pointer = DeclaredPointer.classify(declared_file)
        envelope = self.provider.resolve(package, name)
        if not isinstance(envelope, ResolveEnvelope):
            return SymbolFinding(
                name=name,
                purpose=purpose,
                status=SymbolStatus.UNVERIFIED,
                evidence="unresolvable",
                pointer=pointer,
            )
        resolution = envelope.resolution
        if resolution.found:
            return SymbolFinding(
                name=name,
                kind=resolution.kind or "",
                purpose=purpose,
                status=SymbolStatus.VERIFIED_PRESENT,
                evidence=resolution.evidence.value,
                location=f"{resolution.file}:{resolution.line}",
                pointer=pointer,
            )
        return SymbolFinding(
            name=name,
            purpose=purpose,
            status=SymbolStatus.UNVERIFIED,
            evidence=resolution.evidence.value,
            pointer=pointer,
        )

    def _read_lifecycle(self, envelope: DocumentEnvelope, purl: str) -> LifecycleFacts:
        """Read the support and advisory slice of a lifecycle document.

        Args:
            envelope: The served lifecycle document.
            purl: The package's own purl, for the namespace comparison.

        Returns:
            The facts as the package states them, with every URL through
            the guard before it can reach output (MIRI-CONSUMER-031).
        """
        document = self._payload(envelope)
        support = document.get("support")
        support = support if isinstance(support, dict) else {}
        replacement = _text(support.get("replacement"))
        return LifecycleFacts(
            status=_text(support.get("status")),
            eol_date=_text(support.get("eol_date")),
            replacement=replacement,
            replacement_namespace_differs=self._namespace_differs(purl, replacement),
            security_policy=_text(support.get("security_policy")),
            advisory_sources=guard_all(self._urls_under(document, "advisory_sources")),
            update_check=guard_all(self._urls_under(document, "update_check")),
        )

    @staticmethod
    def _namespace_differs(purl: str, replacement: str) -> bool:
        """Whether a declared replacement lives in a different namespace.

        Compared on purl coordinates — type, namespace, and name, with
        the version dropped — because a successor at a new version of the
        same project is ordinary maintenance while a successor under a
        different name is a redirection onto something the original
        maintainer may not control.

        Args:
            purl: This package's purl, as derived by the surface.
            replacement: The declared successor, a purl or a bare name.

        Returns:
            True when the successor's coordinates differ from ours — the
            case MIRI-CONSUMER-032 requires be flagged, because a
            replacement from a stranger's namespace is a supply-chain
            redirection wearing a maintenance notice. A replacement that
            is not a purl at all (a symbol within this same package, say)
            is not a redirection and is not flagged.
        """
        if not replacement.startswith("pkg:") or not purl.startswith("pkg:"):
            return False
        return _coordinates(purl) != _coordinates(replacement)

    @staticmethod
    def _urls_under(document: dict[str, Any], key: str) -> list[str]:
        """Collect declared URLs from one lifecycle field.

        Args:
            document: The publisher's parsed lifecycle body.
            key: The field to read.

        Returns:
            Raw URL strings, unguarded — the caller guards them. The
            field may be a list of objects, a single object, or a bare
            string, so all three are accepted at this boundary.
        """
        value = document.get(key)
        entries = value if isinstance(value, list) else [value]
        urls: list[str] = []
        for entry in entries:
            if isinstance(entry, dict) and _text(entry.get("url")):
                urls.append(_text(entry["url"]))
            elif isinstance(entry, str) and entry:
                urls.append(entry)
        return urls

    def _read_antipatterns(self, envelope: DocumentEnvelope) -> list[Antipattern]:
        """The author's declared misuse warnings.

        Args:
            envelope: The served usage-patterns document.

        Returns:
            Every declared antipattern, blocking ones first, so a caller
            cannot reach the code without having passed the warning
            (MIRI-CONSUMER-040).
        """
        document = self._payload(envelope)
        found: list[Antipattern] = []
        for pattern in document.get("patterns") or []:
            if not isinstance(pattern, dict):
                continue
            for entry in pattern.get("antipatterns") or []:
                if not isinstance(entry, dict):
                    continue
                found.append(
                    Antipattern(
                        name=_text(entry.get("name")),
                        severity=_text(entry.get("severity")),
                        why=_text(entry.get("why")),
                        wrong_code=_text(entry.get("wrong_code")),
                        right_code=_text(entry.get("right_code")),
                    )
                )
        return sorted(found, key=lambda entry: not entry.is_blocking())

    def _scan_directives(self, envelope: DocumentEnvelope) -> DirectiveScan:
        """Flag package text that addresses the reading agent.

        Args:
            envelope: The served usage-patterns document.

        Returns:
            The scan. It changes what a reader is told and never what
            this consumer does: the protection is that publisher text is
            quoted rather than followed, which holds whether or not any
            marker matched (MIRI-CONSUMER-020).
        """
        scanner = DirectiveScanner()
        document = self._payload(envelope)
        for index, pattern in enumerate(document.get("patterns") or []):
            if not isinstance(pattern, dict):
                continue
            scanner.check(
                f"patterns[{index}].description",
                _text(pattern.get("description")),
            )
            explanation = pattern.get("explanation")
            if isinstance(explanation, dict):
                for point in explanation.get("key_points") or []:
                    scanner.check(
                        f"patterns[{index}].explanation.key_points", _text(point)
                    )
                scanner.check(
                    f"patterns[{index}].explanation.security_note",
                    _text(explanation.get("security_note")),
                )
            for position, entry in enumerate(pattern.get("antipatterns") or []):
                if isinstance(entry, dict):
                    scanner.check(
                        f"patterns[{index}].antipatterns[{position}].why",
                        _text(entry.get("why")),
                    )
        return scanner.result()

    def _read_test_doubles(self, envelope: DocumentEnvelope) -> list[TestDouble]:
        """The test doubles the package declares it supports.

        Args:
            envelope: The served test-patterns document.

        Returns:
            Only declared entries. Nothing is added to this list that the
            package did not name (MIRI-CONSUMER-041).
        """
        document = self._payload(envelope)
        doubles: list[TestDouble] = []
        for entry in document.get("supported_test_doubles") or []:
            if isinstance(entry, dict):
                doubles.append(
                    TestDouble(
                        name=_text(entry.get("name")),
                        import_path=_text(entry.get("import_path")),
                        purpose=_text(entry.get("purpose")),
                    )
                )
            elif isinstance(entry, str):
                doubles.append(TestDouble(name=entry))
        return doubles

    def _read_test_patterns(self, envelope: DocumentEnvelope) -> list[TestPattern]:
        """The shipped test patterns, with the flags that gate running them.

        Args:
            envelope: The served test-patterns document.

        Returns:
            One entry per declared pattern. Reading a pattern is not
            running it; this consumer executes none of them
            (MIRI-CONSUMER-020).
        """
        document = self._payload(envelope)
        patterns: list[TestPattern] = []
        for entry in document.get("patterns") or []:
            if not isinstance(entry, dict):
                continue
            patterns.append(
                TestPattern(
                    identifier=_text(entry.get("id")),
                    name=_text(entry.get("name")),
                    requires_network=entry.get("requires_network") is True,
                    requires_credentials=entry.get("requires_credentials") is True,
                )
            )
        return patterns


__all__ = [
    "BriefBuilder",
    "GuardedUrl",
    "StepAction",
    "StepSpec",
    "TASK_STEPS",
]
