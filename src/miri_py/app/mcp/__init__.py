"""miri as a producer MCP server (`miri serve`, phase 0.12.0 track M).

An agent making a wheel agent-ready calls miri as typed tools instead of
a shell. Each tool mirrors a command and returns the document that
command prints with `--json`, built by the same service function. Each
feature's tools are in its `mcp` module, and `tools` lists them in one
table. The table, the workspace and the client config import nothing
from the MCP SDK; `miri_py.app.mcp.server`, which builds the server, is
the one module that does, and it needs the `mcp` extra.

This is the second server. `miri mcp` serves installed packages'
metadata to an agent consuming them; this one serves one project to an
agent producing it.
"""

from ...core.mcp.workspace import Workspace, WorkspaceSource
from .clientconfig import ClientConfig, running_executable
from .extra import available, install_hint
from .tools import TOOLS, Access, ToolSpec

__all__ = [
    "TOOLS",
    "Access",
    "ClientConfig",
    "ToolSpec",
    "Workspace",
    "WorkspaceSource",
    "available",
    "install_hint",
    "running_executable",
]
