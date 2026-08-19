"""Subprocess sandbox for execution-required checks.

Runs untrusted wheel code (examples, imports, discovery functions) in a child
Python process with a hard timeout, a best-effort network block (socket
creation is disabled before any target code runs), and the extracted wheel on
``sys.path``. Isolation is process-level, not a security boundary — the
linter's own environment provides the wheel's installed dependencies, which
is what "executes in sandbox" needs for real wheels.
"""

from __future__ import annotations

import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Final, Optional

from pydantic import BaseModel, ConfigDict

DEFAULT_TIMEOUT_SECONDS: Final[float] = 20.0

# Runs before any payload: put the extracted wheel first on sys.path and
# disable outbound network so example code cannot reach out. The socket
# CLASS stays intact — ssl/urllib3 subclass socket.socket at import time,
# so replacing the class with a function breaks innocent imports ("function()
# argument 'code' must be code"). Blocking happens at the connection layer.
_BOOTSTRAP: Final[str] = """
import socket
import sys

sys.path.insert(0, sys.argv[1])


def _no_network(*_args, **_kwargs):
    raise OSError("network disabled in MIRI sandbox")


socket.socket.connect = _no_network
socket.socket.connect_ex = _no_network
socket.socket.sendto = _no_network
socket.create_connection = _no_network
socket.getaddrinfo = _no_network

_payload = sys.argv[2]
_globals = {"__name__": "__miri_sandbox__"}
exec(compile(_payload, "<miri-sandbox>", "exec"), _globals)
"""


class SandboxResult(BaseModel):
    """Outcome of one sandboxed execution.

    Attributes:
        returncode: The child process exit code; -1 on timeout.
        stdout: Captured standard output.
        stderr: Captured standard error.
        timed_out: Whether the hard timeout was hit.
    """

    model_config = ConfigDict(frozen=True)

    returncode: int
    stdout: str
    stderr: str
    timed_out: bool

    @property
    def ok(self) -> bool:
        """Whether the payload ran to completion successfully.

        Returns:
            True when the process exited 0 without timing out.
        """
        return self.returncode == 0 and not self.timed_out


def extract_wheel(wheel_path: Path, destination: Path) -> Path:
    """Extract a wheel archive for sandboxed imports.

    Args:
        wheel_path: The wheel to extract.
        destination: Directory to extract into (created if needed).

    Returns:
        The destination directory (the importable root).
    """
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(wheel_path) as archive:
        archive.extractall(destination)
    return destination


def run_in_sandbox(
    payload: str,
    wheel_root: Path,
    timeout: float | None = None,
) -> SandboxResult:
    """Execute a Python payload with the extracted wheel importable.

    Args:
        payload: Python source to execute in the child process.
        wheel_root: Extracted wheel directory, placed first on sys.path.
        timeout: Hard wall-clock limit; DEFAULT_TIMEOUT_SECONDS when None.

    Returns:
        The captured result; a timeout yields returncode -1 with timed_out
        set instead of raising.
    """
    try:
        completed = subprocess.run(
            [sys.executable, "-c", _BOOTSTRAP, str(wheel_root), payload],
            capture_output=True,
            text=True,
            timeout=timeout or DEFAULT_TIMEOUT_SECONDS,
            cwd=wheel_root,
        )
    except subprocess.TimeoutExpired as exc:
        return SandboxResult(
            returncode=-1,
            stdout=(exc.stdout or b"").decode("utf-8", "replace")
            if isinstance(exc.stdout, bytes)
            else (exc.stdout or ""),
            stderr="sandbox timeout",
            timed_out=True,
        )
    return SandboxResult(
        returncode=completed.returncode,
        stdout=completed.stdout,
        stderr=completed.stderr,
        timed_out=False,
    )
