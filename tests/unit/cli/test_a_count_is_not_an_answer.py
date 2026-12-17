"""A reader asking what changed was counted, not told.

Reported as C4 by a coding agent using miri to write a real call. Task
3.3 answered "57 releases; 13 deprecations or removals to read" and
nothing else, so the agent opened the package's markdown changelog
itself and found `client.typed.alerts.create_tenant_alert(data)` there.
Miri had already fetched the document that line came from.

The count is the right summary. It was the only thing reported, which
is a different defect from reporting it wrongly.

One thing this does NOT fix, and the distinction matters because the
report attributes it to us: the reporter's `changelog.json` had each
bullet flattened to its bold label, so 268 of its 960 items read
"ADDED" or "NEW". `miri generate` writes five artifacts and that file
is not among them; nothing in miri builds it. Relaying it verbatim
under §3.2 means a publisher whose extraction dropped the content
shows up here as a list of labels, which is their document saying
little and is something a reader can now see. A count hid it.
"""

from __future__ import annotations

import io

import pytest
from rich.console import Console

from miri_framework.consume.brief.readers import recent_changes
from miri_framework.consume.models import ConsumptionBrief, ReleaseChanges
from miri_framework.mcp.envelope import DocumentEnvelope
from miri_py.features.consume.cli.render import render_brief
from miri_py.features.consume.service.consume import ConsumePayload

#: The reporter's own release, as their changelog shapes it.
CHANGELOG: dict[str, object] = {
    "releases": [
        {
            "version": "0.8.6",
            "added": [
                {"summary": "Raw: client.alerts.create_tenant_alert(data)"},
                {"summary": "Typed: client.typed.alerts.create_tenant_alert(data)"},
            ],
            "deprecated": [{"summary": "ADDED"}],
        },
        {"version": "0.8.5", "fixed": [{"summary": "FIXED"}]},
    ]
}


def _rendered(brief: ConsumptionBrief) -> str:
    """The terminal rendering of a brief, as plain text.

    Args:
        brief: The brief to render.

    Returns:
        What a reader would see.
    """
    out = io.StringIO()
    render_brief(Console(file=out, width=200, no_color=True), brief)
    return out.getvalue()


@pytest.mark.unit
class TestTheChangelogsOwnWordsAreRelayed:
    """The content, beside the count rather than instead of it."""

    def test_the_items_are_read_from_the_document(self) -> None:
        """The line the reporter went to the markdown to find."""
        found = recent_changes(DocumentEnvelope(document=CHANGELOG))

        assert (
            ReleaseChanges(
                version="0.8.6",
                section="added",
                summary="Typed: client.typed.alerts.create_tenant_alert(data)",
            )
            in found
        )

    def test_a_label_only_item_is_relayed_as_written(self) -> None:
        """§3.2 is verbatim, and the publisher's gap becomes visible.

        Trimming or hiding these would be the trimming §3.2 forbids,
        and would also hide that their extraction dropped the content.
        """
        summaries = [
            entry.summary
            for entry in recent_changes(DocumentEnvelope(document=CHANGELOG))
        ]

        assert "FIXED" in summaries

    def test_a_migration_guide_is_not_mistaken_for_a_changelog(self) -> None:
        """It has no `releases`, and must not be read as empty."""
        assert recent_changes(DocumentEnvelope(document={"from_version": "1"})) == []

    def test_a_shape_we_do_not_recognise_yields_nothing(self) -> None:
        """Never a crash, and never an invented item."""
        assert recent_changes(DocumentEnvelope(document=[])) == []


@pytest.mark.unit
class TestBothChannelsCarryTheChanges:
    """#16's rule: a fact added to the brief reaches both channels."""

    def test_the_terminal_prints_the_items(self) -> None:
        """Grouped by release, so a reader sees which version."""
        brief = ConsumptionBrief(
            package="sdk",
            recent_changes=recent_changes(DocumentEnvelope(document=CHANGELOG)),
        )

        shown = _rendered(brief)

        assert "What the newest releases say changed" in shown
        assert "client.typed.alerts.create_tenant_alert(data)" in shown
        assert "0.8.6" in shown

    def test_the_json_carries_the_same_items(self) -> None:
        """Added to one channel only is how #16 happened."""
        assert "recent_changes" in ConsumePayload.model_fields

    def test_a_brief_without_changes_prints_no_section(self) -> None:
        """An empty heading reads as "nothing changed"."""
        assert "What the newest releases say changed" not in _rendered(
            ConsumptionBrief(package="sdk")
        )
