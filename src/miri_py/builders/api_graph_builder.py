"""API relationship graph builder for the MIRI Standard.

Builds api-graph.json from AST-analyzed source. Nodes are the package's
public classes and functions; edges are relationships the source actually
declares — inheritance between package classes (`extends`) and annotated
return types naming package classes (`returns`). Nothing is inferred or
scored: no invented workflows, centrality, or frequency values.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum
from typing import Any, Final

from pydantic import BaseModel, ConfigDict, Field

API_GRAPH_VERSION: Final[str] = "1.0"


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
        classes: dict[str, dict[str, Any]],
        functions: dict[str, dict[str, Any]],
    ) -> dict[str, Any]:
        """Build the complete API graph document.

        Args:
            classes: AST class analyses keyed by class name (each carrying
                `bases` and `methods` with `return_type`).
            functions: AST function analyses keyed by function name (each
                carrying `return_type`).

        Returns:
            The graph as a JSON-ready dict (boundary output).
        """
        nodes: dict[str, GraphNode] = {}
        for class_name in classes:
            nodes[class_name] = GraphNode(type=NodeType.CLASS)
        for function_name in functions:
            nodes[function_name] = GraphNode(type=NodeType.FUNCTION)

        edges = self._extends_edges(classes) + self._returns_edges(classes, functions)

        graph = ApiGraph(
            generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            nodes=nodes,
            edges=edges,
        )
        return graph.model_dump(by_alias=True, exclude_none=True, mode="json")

    def _extends_edges(self, classes: dict[str, dict[str, Any]]) -> list[GraphEdge]:
        """Inheritance edges between classes of this package.

        Bases outside the package (e.g. pydantic.BaseModel) are not graph
        nodes and therefore produce no edge.

        Args:
            classes: AST class analyses keyed by class name.

        Returns:
            One `extends` edge per declared in-package base.
        """
        edges: list[GraphEdge] = []
        for class_name, class_info in sorted(classes.items()):
            for base in class_info.get("bases", []):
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
        classes: dict[str, dict[str, Any]],
        functions: dict[str, dict[str, Any]],
    ) -> list[GraphEdge]:
        """Edges for annotated return types naming a package class.

        Only exact annotation matches count — `-> Client` links, while
        `-> Optional[Client]` does not; guessing inside generics would
        overstate what the source declares.

        Args:
            classes: AST class analyses keyed by class name.
            functions: AST function analyses keyed by function name.

        Returns:
            `returns` edges from functions and classes to package classes;
            class-level edges aggregate the returning methods.
        """
        edges: list[GraphEdge] = []
        for function_name, function_info in sorted(functions.items()):
            returned = function_info.get("return_type")
            if returned in classes:
                edges.append(
                    GraphEdge(
                        source=function_name,
                        to=str(returned),
                        relationship=EdgeRelationship.RETURNS,
                    )
                )
        for class_name, class_info in sorted(classes.items()):
            returning_methods: dict[str, list[str]] = {}
            for method_name, method_info in class_info.get("methods", {}).items():
                returned = method_info.get("return_type")
                if returned in classes and returned != class_name:
                    returning_methods.setdefault(str(returned), []).append(method_name)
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
