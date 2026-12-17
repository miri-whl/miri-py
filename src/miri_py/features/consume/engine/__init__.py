"""MCP context-provider surfacing MIRI metadata at agent decision time.

The harness-side consumer the standard's evaluation asks for: instead of
hoping an agent opens `agent-metadata/` inside a wheel unprompted, this
server offers the lifecycle/migration slice as tools an agent can call.
Tool invocations are logged so the kill-or-validate experiment (H5,
organic discovery) can measure whether the wheel or the harness is the
working delivery vehicle.
"""

from pathlib import Path

from miri_framework.mcp.server import serve as _serve

from ...._version import package_version
from .provider import LocalMetadataProvider, MetadataProvider


def serve(log_path: Path | None = None) -> None:
    """Run the MCP server over the local Python-environment provider.

    The wire layer lives in miri_framework and takes any provider; this
    is the product entry point that supplies the Python one.

    Args:
        log_path: Invocation-log destination; None disables logging.
    """
    # The version too, so the handshake can name a stale plugin
    # launcher beside the miri it started (reported as C19).
    _serve(LocalMetadataProvider(), log_path, package_version())


__all__ = ["LocalMetadataProvider", "MetadataProvider", "serve"]
