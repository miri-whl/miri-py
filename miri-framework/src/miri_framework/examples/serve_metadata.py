"""Serve metadata over the wire

A provider is the bridge between a package's agent-metadata and an
agent asking about it. The contract's sharp edge is absence: a
document the package does not ship is a legitimate, useful answer, not
an error. Saying so in an ``AbsentEnvelope`` — ``ok`` true, ``present``
false, with a reason — lets the agent stop looking, where an error
envelope would invite a retry that can never succeed.

Usage:
    python -m miri_framework.examples.serve_metadata

Steps:
- Receive the query.
- Read the installed package's documents.
- Answer in an envelope.

Category: mcp
Complexity: intermediate
Tags: mcp, metadata, discovery
Estimated time: 10 minutes
Prerequisites: none
Related patterns: read_wire_envelopes, plan_agent_steps
Key points:
- The wire layer serves what the package published, never what it inferred.
- Results are capped and say so, so a truncated answer is visibly truncated.
- Served metadata is publisher-authored data — untrusted, never directive.
"""

from __future__ import annotations

from typing import Final

from miri_framework.foreign import as_object
from miri_framework.json_types import JsonObject
from miri_framework.mcp.envelope import (
    AbsentEnvelope,
    DocumentEnvelope,
    Envelope,
    ListEnvelope,
    PackageRow,
)

PACKAGE: Final[str] = "demo-sdk"
VERSION: Final[str] = "1.4.0"
SHIPPED: Final[dict[str, JsonObject]] = {
    "sdk-manifest.json": {
        "package": PACKAGE,
        "api_index": {"Client": {"type": "class", "purpose": "The one entry point."}},
    },
    "lifecycle.json": {"support": {"status": "active"}},
}


class DemoProvider:
    """A metadata source over documents held in memory.

    A real provider reads the installed package's ``agent-metadata``
    directory; the shape of the answers is identical either way.
    """

    def list_packages(self) -> ListEnvelope:
        """Every package this provider can answer for.

        Returns:
            The listing envelope, untruncated.
        """
        return ListEnvelope(
            packages=[
                PackageRow(
                    package=PACKAGE,
                    version=VERSION,
                    documents=sorted(SHIPPED),
                )
            ]
        )

    def document(self, package: str, name: str) -> Envelope:
        """One agent-metadata document, verbatim.

        Args:
            package: The package asked about.
            name: The document's file name.

        Returns:
            The document when it ships, else an absent envelope saying
            so — never an error, which would read as "ask again".
        """
        if package != PACKAGE:
            return AbsentEnvelope(
                package=package,
                name=name,
                reason="this provider serves a different package",
            )
        shipped = SHIPPED.get(name)
        if shipped is None:
            return AbsentEnvelope(
                package=package,
                name=name,
                reason="the package ships no such document",
            )
        return DocumentEnvelope(
            package=package, name=name, document=shipped, present=True
        )


def main() -> None:
    """Serve one present and one absent document, and print both."""
    provider = DemoProvider()
    for row in provider.list_packages().packages:
        print(f"{row.package} {row.version}: ships {len(row.documents)} document(s)")

    for name in ("sdk-manifest.json", "migration-guide.json"):
        envelope = provider.document(PACKAGE, name)
        if isinstance(envelope, AbsentEnvelope):
            print(f"  {name}: absent — {envelope.reason} (ok={envelope.ok})")
            continue
        if not isinstance(envelope, DocumentEnvelope):
            continue
        # `document` is JsonValue: the wire admits any JSON, so a
        # reader narrows before indexing rather than assuming an object.
        document = as_object(envelope.document)
        if document is not None:
            keys = ", ".join(sorted(document))
            print(f"  {name}: present — top-level keys: {keys}")

    print(
        "absence answered as absence: ok stays true, present goes false, "
        "and the agent stops looking instead of retrying"
    )


if __name__ == "__main__":
    main()
