"""API relationship graph builder for the MIRI Standard.

Builds api-graph.json from AST-analyzed source. Nodes are the package's
public classes and functions; edges are relationships the source actually
declares — inheritance between package classes (`extends`) and annotated
return types naming package classes (`returns`). Nothing is inferred or
scored: no invented workflows, centrality, or frequency values.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Final

from pydantic import BaseModel, ConfigDict, Field

from ..parsers.analysis import ClassAnalysis, FunctionAnalysis

API_GRAPH_VERSION: Final[str] = "1.0"


# `FunctionAnalysis`, `AnalyzedClass` and `AnalyzedFunction` lived here:
# three models describing the slice of an AST analysis this builder
# reads, written because the analysis itself was `dict[str, Any]` and
# there was nothing to name. There is now — `ClassAnalysis` and
# `FunctionAnalysis` carry `bases`, `methods` and `return_type` — so the
# slices are gone and the builder takes the real thing.


class NodeType(StrEnum):
    """The schema's closed set of graph node types."""

    CLASS = "class"
    FUNCTION = "function"
    METHOD = "method"
    MODULE = "module"
    CONSTANT = "constant"


class EdgeRelationship(StrEnum):
    """The schema's closed set of edge relationships."""

    USES = "uses"
    RETURNS = "returns"
    CREATES = "creates"
    EXTENDS = "extends"
    IMPLEMENTS = "implements"
    CALLS = "calls"


class GraphNode(BaseModel):
    """One API component in the graph (schema definition graph_node)."""

    model_config = ConfigDict(frozen=True)

    type: NodeType = Field(default=NodeType.FUNCTION)


class GraphEdge(BaseModel):
    """One declared relationship (schema definition graph_edge)."""

    model_config = ConfigDict(frozen=True, populate_by_name=True)

    source: str = Field(default="", alias="from")
    to: str = Field(default="")
    relationship: EdgeRelationship = Field(default=EdgeRelationship.USES)
    methods: list[str] | None = Field(default=None)


class ApiGraph(BaseModel):
    """The full api-graph-v1 document.

    Workflows are omitted entirely: they cannot be derived from the AST,
    and the schema treats them as optional.
    """

    model_config = ConfigDict(frozen=True)

    version: str = Field(default=API_GRAPH_VERSION)
    generated_at: str = Field(default="")
    nodes: dict[str, GraphNode] = Field(default_factory=dict)
    edges: list[GraphEdge] = Field(default_factory=list)

    def as_document(self) -> dict[str, Any]:
        """This graph as api-graph.json carries it.

        Returns:
            The document, with `from` spelled the way the schema spells
            it and optional keys omitted rather than nulled.
        """
        document: dict[str, Any] = self.model_dump(
            by_alias=True, exclude_none=True, mode="json"
        )
        return document


class ApiGraphBuilder:
    """Build the API graph from AST analysis results."""

    def build_graph(
        self,
        classes: Mapping[str, ClassAnalysis],
        functions: Mapping[str, FunctionAnalysis],
    ) -> dict[str, Any]:
        """The API graph as a JSON-ready document.

        Args:
            classes: AST class analyses keyed by class name.
            functions: AST function analyses keyed by function name.

        Returns:
            The graph as a JSON-ready dict (boundary output). Prefer
            `build` unless a document is what the caller actually wants:
            this flattened the model on the way out and its one caller
            re-read `["nodes"]` and `["edges"]` off the result.
        """
        return self.build(classes, functions).as_document()

    def build(
        self,
        classes: Mapping[str, ClassAnalysis],
        functions: Mapping[str, FunctionAnalysis],
    ) -> ApiGraph:
        """Build the complete API graph.

        Args:
            classes: AST class analyses keyed by class name.
            functions: AST function analyses keyed by function name.

        Returns:
            The graph.
        """
        typed_classes = dict(classes)
        typed_functions = dict(functions)

        nodes: dict[str, GraphNode] = {}
        for class_name in typed_classes:
            nodes[class_name] = GraphNode(type=NodeType.CLASS)
        for function_name in typed_functions:
            nodes[function_name] = GraphNode(type=NodeType.FUNCTION)

        edges = self._extends_edges(typed_classes) + self._returns_edges(
            typed_classes, typed_functions
        )

        return ApiGraph(
            generated_at=datetime.now(UTC).isoformat(timespec="seconds"),
            nodes=nodes,
            edges=edges,
        )

    def _extends_edges(self, classes: dict[str, ClassAnalysis]) -> list[GraphEdge]:
        """Inheritance edges between classes of this package.

        Bases outside the package (e.g. pydantic.BaseModel) are not graph
        nodes and therefore produce no edge.

        Args:
            classes: Typed class analyses keyed by class name.

        Returns:
            One `extends` edge per declared in-package base.
        """
        edges: list[GraphEdge] = []
        for class_name, analyzed in sorted(classes.items()):
            for base in analyzed.bases:
                if base in classes and base != class_name:
                    edges.append(
                        GraphEdge(
                            source=class_name,
                            to=base,
                            relationship=EdgeRelationship.EXTENDS,
                        )
                    )
        return edges

    def _returns_edges(
        self,
        classes: dict[str, ClassAnalysis],
        functions: dict[str, FunctionAnalysis],
    ) -> list[GraphEdge]:
        """Edges for annotated return types naming a package class.

        Only exact annotation matches count — `-> Client` links, while
        `-> Optional[Client]` does not; guessing inside generics would
        overstate what the source declares.

        Args:
            classes: Typed class analyses keyed by class name.
            functions: Typed function analyses keyed by function name.

        Returns:
            `returns` edges from functions and classes to package classes;
            class-level edges aggregate the returning methods.
        """
        edges: list[GraphEdge] = []
        for function_name, analyzed in sorted(functions.items()):
            if analyzed.return_type in classes:
                edges.append(
                    GraphEdge(
                        source=function_name,
                        to=str(analyzed.return_type),
                        relationship=EdgeRelationship.RETURNS,
                    )
                )
        # Reused the `analyzed` name from the function loop above, so
        # this loop's ClassAnalysis was checked as a FunctionAnalysis.
        for class_name, analyzed_class in sorted(classes.items()):
            returning_methods: dict[str, list[str]] = {}
            for method_name, method in analyzed_class.methods.items():
                if method.return_type in classes and method.return_type != class_name:
                    returning_methods.setdefault(str(method.return_type), []).append(
                        method_name
                    )
            for target, methods in sorted(returning_methods.items()):
                edges.append(
                    GraphEdge(
                        source=class_name,
                        to=target,
                        relationship=EdgeRelationship.RETURNS,
                        methods=sorted(methods),
                    )
                )
        return edges
