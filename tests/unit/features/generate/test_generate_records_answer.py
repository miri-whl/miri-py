"""What the records behind `miri generate` answer themselves."""

from __future__ import annotations

from pathlib import Path

import pytest

from miri_framework.json_types import JsonValue
from miri_py.features.generate.engine.generation.entries import AnalyzedDefinition
from miri_py.features.generate.engine.generator import PlannedAction, PlannedDocument
from miri_py.features.generate.engine.parsers.analysis.nodes import (
    AnalyzedParameter,
    AnalyzedValue,
    ConstantValue,
    NameValue,
    OpaqueValue,
    ParameterKind,
    SequenceValue,
)
from miri_py.features.generate.engine.parsers.analysis.results import FunctionAnalysis
from miri_py.features.generate.engine.parsers.docstring_models import CodeBlock
from miri_py.features.generate.engine.parsers.example_annotations import ValueShape
from miri_py.features.generate.engine.parsers.example_extractor import (
    ExampleExtractor,
)
from miri_py.features.generate.service import DocumentsOnDisk


@pytest.mark.unit
class TestAValueSpellsItself:
    """A default is written as source has it, or not at all."""

    @pytest.mark.parametrize(
        ("value", "source"),
        [
            (ConstantValue(type="str", value="en"), "'en'"),
            (ConstantValue(type="NoneType", value=None), "None"),
            (NameValue(name="DEFAULT"), "DEFAULT"),
            (NameValue(), None),
            (SequenceValue(type="List", length=0), "[]"),
            (SequenceValue(type="Dict", length=0), "{}"),
            (SequenceValue(type="List", length=2), None),
            (OpaqueValue(type="ellipsis", spelling="..."), "..."),
            (OpaqueValue(type="Call"), None),
        ],
    )
    def test_each_kind(self, value: AnalyzedValue, source: str | None) -> None:
        """A value the analysis did not keep has no spelling.

        Args:
            value: The analyzed default.
            source: How it is written, or None.
        """
        assert value.as_source() == source


@pytest.mark.unit
class TestAParameterDescribesItself:
    """The signature and the manifest read the same parameter."""

    def test_an_annotated_default_is_spaced(self) -> None:
        """PEP 8 closes up a default only when there is no annotation."""
        default = ConstantValue(type="int", value=1)

        typed = AnalyzedParameter(name="x", type_annotation="int", default=default)
        bare = AnalyzedParameter(name="x", default=default)

        assert typed.as_source() == "x: int = 1"
        assert bare.as_source() == "x=1"

    def test_a_star_is_written(self) -> None:
        """A variable parameter keeps its prefix."""
        parameter = AnalyzedParameter(name="args", kind=ParameterKind.VAR_POSITIONAL)

        assert parameter.as_source() == "*args"

    def test_an_unknown_default_is_left_out(self) -> None:
        """The parameter is still optional, with no guess at its default."""
        parameter = AnalyzedParameter(name="x", default=OpaqueValue(type="Call"))

        assert parameter.as_source() is None
        assert parameter.as_info() == {"type": "Any", "required": False}

    def test_a_required_parameter(self) -> None:
        """No default means required."""
        parameter = AnalyzedParameter(name="x", type_annotation="str")

        assert parameter.as_info() == {"type": "str", "required": True}


@pytest.mark.unit
class TestTheOtherRecords:
    """Small questions, each with one owner."""

    def test_a_silent_return_is_any(self) -> None:
        """Both models that describe a callable say the same."""
        assert FunctionAnalysis().returns() == "Any"
        assert FunctionAnalysis(return_type="int").returns() == "int"
        assert AnalyzedDefinition().returns() == "Any"
        assert AnalyzedDefinition(return_type="int").returns() == "int"

    @pytest.mark.parametrize("action", list(PlannedAction))
    def test_only_a_removal_removes(self, action: PlannedAction) -> None:
        """An update rewrites the document, so it still exists.

        Args:
            action: What the run would do.
        """
        planned = PlannedDocument(name="a.json", action=action)

        assert planned.is_removal() is (action is PlannedAction.REMOVE)

    def test_the_total_counts_failures(self) -> None:
        """The run tried every document it lists."""
        assert DocumentsOnDisk(written=["a", "b"], failed=["c"]).total() == 3

    def test_an_unlabelled_block_is_python(self) -> None:
        """A fence with no language is read as Python."""
        assert CodeBlock().is_python()
        assert not CodeBlock(language="bash").is_python()

    @pytest.mark.parametrize(
        ("shape", "text", "value"),
        [
            (ValueShape.TEXT, "5 Min", "5 Min"),
            (ValueShape.LOWERCASED, "Beginner", "beginner"),
            (ValueShape.LIST, "a, b", ["a", "b"]),
            (ValueShape.LIST, "none", ["none"]),
            (ValueShape.LIST_UNLESS_NONE, "None", None),
            (ValueShape.LIST_UNLESS_NONE, "a, b", ["a", "b"]),
            (ValueShape.WHOLE_NUMBER, "3", 3),
            (ValueShape.WHOLE_NUMBER, "first", None),
            (ValueShape.WHOLE_NUMBER, "²", None),
        ],
    )
    def test_a_shape_reads_its_text(
        self, shape: ValueShape, text: str, value: JsonValue
    ) -> None:
        """Each label's text becomes the kind of value it declares.

        Args:
            shape: How to read it.
            text: What follows the colon.
            value: What it declares.
        """
        assert shape.read(text) == value

    def test_an_order_that_is_no_number_keeps_the_example(self, tmp_path: Path) -> None:
        """`²` counts as a digit and `int` refuses it, which lost the file.

        Args:
            tmp_path: Where to write the example.
        """
        example = tmp_path / "squared.py"
        example.write_text(
            '"""Square a number.\n\nComplexity: beginner\nOrder: ²\n"""\n\nprint(2**2)\n',
            encoding="utf-8",
        )

        (found,) = ExampleExtractor().extract_from_file(example)

        assert found.get("name")
        assert found.get("order") is None
