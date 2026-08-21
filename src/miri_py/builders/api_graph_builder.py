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

API_GRAPH_VERSION: Final[str] = "1.0"


class AnalyzedMethod(BaseModel):
    """The slice of one method's AST analysis the graph consumes."""

    model_config = ConfigDict(frozen=True)

    return_type: str | None = Field(default=None)


class AnalyzedClass(BaseModel):
    """The slice of one class's AST analysis the graph consumes.

    Extra analyzer keys (docstring, line numbers, …) are ignored; the
    graph only reads declared bases and method return types.
    """

    model_config = ConfigDict(frozen=True)

    bases: list[str] = Field(default_factory=list)
    methods: dict[str, AnalyzedMethod] = Field(default_factory=dict)


class AnalyzedFunction(BaseModel):
    """The slice of one function's AST analysis the graph consumes."""

    model_config = ConfigDict(frozen=True)

    return_type: str | None = Field(default=None)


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


class ApiGraphBuilder:
    """Build the API graph from AST analysis results."""

    def build_graph(
        self,
        classes: Mapping[str, AnalyzedClass | dict[str, Any]],
        functions: Mapping[str, AnalyzedFunction | dict[str, Any]],
    ) -> dict[str, Any]:
        """Build the complete API graph document.

        Args:
            classes: AST class analyses keyed by class name; raw analyzer
                dicts are parsed into the typed slice at this boundary.
            functions: AST function analyses keyed by function name.

        Returns:
            The graph as a JSON-ready dict (boundary output).
        """
        typed_classes = {
            name: AnalyzedClass.model_validate(value) for name, value in classes.items()
        }
        typed_functions = {
            name: AnalyzedFunction.model_validate(value)
            for name, value in functions.items()
        }

        nodes: dict[str, GraphNode] = {}
        for class_name in typed_classes:
            nodes[class_name] = GraphNode(type=NodeType.CLASS)
        for function_name in typed_functions:
            nodes[function_name] = GraphNode(type=NodeType.FUNCTION)

        edges = self._extends_edges(typed_classes) + self._returns_edges(
            typed_classes, typed_functions
        )

        graph = ApiGraph(
            generated_at=datetime.now(UTC).isoformat(timespec="seconds"),
            nodes=nodes,
            edges=edges,
        )
        return graph.model_dump(by_alias=True, exclude_none=True, mode="json")

    def _extends_edges(self, classes: dict[str, AnalyzedClass]) -> list[GraphEdge]:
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
        classes: dict[str, AnalyzedClass],
        functions: dict[str, AnalyzedFunction],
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
        for class_name, analyzed in sorted(classes.items()):
            returning_methods: dict[str, list[str]] = {}
            for method_name, method in analyzed.methods.items():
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
