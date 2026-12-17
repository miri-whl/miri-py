"""`miri consume`, `miri trigger` and `miri mcp`: read what an installed package offers an agent.

The engine is the local metadata provider, which finds every installed
package that ships `agent-metadata/` without importing it, and the entry
that serves it over the framework's consumer MCP server. The brief and
the trigger judgement themselves are the framework's (`BriefBuilder`,
`TriggerEngine`); the services supply the provider and the `--json`
payloads.

The public API: what the front ends, other features and a library caller
may import.
"""

from .engine import serve
from .engine.provider import LocalMetadataProvider, MetadataProvider
from .service.consume import ConsumePayload, consume_package, list_consumable
from .service.trigger import respond_to_event

__all__ = [
    "ConsumePayload",
    "LocalMetadataProvider",
    "MetadataProvider",
    "consume_package",
    "list_consumable",
    "respond_to_event",
    "serve",
]
