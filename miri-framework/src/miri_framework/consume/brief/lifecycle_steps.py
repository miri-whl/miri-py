"""The three read-steps that read `lifecycle.json`.

Split out of `builder.py` for the 700-line cap, as a mixin rather than
free functions: each step needs the builder's provider, its step
bookkeeping and the draft, so making them standalone would mean
passing the builder in and calling it something else.

They are grouped because they share a document. `lifecycle` reads the
support status, and the other two project the advisory and update
pointers out of the same file, recording them without resolving one.
"""

from __future__ import annotations

from typing import Protocol

from ...mcp.envelope import AbsentEnvelope, DocumentEnvelope
from ...mcp.provider import MetadataProvider
from ..models import DocumentState, StepOutcome
from ..vocabulary import Attribution, RetrievalMode, SkipReason
from .draft import _Draft
from .readers import _read_lifecycle
from .steps import StepSpec


class _Host(Protocol):
    """What these steps need from the builder they are mixed into.

    A mixin's `self` is whatever class took it in, so nothing checked
    that the three members it reaches for exist, or that it called
    them with the arguments they take. Stating the requirement here
    puts the mixin back under the type checker without passing the
    builder in and calling it something else.
    """

    provider: MetadataProvider

    def _skip(
        self, spec: StepSpec, reason: SkipReason, detail: str = ""
    ) -> StepOutcome:
        """Record a step that did not run."""
        ...

    def _performed(
        self, spec: StepSpec, retrieval: RetrievalMode, detail: str = ""
    ) -> StepOutcome:
        """Record a step that ran."""
        ...


class LifecycleSteps(_Host, Protocol):
    """The `lifecycle`, `advisory_sources` and `update_check` steps."""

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
        draft.lifecycle = _read_lifecycle(envelope, draft.purl)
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
