"""What a docstring declares, and what stands when it declares nothing.

`metadata_in` returned `dict[str, JsonValue]` over a closed vocabulary:
six labels in `DOCSTRING_LABELS`, plus `name` from the first line and
`description` from the leading prose. The reader in `example_patterns`
then pulled each field back out by string key with its own default —
the same eight names and five defaults written in two places.
"""

import pytest

from miri_py.features.generate.engine.parsers.example_annotations import (
    DEFAULT_CATEGORY,
    DEFAULT_COMPLEXITY,
    DEFAULT_ESTIMATED_TIME,
    DOCSTRING_LABELS,
    ExampleAnnotations,
    metadata_in,
)


@pytest.mark.unit
class TestVocabularyIsClosed:
    """Every label has a field, and every field a home."""

    def test_each_label_names_a_field_on_the_model(self):
        """A label whose field the model lacks parses to nowhere."""
        modelled = set(ExampleAnnotations.model_fields)
        for label in DOCSTRING_LABELS:
            assert label.field in modelled, label.field

    def test_the_model_adds_only_what_is_not_a_label(self):
        """`name` and `description` come from the docstring's shape.

        `unrecognised_complexity` is the third: it carries what a
        `Complexity:` label declared when that was not a level, so the
        caller can measure the code instead of publishing a default
        invented from a typo. No label produces it.
        """
        modelled = set(ExampleAnnotations.model_fields)
        from_labels = {label.field for label in DOCSTRING_LABELS}
        assert modelled - from_labels == {
            "name",
            "description",
            "unrecognised_complexity",
        }


@pytest.mark.unit
class TestDefaults:
    """Declared once, on the field."""

    def test_an_undeclared_file_takes_every_default(self):
        """`metadata_in(None)` was `{}` and the reader defaulted per key."""
        declared = metadata_in(None)
        assert declared.complexity == DEFAULT_COMPLEXITY
        assert declared.category == DEFAULT_CATEGORY
        assert declared.estimated_time == DEFAULT_ESTIMATED_TIME
        assert declared.name == ""
        assert declared.tags == []

    def test_a_declared_field_wins(self):
        """The docstring overrides the default."""
        declared = metadata_in("Title\n\n    Complexity: Advanced\n")
        assert declared.complexity == "advanced"
        assert declared.category == DEFAULT_CATEGORY


@pytest.mark.unit
class TestKeyPointsWasNeverDeclarable:
    """A read that could only ever return its default."""

    def test_no_label_produces_key_points(self):
        """`example_patterns` read `metadata.get("key_points", [])` from a
        mapping no docstring label can put `key_points` into, so the
        published `explanation.key_points` has always been empty. Kept
        empty deliberately rather than invented: giving it a source
        would change what the document says."""
        assert "key_points" not in {label.field for label in DOCSTRING_LABELS}
        assert "key_points" not in ExampleAnnotations.model_fields
