"""`check` and `validate` as producer-server tools, answered as their `--json`.

Neither writes into the project: `validate` here never fixes. Each calls
the service function its command does, with the path read against the
workspace.
"""

from __future__ import annotations

from typing import Annotated

from pydantic import Field

from ...core.mcp.arguments import Project
from ...core.mcp.workspace import WORKSPACE_ROOT, Workspace
from . import CheckPayload, ValidationPayload, quick_check, validate_project


def check(workspace: Workspace, path: Project = WORKSPACE_ROOT) -> CheckPayload:
    """Check a project's structure and basic MIRI compliance, fast.

    Returns the record `miri check --json` prints. A non-compliant project
    is a result, not an error: is_compliant is false and errors says why.

    Args:
        workspace: The project the server serves.
        path: The project folder, relative to the project.

    Returns:
        The check payload.
    """
    return quick_check(workspace.path(path, "path"))


def validate(
    workspace: Workspace,
    path: Project = WORKSPACE_ROOT,
    strict: Annotated[
        bool, Field(description="Apply the strict validation rules.")
    ] = False,
) -> ValidationPayload:
    """Validate a project's layout and every agent-metadata document on disk.

    Returns the record `miri validate --json` prints. This checks that the
    metadata is well-formed; it does not assess checklist conformance,
    which needs a built wheel and the score tool. Nothing is fixed.

    Args:
        workspace: The project the server serves.
        path: The project folder, relative to the project.
        strict: Whether to apply the strict rules.

    Returns:
        The validation payload.
    """
    return validate_project(workspace.path(path, "path"), strict=strict)
