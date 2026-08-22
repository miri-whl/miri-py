"""Dependency-free MCP server over stdio (newline-delimited JSON-RPC 2.0).

Implements the slice of the Model Context Protocol a tools-only server
needs: initialize, tools/list, tools/call. Every tool invocation is
appended to an invocation log (JSONL) so the kill-or-validate experiment
can measure organic discovery (hypothesis H5) — whether agents actually
reach for MIRI metadata when a harness offers it.
"""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

from pydantic import BaseModel, ConfigDict, Field

from .provider import MetadataProvider

PROTOCOL_VERSION: Final[str] = "2024-11-05"
SERVER_NAME: Final[str] = "miri-context"

JSONRPC_PARSE_ERROR: Final[int] = -32700
JSONRPC_METHOD_NOT_FOUND: Final[int] = -32601
JSONRPC_INVALID_PARAMS: Final[int] = -32602


class ToolDefinition(BaseModel):
    """One MCP tool as advertised by tools/list."""

    model_config = ConfigDict(frozen=True)

    name: str = Field(default="")
    description: str = Field(default="")
    inputSchema: dict[str, Any] = Field(  # noqa: N815 — MCP wire spelling
        default_factory=lambda: {"type": "object", "properties": {}}
    )


_PACKAGE_PARAM: Final[dict[str, Any]] = {
    "type": "object",
    "properties": {
        "package": {
            "type": "string",
            "description": "Top-level import name of an installed package",
        }
    },
    "required": ["package"],
}

TOOLS: Final[tuple[ToolDefinition, ...]] = (
    ToolDefinition(
        name="miri_list_packages",
        description=(
            "List installed packages that ship MIRI agent metadata, with "
            "their versions and available documents."
        ),
    ),
    ToolDefinition(
        name="miri_lifecycle",
        description=(
            "A package's lifecycle facts an agent cannot derive from source: "
            "support status, EOL/replacement, advisory sources, update check."
        ),
        inputSchema=_PACKAGE_PARAM,
    ),
    ToolDefinition(
        name="miri_migration_guide",
        description=(
            "A package's machine-readable migration guide: breaking changes, "
            "structured deprecations with replacements, version deltas."
        ),
        inputSchema=_PACKAGE_PARAM,
    ),
    ToolDefinition(
        name="miri_api_index",
        description=(
            "Routing hints from a package's SDK manifest: public names with "
            "purpose and source file. Pointers for navigation — read the "
            "installed source for ground truth."
        ),
        inputSchema={
            "type": "object",
            "properties": {
                "package": {
                    "type": "string",
                    "description": "Top-level import name",
                },
                "query": {
                    "type": "string",
                    "description": "Optional substring filter",
                },
            },
            "required": ["package"],
        },
    ),
)


class InvocationLog:
    """Append-only JSONL record of tool invocations (H5 instrumentation)."""

    def __init__(self, path: Path | None) -> None:
        """Bind the log to a file, or disable it.

        Args:
            path: Log destination; None disables logging.
        """
        self.path = path

    def record(self, tool: str, arguments: dict[str, Any]) -> None:
        """Append one invocation; logging failures never break the tool.

        Args:
            tool: The invoked tool name.
            arguments: The invocation arguments.
        """
        if self.path is None:
            return
        entry = {
            "at": datetime.now(UTC).isoformat(timespec="seconds"),
            "tool": tool,
            "arguments": arguments,
        }
        try:
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(entry) + "\n")
        except OSError:
            pass


class MiriContextServer:
    """The request handler: one instance per stdio session."""

    def __init__(self, provider: MetadataProvider, log: InvocationLog) -> None:
        """Wire the handler to its provider and invocation log.

        Args:
            provider: Metadata lookup over the installed environment.
            log: Invocation log for discovery measurement.
        """
        self.provider = provider
        self.log = log

    def _call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        """Dispatch one tool call.

        Args:
            name: Tool name from TOOLS.
            arguments: Validated-by-schema arguments from the client.

        Returns:
            The JSON-serializable tool result.

        Raises:
            KeyError: When the tool name is unknown.
        """
        self.log.record(name, arguments)
        package = str(arguments.get("package", ""))
        if name == "miri_list_packages":
            return [entry.model_dump() for entry in self.provider.list_packages()]
        if name == "miri_lifecycle":
            return self.provider.lifecycle(package)
        if name == "miri_migration_guide":
            return self.provider.migration_guide(package)
        if name == "miri_api_index":
            return self.provider.api_index(package, arguments.get("query") or None)
        raise KeyError(name)

    def handle(self, message: dict[str, Any]) -> dict[str, Any] | None:
        """Handle one JSON-RPC message.

        Args:
            message: The decoded request or notification.

        Returns:
            The response object, or None for notifications.
        """
        method = message.get("method", "")
        request_id = message.get("id")
        if request_id is None:
            return None  # notification (e.g. notifications/initialized)

        if method == "initialize":
            result: Any = {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": SERVER_NAME, "version": "1.0"},
            }
        elif method == "tools/list":
            result = {"tools": [tool.model_dump() for tool in TOOLS]}
        elif method == "tools/call":
            params = message.get("params") or {}
            tool_name = str(params.get("name", ""))
            arguments = params.get("arguments") or {}
            try:
                payload = self._call_tool(tool_name, arguments)
            except KeyError:
                return _error(
                    request_id, JSONRPC_INVALID_PARAMS, f"unknown tool {tool_name!r}"
                )
            if payload is None:
                text = json.dumps(
                    {
                        "error": (
                            f"no MIRI metadata for {arguments.get('package')!r} "
                            "— the package may not ship agent-metadata/"
                        )
                    }
                )
            else:
                text = json.dumps(payload, indent=2)
            result = {"content": [{"type": "text", "text": text}]}
        elif method == "ping":
            result = {}
        else:
            return _error(
                request_id, JSONRPC_METHOD_NOT_FOUND, f"unknown method {method!r}"
            )

        return {"jsonrpc": "2.0", "id": request_id, "result": result}


def _error(request_id: Any, code: int, message: str) -> dict[str, Any]:
    """A JSON-RPC error response.

    Args:
        request_id: The failing request's id.
        code: JSON-RPC error code.
        message: Human-readable explanation.

    Returns:
        The response object.
    """
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "error": {"code": code, "message": message},
    }


def serve(log_path: Path | None = None) -> None:
    """Run the stdio server until stdin closes.

    Args:
        log_path: Invocation-log destination; None disables logging.
    """
    handler = MiriContextServer(MetadataProvider(), InvocationLog(log_path))
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except ValueError:
            response = _error(None, JSONRPC_PARSE_ERROR, "unparsable message")
        else:
            response = handler.handle(message)
        if response is not None:
            sys.stdout.write(json.dumps(response) + "\n")
            sys.stdout.flush()
