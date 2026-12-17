"""Unit tests for ApiGraphBuilder: evidenced nodes and edges only."""

import json

import jsonschema

from miri_py.features.generate.engine.builders.api_graph_builder import ApiGraphBuilder
from miri_py.features.generate.engine.parsers.analysis import (
    ClassAnalysis,
    FunctionAnalysis,
)


def _class(bases=None, methods=None) -> ClassAnalysis:
    """A minimal class analysis.

    The builder takes `ClassAnalysis` now rather than a raw dict — the
    slice models it used to validate into described a shape that had no
    name, and the analysis has one.

    Args:
        bases: Declared base class names.
        methods: Method analyses by name, as keyword dicts.

    Returns:
        The analysis.
    """
    return ClassAnalysis(
        bases=bases or [],
        methods={
            name: FunctionAnalysis.model_validate(body)
            for name, body in (methods or {}).items()
        },
    )


def _function(return_type=None) -> FunctionAnalysis:
    """A minimal function analysis.

    Args:
        return_type: Its return annotation, as text.

    Returns:
        The analysis.
    """
    return FunctionAnalysis(return_type=return_type)


class TestApiGraphBuilder:
    """The graph reports only declared relationships."""

    def setup_method(self):
        """Set up test fixtures."""
        self.builder = ApiGraphBuilder()

    def test_nodes_from_classes_and_functions(self):
        """Every class and public function becomes a typed node."""
        result = self.builder.build_graph(
            classes={"Client": _class()},
            functions={"connect": _function(None)},
        )
        assert result["nodes"]["Client"] == {"type": "class"}
        assert result["nodes"]["connect"] == {"type": "function"}

    def test_extends_edges_only_for_package_classes(self):
        """Inheritance edges link package classes; external bases don't."""
        result = self.builder.build_graph(
            classes={
                "Base": _class(),
                "Child": _class(bases=["Base", "BaseModel"]),
            },
            functions={},
        )
        assert result["edges"] == [
            {"from": "Child", "to": "Base", "relationship": "extends"}
        ]

    def test_returns_edges_from_annotations(self):
        """Annotated return types naming package classes create edges."""
        result = self.builder.build_graph(
            classes={
                "Client": _class(methods={"clone": _function("Client")}),
                "Session": _class(
                    methods={
                        "client": _function("Client"),
                        "other": _function("str"),
                    }
                ),
            },
            functions={"make_client": _function("Client")},
        )
        edges = result["edges"]
        assert {
            "from": "make_client",
            "to": "Client",
            "relationship": "returns",
        } in edges
        assert {
            "from": "Session",
            "to": "Client",
            "relationship": "returns",
            "methods": ["client"],
        } in edges
        # A method returning its own class is not a relationship to another
        # component, and non-class returns produce nothing.
        assert not any(edge["from"] == "Client" for edge in edges)

    def test_empty_analysis_yields_empty_graph(self):
        """No source facts, no nodes, no edges — and never invented ones."""
        result = self.builder.build_graph(classes={}, functions={})
        assert result["nodes"] == {}
        assert result["edges"] == []
        assert "workflows" not in result

    def test_graph_is_schema_valid(self):
        """A populated graph validates against api-graph-v1.json."""
        result = self.builder.build_graph(
            classes={
                "Base": _class(),
                "Child": _class(bases=["Base"], methods={"parent": _function("Base")}),
            },
            functions={"build": _function("Child")},
        )
        schema = json.loads(open("src/miri_py/schemas/api-graph-v1.json").read())
        jsonschema.validate(result, schema)
