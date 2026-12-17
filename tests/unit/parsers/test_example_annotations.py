"""How an example annotates itself, extracted from the extractor.

Three chains of literals lived inline in `example_extractor`: a six-arm
if/elif over docstring labels that reached nesting depth 8, the two ways
steps are written, and the bare numbers that classify complexity.

These tests pin the behaviour across the move, so the split is a
refactor rather than a rewrite.
"""

from __future__ import annotations

import ast

import pytest

from miri_py.constants.metadata import (
    COMPLEXITY_ADVANCED,
    COMPLEXITY_BEGINNER,
    COMPLEXITY_INTERMEDIATE,
)
from miri_py.features.generate.engine.parsers.example_annotations import (
    DEFAULT_CATEGORY,
    DEFAULT_COMPLEXITY,
    DEFAULT_ESTIMATED_TIME,
    DOCSTRING_LABELS,
    ValueShape,
    assess_complexity,
    bulleted_steps,
    complexity_weight,
    label_for,
    metadata_in,
    numbered_steps,
    steps_in,
)


class TestLabels:
    """The `Label:` lines a docstring may declare."""

    @pytest.mark.parametrize("label", DOCSTRING_LABELS)
    def test_each_label_matches_its_own_line(self, label) -> None:
        """A label recognises the line it describes."""
        assert label.matches(f"{label.label}: something")

    def test_prose_matches_nothing(self) -> None:
        """An ordinary sentence declares no label."""
        assert label_for("This is just a description.") is None

    def test_a_colon_alone_is_not_a_label(self) -> None:
        """Only the declared labels count."""
        assert label_for("Note: not one of ours") is None

    @pytest.mark.parametrize(
        ("line", "field", "expected"),
        [
            ("Complexity: Beginner", "complexity", "beginner"),
            ("Category: Setup", "category", "setup"),
            ("Tags: cli, quickstart", "tags", ["cli", "quickstart"]),
            ("Estimated time: 5 minutes", "estimated_time", "5 minutes"),
            ("Prerequisites: a, b", "prerequisites", ["a", "b"]),
            ("Related patterns: x, y", "related_patterns", ["x", "y"]),
        ],
    )
    def test_value_shapes(self, line: str, field: str, expected: object) -> None:
        """Each label parses its value the way its shape declares."""
        label = label_for(line)

        assert label is not None
        assert label.field == field
        assert label.value_in(line) == expected

    def test_explicit_none_records_nothing(self) -> None:
        """`Prerequisites: none` declares an absence, not a value.

        The chain recorded no key in that case while still marking the
        metadata section started; both are preserved.
        """
        label = label_for("Prerequisites: none")

        assert label is not None
        assert label.value_in("Prerequisites: none") is None

    def test_every_shape_is_used(self) -> None:
        """No shape exists that nothing declares."""
        assert {label.shape for label in DOCSTRING_LABELS} == set(ValueShape)


class TestMetadata:
    """The whole docstring, read at once."""

    def test_full_docstring(self) -> None:
        """Name, prose and every label."""
        result = metadata_in(
            "Quickstart demo\n\n"
            "    Shows the basic flow.\n"
            "    Second prose line.\n\n"
            "    Complexity: Beginner\n"
            "    Tags: cli, quickstart\n"
            "    Prerequisites: none\n"
        )

        assert result.name == "Quickstart demo"
        assert result.description == "Shows the basic flow. Second prose line."
        assert result.complexity == "beginner"
        assert result.tags == ["cli", "quickstart"]
        # "Prerequisites: none" declares none, so the field keeps its
        # default rather than the word.
        assert result.prerequisites == []

    def test_no_docstring(self) -> None:
        """Nothing declared means every field takes its default.

        This asserted an empty mapping, and the reader then supplied a
        default per key at each read — the same eight defaults written
        in two places. They are declared on the model now.
        """
        for declared in (metadata_in(None), metadata_in("")):
            assert declared.name == ""
            assert declared.description == ""
            assert declared.complexity == DEFAULT_COMPLEXITY
            assert declared.category == DEFAULT_CATEGORY
            assert declared.estimated_time == DEFAULT_ESTIMATED_TIME
            assert declared.tags == []
            assert declared.prerequisites == []
            assert declared.related_patterns == []

    def test_prose_after_a_label_is_not_description(self) -> None:
        """Only prose before the first label describes the example."""
        result = metadata_in(
            "Title\n\n    Real description.\n\n"
            "    Category: Setup\n\n    Trailing note.\n"
        )

        assert result.description == "Real description."

    def test_name_comes_from_the_first_line(self) -> None:
        """`split` always yields a first line, so this never fails."""
        assert metadata_in("Only a title").name == "Only a title"


class TestSteps:
    """The two ways an example writes its steps."""

    def test_numbered_comments(self) -> None:
        """Numbered code comments become the steps."""
        assert numbered_steps("# 1. setup\n# 2. run\ncode()") == [
            "1. setup",
            "2. run",
        ]

    def test_no_numbered_comments(self) -> None:
        """Ordinary comments are not steps."""
        assert numbered_steps("# just a note\ncode()") == []

    def test_bulleted_under_a_heading(self) -> None:
        """Bullets under `Steps:` become the steps."""
        assert bulleted_steps("T\n\nSteps:\n- first\n- second\n") == [
            "first",
            "second",
        ]

    def test_bullets_stop_at_the_next_paragraph(self) -> None:
        """The list ends at the first non-bullet line."""
        assert bulleted_steps("Steps:\n- one\n\nSomething else\n- two") == ["one"]

    def test_bullets_before_the_heading_are_ignored(self) -> None:
        """Only bullets after `Steps:` count."""
        assert bulleted_steps("- stray\nSteps:\n- real") == ["real"]

    def test_code_comments_win_over_the_docstring(self) -> None:
        """The docstring is the fallback, not an addition."""
        assert steps_in("# 1. from code", "Steps:\n- from docstring") == [
            "1. from code"
        ]

    def test_docstring_used_when_code_declares_none(self) -> None:
        """With no numbered comments, the docstring answers."""
        assert steps_in("code()", "Steps:\n- from docstring") == ["from docstring"]

    def test_neither(self) -> None:
        """No steps anywhere is an empty list, not None."""
        assert steps_in("code()", None) == []


class TestComplexity:
    """What makes an example count as involved."""

    @pytest.mark.parametrize(
        ("source", "weight"),
        [
            ("if x:\n    pass", 1),
            ("for i in y:\n    pass", 1),
            ("def f():\n    pass", 2),
            ("class C:\n    pass", 2),
            ("[i for i in x]", 1),
            ("x = 1", 0),
        ],
    )
    def test_node_weights(self, source: str, weight: int) -> None:
        """Each counted node contributes what the constants say."""
        tree = ast.parse(source)
        top = max((complexity_weight(node) for node in ast.walk(tree)), default=0)

        assert top == weight

    @pytest.mark.parametrize(
        ("source", "level"),
        [
            ("x = 1", COMPLEXITY_BEGINNER),
            ("if x:\n    y = 1", COMPLEXITY_INTERMEDIATE),
            (
                "class A:\n    def f(self):\n        for i in x:\n"
                "            if i:\n                pass",
                COMPLEXITY_ADVANCED,
            ),
        ],
    )
    def test_bands(self, source: str, level: str) -> None:
        """The three bands, as the bare-number chain had them."""
        assert assess_complexity(source) == level

    def test_unparseable_is_the_simplest_level(self) -> None:
        """Source that will not parse is reported, not raised."""
        assert assess_complexity("def (") == COMPLEXITY_BEGINNER

    def test_a_long_trivial_file_is_not_beginner(self) -> None:
        """The line count is part of the first band, not just score."""
        assert assess_complexity("\n".join(f"x{i} = {i}" for i in range(10))) == (
            COMPLEXITY_INTERMEDIATE
        )
