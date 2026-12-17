"""The service layer: one path behind both the CLI and the MCP server.

Each service function takes typed arguments and returns the payload model
its command's `--json` output publishes. It raises `ServiceError` instead
of printing or exiting, and reports progress to a `ProgressSink`. The CLI
(`miri_py.cli`) and the MCP server (`miri_py.server`) are thin fronts over
it; this package imports neither.
"""

from .core import (
    DEFAULT_SERVICE_EXIT_CODE,
    NullProgressSink,
    ProgressSink,
    ServiceError,
)

__all__ = [
    "DEFAULT_SERVICE_EXIT_CODE",
    "NullProgressSink",
    "ProgressSink",
    "ServiceError",
]
