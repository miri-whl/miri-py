"""Driving the Discovery Contract surface, one read-step at a time.

Built by asking the surface rather than reading files directly, so the
two halves of MIRI compose and the consumer is exercised through the same
wire a third-party surface would speak.

What this consumer possesses is deliberately narrow — a served connection
and nothing else. It holds no filesystem, execution, or workspace
vehicle, so every step needing one is skipped and said to be skipped.
That is not a shortfall to apologise for; it is the honest degradation
the map asks for, and it keeps the consumer clear of dereferencing
publisher-authored paths with its own privileges.

The step table lives in `steps`, the accumulator in `draft`, and the
publisher-JSON parsing in `readers`. What is left here is the driving:
which operation answers which step, and what the answer is allowed to be
called afterwards.
"""

from __future__ import annotations

from collections.abc import Callable

from pydantic import JsonValue

from ...json_types import JsonObject
from ...mcp.envelope import (
    AbsentEnvelope,
    ApiIndexEnvelope,
    DocumentEnvelope,
    ErrorEnvelope,
    GraphEnvelope,
    ListEnvelope,
    PatternsEnvelope,
)
from ...mcp.provider import MetadataProvider
from ..models import (
    ConsumptionBrief,
    DocumentState,
    StepOutcome,
    SymbolFinding,
)
from ..vocabulary import (
    Attribution,
    RetrievalMode,
    SkipReason,
    StepStatus,
    TaskId,
)
from .draft import _Draft
from .lifecycle_steps import LifecycleSteps
from .published import PublishedLifecycle
from .readers import (
    _read_antipatterns,
    _read_lifecycle,
    _read_test_doubles,
    _read_test_patterns,
    _scan_directives,
    declared_patterns,
    warning_prose_count,
)
from .readers import (
    changes_detail as _changes_detail,
)
from .readers import (
    patterns_naming as _patterns_naming,
)
from .readers import (
    recent_changes as _recent_changes,
)
from .settling import IndexClaim, index_entry, reach_roots, verify_symbol
from .steps import (
    DOCUMENT_FALLBACKS,
    MAX_VERIFIED_SYMBOLS,
    TASK_STEPS,
    StepAction,
    StepSpec,
)

# One read-step handler: it performs the step and reports the outcome.
StepHandler = Callable[["StepSpec", "_Draft", str], StepOutcome]


def _settled(finding: SymbolFinding) -> str:
    """What the resolve step established, in its own words.

    The step reported `finding.evidence` verbatim, so a lookup that
    found the declaring classes still printed "not-in-source" two
    lines under the answer naming them. Both statements are true of
    the NAME and reading them together reads as a contradiction
    (reported as C12, alongside the table row above it).

    Args:
        finding: What the step settled.

    Returns:
        A short line saying what was established.
    """
    if finding.member_owners:
        owners = len(finding.member_owners)
        plural = "" if owners == 1 else "es"
        return f"no module-level definition; declared on {owners} class{plural}"
    if finding.near_matches:
        return "no definition of that name; near matches offered"
    return finding.evidence or "unresolvable"


class BriefBuilder(LifecycleSteps):
    """Runs one Consumption Map task and reports what it established."""

    def __init__(self, provider: MetadataProvider) -> None:
        """Bind to a metadata-query surface.

        The provider is injected: the brief engine is family-agnostic,
        and constructing a metadata source is the one thing only a
        family knows how to do (the same inversion the MCP server made
        in C2).

        Args:
            provider: The surface to consume through.
        """
        self.provider = provider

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
                error=identity.error.code,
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
        # Derived HERE, not carried on the wire. §4.1's reserved key
        # table is exhaustive ("these are the only keys that may
        # appear at a response's top level") and does not list a
        # `purl_declared`, so emitting one violated MIRI-SURFACE-003.
        # The fact needs no new key: this brief already holds the
        # document the purl would have been claimed in, and reads it
        # through the slice it already parses for the lifecycle facts
        # below (reported as C13; the unreserved key was found by
        # auditing our own conformance afterwards).
        if isinstance(identity, DocumentEnvelope):
            draft.purl_declared = PublishedLifecycle.of(
                identity.document
            ).declares_an_identity()

        # The lifecycle document is already in hand: it was fetched to
        # derive the purl, on every invocation. A deprecation, an EOL
        # date and a named successor were then withheld unless the
        # caller happened to ask for task 3.5 — so the task literally
        # named "First use of a package" could not tell you the package
        # was deprecated (reported against 0.8.6).
        #
        # Read here, for every task. The step that reads it again is
        # left alone: it records the READ as a performed step, which is
        # a claim about what this run did and must stay true to the
        # task's own ledger.
        # Only where a document was served. `lifecycle` returns an
        # AbsentEnvelope for a package that ships none, and reading it
        # as a document crashes on exactly the packages that declare
        # nothing — which is most of them.
        if isinstance(identity, DocumentEnvelope):
            draft.lifecycle = _read_lifecycle(identity, draft.purl)
            # The flag says the facts beside it came from the document,
            # because that is the question a reader has and the only
            # one it can answer. It used to be set by the 3.5 step
            # alone, so tasks 3.1 and 3.3 reported `lifecycle_read:
            # false` next to a status read from `lifecycle.json`: a
            # reader trusting the flag threw away real facts, and one
            # trusting the object believed something the flag denied
            # (reported as V5). Which STEPS ran is a different
            # question, and `steps` already answers it.
            draft.lifecycle_read = True

        for spec in TASK_STEPS:
            if spec.task is not task:
                continue
            draft.record_step(self._run_step(spec, draft, query))
        # After every step, because any of them may have produced a
        # path, and once rather than per finding: every resource in an
        # SDK hangs off the same client (reported as C16).
        draft.reach_roots = reach_roots(self.provider, draft.package, draft.symbols)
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
                    error_code=envelope.error.code,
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
    def _payload(envelope: DocumentEnvelope) -> JsonObject:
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
        row = envelope.row_for(draft.package)
        if row is None:
            return self._skip(spec, SkipReason.ABSENT)
        draft.purl = row.purl or draft.purl
        return self._performed(
            spec,
            RetrievalMode.DERIVED_VIEW,
            f"{row.distribution_name} {row.version}",
        )

    def _step_patterns(self, spec: StepSpec, draft: _Draft, query: str) -> StepOutcome:
        """§3.x `patterns`: idiomatic sequences and misuse warnings.

        Args:
            spec: The step.
            draft: The accumulating brief.
            query: The symbol asked about, where one was named. It
                never filters: a warning a caller did not ask for is
                exactly the one they need (MIRI-CONSUMER-040). It is
                used only to ALSO point at the patterns that mention
                that symbol, which is the author's fuller answer to
                "why did this call fail" (reported as C6).

        Returns:
            The outcome. §3.7 `patterns` is preferred — it projects the
            patterns array out of the document, which is a derived view
            — but ONLY when that view is complete.

            The operation caps at ten entries. Antipatterns are nested
            inside the pattern entries, so a capped view silently drops
            the warnings belonging to entries eleven and beyond, and
            MIRI-CONSUMER-040 admits no such loss: a warning a caller did
            not ask for is exactly the one they need. On truncation this
            falls back to the whole document and says so. No filter is
            ever passed, for the same reason.
        """
        view = self.provider.patterns(draft.package)
        if isinstance(view, PatternsEnvelope) and not view.truncated:
            draft.antipatterns = _read_antipatterns(view.patterns)
            draft.directives = _scan_directives(view.patterns)
            draft.note_patterns_naming(_patterns_naming(view.patterns, query))
            return self._performed(
                spec,
                RetrievalMode.DERIVED_VIEW,
                self._warning_detail(view.patterns, len(draft.antipatterns)),
            )

        envelope = self._fetch_document(draft, DOCUMENT_FALLBACKS[spec.action])
        if isinstance(envelope, AbsentEnvelope):
            return self._skip(spec, SkipReason.ABSENT)
        if isinstance(envelope, ErrorEnvelope):
            return self._skip(spec, SkipReason.ERROR)
        patterns = declared_patterns(envelope)
        draft.antipatterns = _read_antipatterns(patterns)
        draft.directives = _scan_directives(patterns)
        draft.note_patterns_naming(_patterns_naming(patterns, query))
        return self._performed(
            spec,
            RetrievalMode.WHOLE_DOCUMENT,
            self._warning_detail(patterns, len(draft.antipatterns)),
        )

    def _warning_detail(self, patterns: list[JsonValue], found: int) -> str:
        """What the warning read established, without asserting a zero.

        `len(antipatterns)` is a measurement only when the producer used
        the structured key. Where they did not, "0 author warning(s)"
        states that none exist, and a reader trusts it precisely because
        the rest of this accounting is careful (reported against 0.8.6,
        on an SDK whose warnings were all in prose).

        Args:
            patterns: The entries that were read.
            found: How many structured antipatterns were declared.

        Returns:
            A detail line that says what was and was not found.
        """
        if found:
            return f"{found} author warning(s)"
        prose = warning_prose_count(patterns)
        if prose:
            return (
                f"no structured antipatterns; {prose} pattern(s) warn in prose "
                f"- read their descriptions"
            )
        return "no author warnings declared"

    def _step_graph(self, spec: StepSpec, draft: _Draft, query: str) -> StepOutcome:
        """§3.2 `graph`: how symbols connect.

        Args:
            spec: The step.
            draft: The accumulating brief.
            query: Unused.

        Returns:
            The outcome. §3.8 `graph` walks the neighbourhood of one
            symbol, so it needs a symbol to walk from — and this step
            runs fourth in scaffolding, after `resolve` has settled some.
            Where one exists the derived view is used; where none does,
            there is no neighbourhood to ask for and the whole document
            is retrieved and said to be whole (MIRI-CONSUMER-042).

            Unlike `patterns`, truncation is not a correctness problem
            here: a capped neighbourhood is reported truncated and loses
            no author warning, only reach.
        """
        anchor = self._graph_anchor(draft)
        if anchor:
            view = self.provider.graph(draft.package, anchor)
            if isinstance(view, GraphEnvelope):
                return self._performed(
                    spec,
                    RetrievalMode.DERIVED_VIEW,
                    f"neighbourhood of {anchor}",
                )
            if isinstance(view, AbsentEnvelope):
                return self._skip(spec, SkipReason.ABSENT)
            if isinstance(view, ErrorEnvelope):
                return self._skip(spec, SkipReason.ERROR)

        envelope = self._fetch_document(draft, DOCUMENT_FALLBACKS[spec.action])
        if isinstance(envelope, AbsentEnvelope):
            return self._skip(spec, SkipReason.ABSENT)
        if isinstance(envelope, ErrorEnvelope):
            return self._skip(spec, SkipReason.ERROR)
        return self._performed(spec, RetrievalMode.WHOLE_DOCUMENT)

    @staticmethod
    def _graph_anchor(draft: _Draft) -> str:
        """The symbol to walk the neighbourhood from.

        The first symbol `resolve` settled against the installed source.
        A symbol the source does not define is skipped: the graph is the
        publisher's claim about how their API connects, and anchoring on
        a name we could not find would walk from an unverified point.

        Args:
            draft: The accumulating brief.

        Returns:
            The symbol name, or empty when none was settled.
        """
        for symbol in draft.symbols:
            if symbol.is_callable_with_confidence():
                return symbol.name
        return ""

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
        # A migration guide answers this step best, because it is
        # written for the upgrade. A changelog answers it too, and a
        # package shipping 57 structured releases had this step report
        # `absent` because only the first document was ever asked for
        # (reported against 0.8.6). Both are schema-governed and both
        # are gated by a MUST, so reading the second where the first is
        # missing withholds nothing and invents nothing.
        for document in ("migration-guide.json", "changelog.json"):
            envelope = self._fetch_document(draft, document)
            if isinstance(envelope, ErrorEnvelope):
                return self._skip(spec, SkipReason.ERROR)
            if not isinstance(envelope, AbsentEnvelope):
                # The step reported `performed` with an empty detail,
                # so a reader asking "what changed between versions"
                # got a tick and nothing else — which reads as "nothing
                # changed" on a package shipping 57 releases with 12
                # deprecations and a removal (reported against 0.8.7).
                # A step that performed a read says what the read
                # established.
                # The count AND the content. The count alone sent a
                # reader to the markdown changelog to find what we
                # had already fetched (reported as C4).
                draft.recent_changes = _recent_changes(envelope)
                return self._performed(
                    spec,
                    RetrievalMode.WHOLE_DOCUMENT,
                    _changes_detail(envelope),
                )
        return self._skip(spec, SkipReason.ABSENT)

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
            _read_test_doubles(envelope), _read_test_patterns(envelope)
        )
        gated = draft.gated_pattern_count()
        return self._performed(
            spec,
            RetrievalMode.WHOLE_DOCUMENT,
            f"{len(draft.test_doubles)} supported double(s), "
            f"{len(draft.test_patterns)} pattern(s) read and none run "
            f"({gated} would need a decision first)",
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
        # TWO cuts apply, and only one of them used to be reported. The
        # envelope caps at 25 and sets its own flag against that; this
        # brief then keeps 12. So a query matching 17 entries showed 12
        # rows and reported `symbols_truncated: false`, because the
        # envelope had not truncated anything — and `symbols_truncated`
        # is the only machine signal a consumer has, so an agent read
        # the short list as the whole answer (reported against 0.8.6).
        #
        # What is recorded is the cut the reader is actually looking
        # through: truncated if EITHER applied, and the tighter of the
        # two caps, because a message naming the looser one describes a
        # bound that did not bite.
        candidates = list(envelope.entries.items())
        draft.record_symbols(
            [
                verify_symbol(
                    self.provider,
                    draft.package,
                    name,
                    IndexClaim(
                        purpose=entry.purpose,
                        file=entry.file or "",
                        signature=entry.signature or "",
                        # These ARE the index, by construction. Built
                        # here rather than through `index_entry`, so
                        # the flag that says who made the claim had to
                        # be set here too, and was not: every routing
                        # entry read as "you asked about this".
                        indexed=True,
                        # Why this entry matched, when it was not the
                        # entry's own name. A reader searching for a
                        # method was shown the class and left to guess
                        # the method (reported as C11).
                        matched_member=entry.matched_member or "",
                    ),
                )
                for name, entry in candidates[:MAX_VERIFIED_SYMBOLS]
            ],
            truncated=envelope.truncated or len(candidates) > MAX_VERIFIED_SYMBOLS,
            cap=min(envelope.cap, MAX_VERIFIED_SYMBOLS),
            filtered=bool(query),
            # The surface's own count, carried rather than recomputed.
            # `len(candidates)` is what SURVIVED the surface's cap, so
            # deriving the number here would report 25 of 25 where the
            # index matched 481 (§3.5.1).
            matched=envelope.matched,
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
        # The index's own description and file pointer, where it has
        # them. Passing "" here made task 3.4 report `purpose: ""` and
        # `pointer: not-declared` for a symbol the manifest describes,
        # while tasks 3.1 and 3.6 reported both — a false statement
        # about the package, varying by which task you asked
        # (reported against 0.8.6).
        described = index_entry(self.provider, draft.package, query)
        finding = verify_symbol(self.provider, draft.package, query, described)
        # Prepended, not assigned over. This was `draft.symbols =
        # [finding]`, which threw away the routing step's findings while
        # that step's own detail still read "12 entry(s) settled" — the
        # brief contradicted itself in text and in --json, and the
        # twelve were unrecoverable from the output (reported against
        # 0.8.6). The named symbol goes first because it is what the
        # caller asked about.
        #
        # De-duplicated by name: resolving a symbol the routing view
        # already settled must not list it twice.
        existing = [entry for entry in draft.symbols if entry.name != finding.name]
        draft.symbols = [finding, *existing]
        return self._performed(spec, RetrievalMode.DERIVED_VIEW, _settled(finding))
