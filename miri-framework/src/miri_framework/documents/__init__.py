"""The agent-metadata documents a wheel ships, as their readers see them.

One reader model per document, for every consumer: the score engine that
judges a wheel, and the consume brief and MCP server that serve one. Each
is a `Foreign` model, so a field or entry that doesn't read is kept for a
message instead of failing the document. The generator writes these
documents from models of its own.
"""

from .lifecycle import (
    ShippedAdvisorySource,
    ShippedIdentity,
    ShippedLifecycle,
    ShippedSupport,
    ShippedUpdateCheck,
)
from .manifest import (
    ApiEntry,
    CodeIndexPointer,
    Nesting,
    ShippedManifest,
    ShippedQuickReference,
    ShippedSurfaceScope,
)
from .migration import ShippedDeprecation, ShippedMigrationGuide

__all__ = [
    "ApiEntry",
    "CodeIndexPointer",
    "Nesting",
    "ShippedAdvisorySource",
    "ShippedDeprecation",
    "ShippedIdentity",
    "ShippedLifecycle",
    "ShippedManifest",
    "ShippedMigrationGuide",
    "ShippedQuickReference",
    "ShippedSupport",
    "ShippedSurfaceScope",
    "ShippedUpdateCheck",
]
