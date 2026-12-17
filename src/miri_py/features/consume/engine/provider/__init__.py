"""Metadata lookup over the installed environment (Discovery Contract §3/§5).

Locates `agent-metadata/` directories for installed packages WITHOUT
importing them: `importlib.util.find_spec` resolves a package's location
from path finders alone, so a hostile or broken package never executes
during discovery (§5). Every public operation returns a typed §4
envelope model; raw dicts exist only at the true boundaries (publisher
JSON, importlib metadata).

Was one 1433-line module. Split by responsibility, not by size:

- `constants`   — the standard's names, whitelists and grammars
- `inventory`   — what is installed and who it claims to be
- `source`      — static analysis of a package, parsed and never imported
- `documents`   — typed slices of publisher-authored JSON
- `envelopes`   — the raise-to-§4.3 boundary
- `operations`  — the §3 operations themselves

Re-exported here so external dotted paths (`miri_py.features.consume.engine.provider.X`) keep
working, the same convention `features/score/engine/implementations/` follows.
"""

from __future__ import annotations

from miri_framework.mcp.documents import (
    _ApiGraphSlice,
    _GraphEdge,
    _GraphNode,
    _ManifestSlice,
    _Neighbourhood,
    _PatternFields,
    _RawIndexEntry,
    _UsagePatternsSlice,
)
from miri_framework.mcp.envelope import (
    MAX_GRAPH_NODES,
    MAX_INDEX_ENTRIES,
    MAX_LIST_ENTRIES,
    MAX_PATTERN_ENTRIES,
)
from miri_framework.mcp.envelopes import _as_envelope, raise_stateless_cursor
from miri_framework.mcp.source import (
    DefinitionKind,
    _Definition,
    _scan_source,
    _SourceScan,
)

from .constants import (
    AGENT_METADATA_DIR,
    DOC_API_GRAPH,
    DOC_LIFECYCLE,
    DOC_MIGRATION_GUIDE,
    DOC_SDK_MANIFEST,
    DOC_TEST_PATTERNS,
    DOC_USAGE_PATTERNS,
    DOCUMENT_SCHEMAS,
    JSON_SUFFIX,
    MAX_SYMBOL_SEGMENTS,
    PROVISIONAL_DOCUMENTS,
    SERVABLE_DOCUMENTS,
    VERSION_UNKNOWN,
)
from .inventory import InstalledInventory, ResolvedPackage
from .operations import LocalMetadataProvider

# The concrete walker of the local Python environment. The old name is
# kept as an alias for existing dotted paths; the framework protocol in
# miri_framework.mcp.provider is the type to annotate against.
MetadataProvider = LocalMetadataProvider

__all__ = [
    "AGENT_METADATA_DIR",
    "DOCUMENT_SCHEMAS",
    "DOC_API_GRAPH",
    "DOC_LIFECYCLE",
    "DOC_MIGRATION_GUIDE",
    "DOC_SDK_MANIFEST",
    "DOC_TEST_PATTERNS",
    "DOC_USAGE_PATTERNS",
    "JSON_SUFFIX",
    "MAX_GRAPH_NODES",
    "MAX_INDEX_ENTRIES",
    "MAX_LIST_ENTRIES",
    "MAX_PATTERN_ENTRIES",
    "MAX_SYMBOL_SEGMENTS",
    "PROVISIONAL_DOCUMENTS",
    "SERVABLE_DOCUMENTS",
    "VERSION_UNKNOWN",
    "DefinitionKind",
    "InstalledInventory",
    "LocalMetadataProvider",
    "MetadataProvider",
    "ResolvedPackage",
    "raise_stateless_cursor",
]
