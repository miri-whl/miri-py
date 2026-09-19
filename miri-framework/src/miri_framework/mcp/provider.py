"""The provider protocol: what a family's metadata source must answer.

The MCP wire layer (server, handshake, envelopes) is ecosystem-neutral;
what differs per family is where installed packages live and how their
metadata is found. That difference arrives through this protocol —
miri_py's provider walks Python site-packages, a Go tool's would walk
the module cache — while the server, the tool table and every envelope
shape stay shared.

Method-for-method this is the surface the eight MCP tools dispatch to;
each returns a typed §4 `Envelope` so a failure is an envelope too,
never a raw exception on the wire.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from .envelope import Envelope


@runtime_checkable
class MetadataProvider(Protocol):
    """What the MCP server may ask of a family's metadata source."""

    def list_packages(
        self, query: str | None = None, cursor: str | None = None
    ) -> Envelope:
        """The §3.1 package listing."""
        ...

    def document(self, package: str, name: str) -> Envelope:
        """One agent-metadata document, verbatim."""
        ...

    def resolve(self, package: str, symbol: str) -> Envelope:
        """One symbol resolved against the api index."""
        ...

    def lifecycle(self, package: str) -> Envelope:
        """The lifecycle document."""
        ...

    def migration_guide(self, package: str) -> Envelope:
        """The migration guide."""
        ...

    def patterns(
        self,
        package: str,
        category: str | None = None,
        complexity: str | None = None,
        query: str | None = None,
        cursor: str | None = None,
    ) -> Envelope:
        """Usage patterns, filtered."""
        ...

    def graph(
        self,
        package: str,
        symbol: str,
        depth: int | None = None,
        cursor: str | None = None,
    ) -> Envelope:
        """The api-graph neighbourhood of one symbol."""
        ...

    def api_index(
        self, package: str, query: str | None = None, cursor: str | None = None
    ) -> Envelope:
        """The api index, paged."""
        ...
