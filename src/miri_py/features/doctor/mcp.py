"""`doctor` as a producer-server tool, answered as its `--json`."""

from __future__ import annotations

from miri_framework.cli.doctor import DoctorPayload

from ...core.mcp.workspace import Workspace
from . import diagnose


def doctor(workspace: Workspace) -> DoctorPayload:
    """Diagnose the miri installation and the project folder it runs in.

    Returns the record `miri doctor --json` prints. Nothing is fixed.

    Args:
        workspace: The project the server serves.

    Returns:
        The diagnostics payload.
    """
    del workspace  # The probes read the process's folder: the workspace.
    return diagnose()
