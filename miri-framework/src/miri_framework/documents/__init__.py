"""The agent-metadata documents a wheel ships, as their readers see them.

One reader model per document, for every consumer: the score engine that
judges a wheel, and the consume brief and MCP server that serve one. Each
is a `Foreign` model, so a field or entry that doesn't read is kept for a
message instead of failing the document. The generator writes these
documents from models of its own.
"""

from .changelog import (
    CURRENT_SIDE,
    PREVIOUS_SIDE,
    ChangelogSection,
    ShippedChangelog,
    ShippedChangelogEntry,
    ShippedChangelogRelease,
)
from .examples import ShippedExample, ShippedExampleIndex
from .installed import ExpectedEntry, InstalledSurface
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
from .usage_patterns import ShippedPattern, ShippedUsagePatterns

__all__ = [
    "CURRENT_SIDE",
    "PREVIOUS_SIDE",
    "ChangelogSection",
    "ApiEntry",
    "CodeIndexPointer",
    "ExpectedEntry",
    "InstalledSurface",
    "Nesting",
    "ShippedAdvisorySource",
    "ShippedChangelog",
    "ShippedChangelogEntry",
    "ShippedChangelogRelease",
    "ShippedDeprecation",
    "ShippedExample",
    "ShippedExampleIndex",
    "ShippedIdentity",
    "ShippedLifecycle",
    "ShippedManifest",
    "ShippedMigrationGuide",
    "ShippedPattern",
    "ShippedQuickReference",
    "ShippedSupport",
    "ShippedSurfaceScope",
    "ShippedUpdateCheck",
    "ShippedUsagePatterns",
]
