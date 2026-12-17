"""The two derived views: `patterns` (§3.7) and `graph` (§3.8).

Driven against the standard's own fixtures, like the rest of the surface
suite. These operations are what make the Consumption Map's
"context-budgeted by design" claim true rather than aspirational — every
rule here exists to stop a routing answer becoming a document dump.
"""

from __future__ import annotations

import pytest

from miri_framework.mcp.envelope import (
    AbsentEnvelope,
    ErrorEnvelope,
    GraphEnvelope,
    PatternsEnvelope,
)
from miri_py.features.consume.engine.provider import (
    MAX_PATTERN_ENTRIES,
    MetadataProvider,
)

# The graph tests drive this package: no upstream fixture variant ships an
# `api-graph.json`, so a fixture-based graph test skips and the walk goes
# unexercised — which is how these operations shipped untested once already.
GRAPH_PACKAGE = "miri_py"
# The concrete provider class; renamed from MetadataProvider in C2
# when that name became the framework protocol, which regenerated the
# api-graph without the old node.
GRAPH_SYMBOL = "LocalMetadataProvider"


class TestPatterns:
    """§3.7 — a filtered view, each entry whole."""

    @pytest.mark.unit
    @pytest.mark.conformance("MIRI-SURFACE-010")
    def test_it_serves_the_declared_patterns(self, install_variant) -> None:
        """The conforming fixture's patterns come back as pattern objects."""
        package = install_variant("miri")
        envelope = MetadataProvider().patterns(package)

        assert isinstance(envelope, PatternsEnvelope)
        assert envelope.patterns
        assert envelope.cap == MAX_PATTERN_ENTRIES

    @pytest.mark.unit
    def test_each_entry_is_carried_whole(self, install_variant) -> None:
        """§3.7: entries are not reduced to a summary.

        A pattern is only useful entire — the explanation and its notes
        are the part that changes what a caller writes. That is also why
        the cap is 10 rather than the index's 25: the budget is context,
        not rows.
        """
        package = install_variant("miri")
        envelope = MetadataProvider().patterns(package)

        first = envelope.patterns[0]
        assert "code" in first, "the code is part of the pattern"
        assert "explanation" in first or "description" in first

    @pytest.mark.unit
    def test_query_does_not_search_code(self, install_variant) -> None:
        """§3.7 excludes `code` from `query`, deliberately.

        A substring hit inside an implementation would surface a pattern
        whose description never claims the thing the caller asked about —
        a different question than the one asked.
        """
        package = install_variant("miri")
        provider = MetadataProvider()

        every = provider.patterns(package)
        code_only = {
            token
            for entry in every.patterns
            for token in str(entry.get("code", "")).split()
            if token.isalpha() and len(token) > 4
        }
        described = " ".join(
            f"{entry.get('id', '')} {entry.get('name', '')} {entry.get('description', '')}"
            for entry in every.patterns
        ).lower()

        for token in code_only:
            if token.lower() in described:
                continue  # the word also appears in prose; not a discriminator
            assert (
                provider.patterns(package, query=token).patterns == []
            ), f"{token!r} appears only in code and still matched"
            break

    @pytest.mark.unit
    def test_filters_compose(self, install_variant) -> None:
        """Every supplied filter must match, not any of them."""
        package = install_variant("miri")
        provider = MetadataProvider()

        matched = provider.patterns(package, category="basic_usage")
        contradictory = provider.patterns(
            package, category="basic_usage", complexity="no-such-complexity"
        )

        assert (
            contradictory.patterns == []
        ), "a filter that matches nothing must exclude, not be ignored"
        assert len(contradictory.patterns) <= len(matched.patterns)

    @pytest.mark.unit
    def test_ordering_is_stable_across_requests(self, install_variant) -> None:
        """§3.7: ordered by id, so two identical requests agree."""
        package = install_variant("miri")
        provider = MetadataProvider()

        first = [entry.get("id") for entry in provider.patterns(package).patterns]
        second = [entry.get("id") for entry in provider.patterns(package).patterns]

        assert first == second
        assert first == sorted(first, key=lambda value: str(value).casefold())

    @pytest.mark.unit
    def test_a_package_with_no_patterns_document_is_absent(
        self, install_variant
    ) -> None:
        """Absent when the parent document is absent — not an error."""
        package = install_variant("bare")
        envelope = MetadataProvider().patterns(package)

        assert isinstance(envelope, AbsentEnvelope)
        assert envelope.present is False

    @pytest.mark.unit
    def test_a_cursor_is_rejected(self, install_variant) -> None:
        """This surface is stateless; a cursor is refused, not ignored."""
        package = install_variant("miri")
        envelope = MetadataProvider().patterns(package, cursor="anything")

        assert isinstance(envelope, ErrorEnvelope)
        assert envelope.error.code.value == "INVALID_CURSOR"


class TestGraph:
    """§3.8 — the neighbourhood of one symbol, ordered but not continuable."""

    @pytest.mark.unit
    def test_an_unknown_symbol_is_present_and_empty(self, own_agent_metadata) -> None:
        """The subtlest rule in §3.8.

        A graph declaring no relationships for a name is NOT the document
        being absent, and it is NOT evidence the symbol does not exist —
        that is `resolve`'s question. Answering absent here would let a
        caller read "no declared neighbours" as "no such symbol".

        Driven against this package rather than a fixture: none of the
        upstream variants ship an `api-graph.json`, so a fixture-based
        test would skip and the walk would go unexercised.

        `own_agent_metadata` is what makes that true. The graph is a
        build artifact, gitignored, and `include-api-graph` is false in
        this project's own config — so it exists on a machine where
        someone has run a build and nowhere else. Asking for the fixture
        is how the test stops depending on ambient developer state.
        """
        envelope = MetadataProvider().graph(GRAPH_PACKAGE, "NoSuchSymbolAnywhere")

        assert isinstance(envelope, GraphEnvelope)
        assert envelope.present is True
        assert envelope.nodes == {}
        assert envelope.edges == []

    @pytest.mark.unit
    def test_a_known_symbol_returns_its_neighbourhood(self, own_agent_metadata) -> None:
        """The walk reaches neighbours and reports its depth."""
        envelope = MetadataProvider().graph(GRAPH_PACKAGE, GRAPH_SYMBOL, depth=1)

        assert isinstance(envelope, GraphEnvelope)
        assert GRAPH_SYMBOL in envelope.nodes
        assert envelope.depth == 1

    @pytest.mark.unit
    def test_depth_bounds_the_walk(self, own_agent_metadata) -> None:
        """More hops reach at least as much, never less."""
        provider = MetadataProvider()
        near = provider.graph(GRAPH_PACKAGE, GRAPH_SYMBOL, depth=1)
        far = provider.graph(GRAPH_PACKAGE, GRAPH_SYMBOL, depth=3)

        assert set(near.nodes) <= set(far.nodes)

    @pytest.mark.unit
    def test_the_cap_wins_over_depth(self, own_agent_metadata) -> None:
        """§3.8: depth bounds the walk, the cap bounds the answer.

        A neighbourhood cut short reports `truncated`, because a caller
        cannot otherwise tell a small neighbourhood from a cut one.
        """
        envelope = MetadataProvider().graph(GRAPH_PACKAGE, GRAPH_SYMBOL, depth=99)

        assert isinstance(envelope, GraphEnvelope)
        assert len(envelope.nodes) <= envelope.cap
        if len(envelope.nodes) == envelope.cap:
            assert envelope.truncated is True

    @pytest.mark.unit
    def test_a_cursor_is_always_rejected(self, install_variant) -> None:
        """§3.8: graph is ordered, not continuable — there is no cursor.

        It sits among the bounded operations because its answer is
        *ordered*, not because it can be resumed. A surface that accepted
        a cursor here would imply a continuation that does not exist.
        """
        envelope = MetadataProvider().graph(
            GRAPH_PACKAGE, GRAPH_SYMBOL, cursor="anything"
        )

        assert isinstance(envelope, ErrorEnvelope)
        assert envelope.error.code.value == "INVALID_CURSOR"

    @pytest.mark.unit
    def test_a_malformed_symbol_is_invalid_input(self, install_variant) -> None:
        """§3.0's symbol grammar is enforced before anything is read."""
        envelope = MetadataProvider().graph(GRAPH_PACKAGE, "not a symbol!")

        assert isinstance(envelope, ErrorEnvelope)
        assert envelope.error.code.value == "INVALID_INPUT"

    @pytest.mark.unit
    def test_every_returned_edge_is_internal_to_the_answer(
        self, own_agent_metadata
    ) -> None:
        """An edge may not point at a node the caller was not given.

        A dangling edge is worse than a missing one: it names a symbol
        the response does not describe, which reads as a claim about
        something the caller cannot see.
        """
        envelope = MetadataProvider().graph(GRAPH_PACKAGE, GRAPH_SYMBOL, depth=3)

        assert isinstance(envelope, GraphEnvelope)
        for edge in envelope.edges:
            assert edge.get("from") in envelope.nodes
            assert edge.get("to") in envelope.nodes


class TestGraphEdgeAlignment:
    """A malformed edge must not displace a valid one.

    The walk used to pair raw edges with parsed ones positionally, via
    ``zip(self.edges, self.typed_edges(), strict=False)``. Parsing skips
    malformed entries, so one bad edge shifted every later pairing by
    one — and ``strict=False`` dropped the tail silently rather than
    raising. The result was a caller receiving a malformed edge in place
    of a valid one. Edges now serialize from the parsed model, so there
    is nothing to misalign.
    """

    @pytest.mark.unit
    def test_a_malformed_edge_does_not_shift_the_ones_after_it(self) -> None:
        from miri_py.features.consume.engine.provider import _ApiGraphSlice

        graph = _ApiGraphSlice.model_validate(
            {
                "nodes": {"A": {"kind": "class"}, "B": {"kind": "class"}},
                "edges": [
                    "this is not an edge",
                    {"from": "A", "to": "B", "kind": "calls"},
                ],
            }
        )

        found = graph.neighbourhood("A", 1)

        assert found.edge_list() == [{"from": "A", "to": "B", "kind": "calls"}]

    @pytest.mark.unit
    def test_the_last_edge_survives_a_malformed_earlier_one(self) -> None:
        """`strict=False` used to truncate the tail on a length mismatch."""
        from miri_py.features.consume.engine.provider import _ApiGraphSlice

        graph = _ApiGraphSlice.model_validate(
            {
                "nodes": {name: {} for name in ("A", "B", "C")},
                "edges": [
                    {"from": "A", "to": "B"},
                    12345,
                    {"from": "B", "to": "C"},
                ],
            }
        )

        found = graph.neighbourhood("A", 2)

        assert found.edge_list() == [
            {"from": "A", "to": "B"},
            {"from": "B", "to": "C"},
        ]

    @pytest.mark.unit
    def test_publisher_fields_on_an_edge_survive_the_round_trip(self) -> None:
        """Routing through the model must not drop what we do not model."""
        from miri_py.features.consume.engine.provider import _ApiGraphSlice

        graph = _ApiGraphSlice.model_validate(
            {
                "nodes": {"A": {}, "B": {}},
                "edges": [{"from": "A", "to": "B", "weight": 3, "why": "calls"}],
            }
        )

        assert graph.neighbourhood("A", 1).edge_list() == [
            {"from": "A", "to": "B", "weight": 3, "why": "calls"}
        ]

    @pytest.mark.unit
    def test_an_edge_leaving_the_neighbourhood_is_omitted(self) -> None:
        """It would point at a node the caller was never given."""
        from miri_py.features.consume.engine.provider import _ApiGraphSlice

        graph = _ApiGraphSlice.model_validate(
            {
                "nodes": {name: {} for name in ("A", "B", "C")},
                "edges": [{"from": "A", "to": "B"}, {"from": "B", "to": "C"}],
            }
        )

        found = graph.neighbourhood("A", 1)

        assert found.names() == frozenset({"A", "B"})
        assert found.edge_list() == [{"from": "A", "to": "B"}]

    @pytest.mark.unit
    def test_breadth_first_order_survives_into_the_node_map(self) -> None:
        """§3.8's answer is ordered; a dict keeps insertion order."""
        from miri_py.features.consume.engine.provider import _ApiGraphSlice

        graph = _ApiGraphSlice.model_validate(
            {
                "nodes": {name: {} for name in ("A", "B", "C")},
                "edges": [{"from": "A", "to": "B"}, {"from": "B", "to": "C"}],
            }
        )

        assert list(graph.neighbourhood("A", 2).node_map()) == ["A", "B", "C"]


class TestDispatchTable:
    """Every operation is wired, and a missing one cannot pass silently."""

    @pytest.mark.unit
    def test_every_contract_operation_has_a_handler(self) -> None:
        """The old chain fell through to api_index for anything unmatched.

        A new operation added to the enum and given a tool, but not a
        dispatch branch, answered every call with an api-index for the
        package — a confident wrong answer rather than a failure.
        """
        from miri_framework.mcp.envelope import Operation
        from miri_framework.mcp.server import _HANDLERS

        assert frozenset(_HANDLERS) == frozenset(Operation)

    @pytest.mark.unit
    def test_every_advertised_tool_maps_to_a_handled_operation(self) -> None:
        """A tool whose operation has no handler would raise on call."""
        from miri_framework.mcp.server import _HANDLERS, TOOLS

        assert all(tool.operation in _HANDLERS for tool in TOOLS)

    @pytest.mark.unit
    def test_the_import_guard_names_what_is_missing(self) -> None:
        """The guard has to be actionable, not just loud."""
        from miri_framework.mcp.server import _UNHANDLED_OPERATIONS

        assert frozenset() == _UNHANDLED_OPERATIONS


class TestArgumentSentinels:
    """ "" means unset, and the model that says so does the translating."""

    @pytest.mark.unit
    def test_an_empty_string_reaches_the_provider_as_none(self) -> None:
        from miri_framework.mcp.server import ToolArguments

        args = ToolArguments()

        assert args.optional_query() is None
        assert args.optional_cursor() is None
        assert args.optional_category() is None
        assert args.optional_complexity() is None

    @pytest.mark.unit
    def test_a_supplied_value_passes_through_unchanged(self) -> None:
        from miri_framework.mcp.server import ToolArguments

        args = ToolArguments(query="greet", cursor="abc", category="setup")

        assert args.optional_query() == "greet"
        assert args.optional_cursor() == "abc"
        assert args.optional_category() == "setup"

    @pytest.mark.unit
    def test_depth_zero_and_omitted_depth_mean_the_same_thing(self) -> None:
        """A zero-hop neighbourhood is just the symbol itself.

        Both take the contract default rather than one meaning "no hops"
        — which is why depth is an int sentinel and not `int | None`.
        """
        from miri_framework.mcp.server import ToolArguments

        assert ToolArguments().optional_depth() is None
        assert ToolArguments(depth=0).optional_depth() is None
        assert ToolArguments(depth=2).optional_depth() == 2
