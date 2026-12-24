"""Standard 0.9.0's two additions, both of which we asked for.

`matched` (§3.5.1) is required on every capped operation and must be
present even when nothing was cut. Before it, `truncated: true,
cap: 25` could not tell 26 selected items from 1,300, and an empty
capped view could not be told apart from absence, which matters because
this surface never proves absence. A consumer team reported both
against 0.8.6 and worked around them by refetching whole documents,
which is the silent loss MIRI-CONSUMER-040 exists to prevent.

`order` on a usage pattern is the other. `complexity` was the only
orderable fact a pattern carried, so every pattern at one level was
tied and the tie went to the directory walk: one SDK's "First typed
call" landed fourth on its author's machine (reported as C15).

The invariant worth protecting here is that `truncated` is DERIVED from
`matched` and `cap` rather than stored beside them. The standard says
the two agree exactly, and that draft-07 cannot express the relation,
so it asks a linter to enforce it. Deriving it means there is no pair
to set inconsistently.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Final

import jsonschema
import pytest
from pydantic import ValidationError

from miri_framework.mcp.envelope import (
    ApiIndexEnvelope,
    CappedEnvelope,
    GraphEnvelope,
    ListEnvelope,
    PatternsEnvelope,
)
from miri_py.constants.metadata import LearnerLevel
from miri_py.features.consume.engine.provider import LocalMetadataProvider
from miri_py.features.generate.engine.builders.patterns_builder import (
    ExtractedPattern,
    _in_declared_order,
)
from miri_py.features.generate.engine.parsers.example_annotations import metadata_in

#: A fixture variant whose api_index holds more entries than the cap.
VARIANT_ABOVE_THE_CAP: Final[str] = "adversarial"
#: A fixture variant that ships an api_index.
VARIANT_WITH_AN_INDEX: Final[str] = "miri"
#: A filter that selects nothing from any index.
NO_MATCH: Final[str] = "zz_no_such"

#: The vendored envelope schema, which is the one the linter validates
#: against and the one a consumer validates against.
ENVELOPE_SCHEMA: Path = (
    Path(__file__).resolve().parents[3]
    / "src/miri_py/schemas/discovery-envelope-v1.json"
)


@pytest.fixture(scope="module")
def envelope_schema() -> dict[str, object]:
    """The vendored discovery-envelope schema.

    Returns:
        The parsed schema.
    """
    parsed: dict[str, object] = json.loads(ENVELOPE_SCHEMA.read_text(encoding="utf-8"))
    return parsed


@pytest.mark.unit
class TestTruncatedCannotDisagreeWithTheCount:
    """One fact, one home. The relation the schema cannot express."""

    @pytest.mark.parametrize(
        ("matched", "cap", "expected"),
        [(0, 25, False), (25, 25, False), (26, 25, True), (1300, 25, True)],
    )
    def test_truncated_is_derived(self, matched: int, cap: int, expected: bool) -> None:
        """`matched` exceeds `cap` exactly when `truncated` is true.

        Args:
            matched: How many were selected.
            cap: The bound.
            expected: Whether the answer was cut.
        """
        assert CappedEnvelope(matched=matched, cap=cap).truncated is expected

    def test_there_is_no_truncated_to_set(self) -> None:
        """A caller cannot put the pair out of step, because the
        boolean is not a field.

        This is the whole reason it is computed. Four construction
        sites each passed their own boolean beside their own cap, and
        a fifth would have had to remember to agree.
        """
        envelope = CappedEnvelope(matched=99, cap=1)

        assert "truncated" not in type(envelope).model_fields
        assert envelope.to_wire()["truncated"] is True

    def test_supplying_the_boolean_is_refused(self) -> None:
        """A silent no-op is worse than a failure here.

        By default Pydantic ignores an unknown keyword, so
        `truncated=True` did nothing and said nothing. Three callers
        were relying on it: the published wire-format example, which
        then advertised a served page reporting no matches; the
        MIRI-CONSUMER-040 test whose entire job was to force
        truncation; and the recorded surface four consume suites answer
        from. None of them failed, and a grep found only one, because
        the other two pass expressions rather than literals. The model
        forbids extras now, so the next one fails here.
        """
        with pytest.raises(ValidationError, match="[Ee]xtra"):
            ApiIndexEnvelope(truncated=True)  # type: ignore[call-arg]

    def test_every_capped_envelope_carries_the_count(self) -> None:
        """All four capped operations, not three of them."""
        for built in (
            ListEnvelope(),
            ApiIndexEnvelope(),
            PatternsEnvelope(),
            GraphEnvelope(),
        ):
            wire = built.to_wire()

            assert "matched" in wire, type(built).__name__
            assert "cap" in wire, type(built).__name__


@pytest.mark.unit
class TestTheSurfaceSatisfiesTheSchema:
    """Validated against the schema itself, not against our reading."""

    @pytest.mark.parametrize(
        "operation",
        ["list", "api_index", "api_index_filtered", "api_index_empty", "graph"],
    )
    def test_a_capped_response_validates(
        self, operation: str, envelope_schema: dict[str, object]
    ) -> None:
        """Every capped operation passes `discovery-envelope-v1`.

        All five were REFUSED by the 0.9.0 schema before `matched`
        landed, with `'matched' is a required property`, and all five
        passed under 0.8.0. That pair is what makes this a conformance
        gap rather than a preference.

        Args:
            operation: Which call to make.
            envelope_schema: The vendored schema.
        """
        provider = LocalMetadataProvider()
        envelopes = {
            "list": lambda: provider.list_packages(),
            "api_index": lambda: provider.api_index("miri_py"),
            "api_index_filtered": lambda: provider.api_index("miri_py", "score"),
            "api_index_empty": lambda: provider.api_index("miri_py", "zz_no_such"),
            "graph": lambda: provider.graph("miri_py", "ApiEntryBuilder"),
        }

        jsonschema.validate(envelopes[operation]().to_wire(), envelope_schema)

    def test_an_empty_filter_is_not_absence(
        self, install_variant: Callable[[str], str]
    ) -> None:
        """`matched: 0` with `present: true` is the case §3.5.1 names.

        A filter that selected nothing from a document that exists used
        to be indistinguishable from the document being absent, and
        this operation never proves absence.

        Read from an installed fixture variant. miri's own metadata is
        generated at build time and untracked, so reading it made this
        test pass or fail by test order in CI.

        Args:
            install_variant: Installs a standard fixture variant.
        """
        package = install_variant(VARIANT_WITH_AN_INDEX)
        wire = LocalMetadataProvider().api_index(package, NO_MATCH).to_wire()

        assert wire["present"] is True
        assert wire["matched"] == 0
        assert wire["truncated"] is False

    def test_the_count_is_the_whole_selection(
        self, install_variant: Callable[[str], str]
    ) -> None:
        """Not the number shown, which is what `cap` already bounds.

        The adversarial variant's index is larger than the cap, and it
        is tracked, unlike miri's own build-time metadata.

        Args:
            install_variant: Installs a standard fixture variant.
        """
        package = install_variant(VARIANT_ABOVE_THE_CAP)
        wire = LocalMetadataProvider().api_index(package).to_wire()

        assert wire["truncated"] is True
        assert wire["matched"] > len(wire["entries"])
        assert len(wire["entries"]) == wire["cap"]

    def test_a_graph_walk_counts_past_its_cap(self) -> None:
        """The walk used to break AT the cap, so it never knew.

        Reporting a count it had stopped collecting would have been a
        guess, so the walk completes within the depth and the cap
        applies afterwards.

        Built from a constructed document rather than from this
        package's own metadata. That metadata is generated at build
        time and `miri generate` does not write an api-graph, so the
        first version of this test passed or failed by build order, and
        it could never reach the cap: miri's own graph is far smaller
        than fifty nodes.
        """
        from miri_framework.mcp.documents import _ApiGraphSlice
        from miri_framework.mcp.envelope import MAX_GRAPH_NODES

        reachable = MAX_GRAPH_NODES + 20
        graph = _ApiGraphSlice.model_validate(
            {
                "nodes": {f"N{index}": {"kind": "class"} for index in range(reachable)},
                "edges": [
                    {"from": "N0", "to": f"N{index}", "relationship": "uses"}
                    for index in range(1, reachable)
                ],
            }
        )

        walked = graph.neighbourhood("N0", 1)

        assert walked.matched == reachable
        assert len(walked.nodes) == MAX_GRAPH_NODES
        assert walked.truncated is True


@pytest.mark.unit
class TestAPatternCanDeclareItsPlace:
    """C15, granted by the standard rather than invented by us."""

    def test_the_label_is_read(self) -> None:
        """`Order:` beside `Complexity:`, as the reporter suggested."""
        declared = metadata_in("First typed call.\n\nComplexity: beginner\nOrder: 0\n")

        assert declared.order == 0
        assert declared.complexity is LearnerLevel.BEGINNER

    def test_an_absent_order_is_not_zero(self) -> None:
        """The distinction the whole field rests on.

        A pattern declaring nothing must not displace one declaring
        `order: 5`, and zero would put it first.
        """
        assert metadata_in("No order here.\n\nComplexity: beginner\n").order is None

    def test_an_unreadable_order_is_treated_as_undeclared(self) -> None:
        """A docstring is a foreign document, so the value is checked.

        Publishing 0 for `Order: soon` would put a typo at the front of
        the learning path, which is the same mistake
        `unrecognised_complexity` exists to avoid one label over.
        """
        for text in ("Order: soon", "Order: -1", "Order: 1.5", "Order:"):
            declared = metadata_in(f"A pattern.\n\nComplexity: beginner\n{text}\n")

            assert declared.order is None, text

    def test_declared_orders_lead_and_the_rest_follow(self) -> None:
        """§4.2.1, and stable for the patterns that declare nothing."""
        patterns = [
            ExtractedPattern(id="walked_first", order=None),
            ExtractedPattern(id="declared_two", order=2),
            ExtractedPattern(id="walked_second", order=None),
            ExtractedPattern(id="declared_zero", order=0),
        ]

        assert [p.id for p in _in_declared_order(patterns)] == [
            "declared_zero",
            "declared_two",
            "walked_first",
            "walked_second",
        ]

    def test_ties_keep_the_walk_order(self) -> None:
        """Equal values are a tie the producer breaks, the same way
        every build. The walk is already sorted, so the tie is stable.
        """
        patterns = [
            ExtractedPattern(id="b", order=1),
            ExtractedPattern(id="a", order=1),
        ]

        assert [p.id for p in _in_declared_order(patterns)] == ["b", "a"]


@pytest.mark.unit
class TestTheExamplesTeachAValidEnvelope:
    """The wire-format examples are documentation, so they are checked.

    `read_wire_envelopes.py` exists to show a reader what a §4 response
    looks like. It passed `truncated=False` beside one entry, and when
    `truncated` became derived that argument was silently ignored, so
    the example went on claiming to show a served page while reporting
    `matched: 0`. Nothing caught it, because nothing validated the
    examples against the schema they illustrate. A wrong example is
    worse than no example: a reader copies it.
    """

    def test_every_published_example_validates(
        self, envelope_schema: dict[str, object]
    ) -> None:
        """Each envelope the examples build passes the schema.

        Named rather than discovered. Walking the module with `vars`
        and `getattr` would be the probing this project forbids, and
        it also picks up `classify` and `main`, which build nothing.

        Args:
            envelope_schema: The vendored schema.
        """
        from miri_framework.examples.read_wire_envelopes import (
            absent,
            failed,
            served,
        )
        from miri_framework.mcp.envelope import DiscoveryErrorCode

        built = [served(), absent(), failed(DiscoveryErrorCode.PACKAGE_NOT_INSTALLED)]

        for envelope in built:
            jsonschema.validate(envelope.to_wire(), envelope_schema)

    def test_the_served_page_counts_what_it_carries(self) -> None:
        """A served page reporting `matched: 0` beside an entry is the
        inconsistency the count exists to prevent, and an example is
        the last place it should appear.
        """
        from miri_framework.examples.read_wire_envelopes import served

        wire = served().to_wire()

        assert wire["matched"] >= len(wire["entries"])
        assert wire["matched"] > 0
