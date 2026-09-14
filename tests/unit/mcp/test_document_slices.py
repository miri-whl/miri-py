"""The provider's document slices own their own tolerance and their types.

Two shapes were carried as bare documents and are not any more, and one
deliberately still is. The difference is what this pins.

`_Neighbourhood.edges` was `tuple[dict[str, JsonValue], ...]`. The walk
already parsed every edge into `_GraphEdge` to decide which ones it
could keep — then called `to_wire()` on each and threw the typed view
away before returning. The flattening now happens in `edge_list()`, the
one place that publishes.

`_ManifestSlice.api_index` stays a raw map, and that is not an oversight.
Declaring it `dict[str, _RawIndexEntry]` would validate the whole index
at once; one malformed entry would fail that parse, the caller's
`except ValidationError` fallback would yield an empty slice, and the
answer would be "sdk-manifest.json declares no api_index" — a single
junk row hiding every good one beside it. This project made that exact
mistake once already, on the templates index.

So the tolerance is per entry, and it moved onto the slice: the model
that owns the map owns what a broken row in it means.
"""

from __future__ import annotations

import pytest

from miri_py.mcp.provider.documents import (
    _ApiGraphSlice,
    _GraphEdge,
    _ManifestSlice,
)

pytestmark = pytest.mark.unit

GRAPH = {
    "nodes": {
        "a": {"type": "class"},
        "b": {"type": "class"},
        "c": {"type": "function"},
    },
    "edges": [
        {"from": "a", "to": "b", "relationship": "uses"},
        {"from": "b", "to": "c", "relationship": "extends"},
        "not an edge at all",
    ],
}


class TestTheNeighbourhoodKeepsItsEdgesTyped:
    """Parsed once, flattened once, at the point that publishes."""

    def test_edges_are_models_not_dicts(self) -> None:
        """The walk's own typed view survives into the answer."""
        found = _ApiGraphSlice.model_validate(GRAPH).neighbourhood("a", 2)
        assert found.edges
        assert all(isinstance(edge, _GraphEdge) for edge in found.edges)

    def test_the_published_edges_are_unchanged(self) -> None:
        """`edge_list()` publishes what the dicts used to carry."""
        found = _ApiGraphSlice.model_validate(GRAPH).neighbourhood("a", 2)
        assert found.edge_list() == [
            {"from": "a", "to": "b", "relationship": "uses"},
            {"from": "b", "to": "c", "relationship": "extends"},
        ]

    def test_a_publisher_field_we_do_not_declare_survives(self) -> None:
        """`extra="allow"`, so a future api-graph version loses nothing."""
        graph = {
            "nodes": {"a": {"type": "class"}, "b": {"type": "class"}},
            "edges": [{"from": "a", "to": "b", "weight": 3, "why": "new field"}],
        }
        published = _ApiGraphSlice.model_validate(graph).neighbourhood("a", 1)
        assert published.edge_list()[0]["why"] == "new field"

    def test_a_malformed_edge_is_skipped_not_coerced(self) -> None:
        """A half-read edge would connect the wrong things."""
        found = _ApiGraphSlice.model_validate(GRAPH).neighbourhood("a", 2)
        assert len(found.edge_list()) == 2


class TestTheIndexToleratesOneBadRow:
    """Per entry, not per document."""

    def test_a_broken_entry_does_not_hide_the_good_ones(self) -> None:
        """The failure this shape exists to prevent.

        Validate the map as a whole and these two rows take the other
        three down with them.
        """
        slice_ = _ManifestSlice.model_validate(
            {
                "api_index": {
                    "good_one": {"type": "function", "purpose": "does a thing"},
                    "good_two": {"type": "class", "purpose": "is a thing"},
                    "good_three": {"type": "function", "purpose": "another"},
                    "broken_list": ["not", "an", "object"],
                    "broken_scalar": 42,
                }
            }
        )
        entries = slice_.entries()
        assert sorted(entries) == ["good_one", "good_three", "good_two"]
        assert entries["good_one"].purpose == "does a thing"

    def test_no_index_is_distinct_from_an_empty_one(self) -> None:
        """`None` means the manifest declared none; `{}` means it declared none.

        The caller answers differently for absent, so the field stays
        optional rather than defaulting to an empty map.
        """
        assert _ManifestSlice.model_validate({}).api_index is None
        assert _ManifestSlice.model_validate({"api_index": {}}).api_index == {}
        assert _ManifestSlice.model_validate({"api_index": {}}).entries() == {}

    def test_entries_come_back_sorted(self) -> None:
        """The caller iterated `sorted(...)`; the order moved here with it."""
        slice_ = _ManifestSlice.model_validate(
            {
                "api_index": {
                    "zeta": {"type": "function", "purpose": "z"},
                    "alpha": {"type": "function", "purpose": "a"},
                }
            }
        )
        assert list(slice_.entries()) == ["alpha", "zeta"]
