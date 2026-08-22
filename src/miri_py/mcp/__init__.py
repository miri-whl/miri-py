"""MCP context-provider surfacing MIRI metadata at agent decision time.

The harness-side consumer the standard's evaluation asks for: instead of
hoping an agent opens `agent-metadata/` inside a wheel unprompted, this
server offers the lifecycle/migration slice as tools an agent can call.
Tool invocations are logged so the kill-or-validate experiment (H5,
organic discovery) can measure whether the wheel or the harness is the
working delivery vehicle.
"""

from .provider import MetadataProvider
from .server import serve

__all__ = ["MetadataProvider", "serve"]
