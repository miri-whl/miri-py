"""Our event kinds are the schema's event kinds.

`agent-event-v1.json` declares the closed set. Our `EventKind` declared
six of them while the re-synced schema declared seven, and nothing
noticed: a binding firing `package.replaced` would have been rejected by
our own parser as an unknown kind, and the standard's newest trigger
would have been unimplementable without anyone being told why.

This is the same gap the check-definition coverage guard closes on the
other side — a vendored vocabulary that our model is allowed to lag.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from miri_py.integration.events import EventKind, TaskId

SCHEMA = (
    Path(__file__).resolve().parents[3]
    / "src/miri_py/schemas/agent-event-v1.json"
)


def declared_kinds() -> set[str]:
    """Every `kind` the vendored event schema admits.

    Returns:
        The enum values from `agent-event-v1.json`.
    """
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    return set(schema["properties"]["kind"]["enum"])


@pytest.mark.unit
class TestEventVocabulary:
    """The closed set is closed on both sides."""

    def test_the_schema_was_found(self):
        """A missing schema would make every test below vacuous."""
        assert SCHEMA.is_file(), SCHEMA

    def test_we_implement_every_kind_the_schema_declares(self):
        """A kind we lack is a trigger a binding cannot fire at us."""
        missing = declared_kinds() - {kind.value for kind in EventKind}
        assert not missing, f"schema declares kinds we do not model: {sorted(missing)}"

    def test_we_invent_no_kind_the_schema_does_not(self):
        """A kind we invent is one no other binding will send or accept."""
        extra = {kind.value for kind in EventKind} - declared_kinds()
        assert not extra, f"we model kinds the schema does not declare: {sorted(extra)}"

    @pytest.mark.parametrize("kind", list(EventKind), ids=lambda k: k.value)
    def test_every_kind_routes_to_at_least_one_task(self, kind: EventKind):
        """A kind with no task is a trigger that can fire and do nothing."""
        assert kind.tasks(), kind

    @pytest.mark.parametrize("kind", list(EventKind), ids=lambda k: k.value)
    def test_every_routed_task_exists(self, kind: EventKind):
        """Typed so a kind cannot name a task the Map does not have."""
        assert all(isinstance(task, TaskId) for task in kind.tasks())

    def test_only_the_replacement_trigger_routes_to_two_tasks(self):
        """§3.1: six are one-per-task, and the seventh is the exception.

        Pinned because a second multi-task kind is a design decision
        about the contract, not something that should arrive quietly.
        """
        multi = {kind.value for kind in EventKind if len(kind.tasks()) > 1}
        assert multi == {EventKind.PACKAGE_REPLACED.value}

    def test_the_replacement_trigger_reads_the_surface_before_judging_it(self):
        """The order is normative, not incidental.

        "What is here now" has to be settled before any judgement about
        it means anything, so §3.1 precedes §3.5.
        """
        assert EventKind.PACKAGE_REPLACED.tasks() == (TaskId.FIRST_USE, TaskId.SECURITY)
