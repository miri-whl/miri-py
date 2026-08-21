"""Subprocess runner for execution-required checks.

Runs untrusted wheel code (examples, imports, discovery functions) in a
child Python process with a hard timeout and the extracted wheel on
``sys.path``. This is NOT a sandbox and NOT a security boundary: the child
runs with the caller's full privileges, filesystem, and environment. The
network block is best-effort and bypassable (it monkeypatches the Python
socket layer; subprocesses and ctypes escape it). Score untrusted wheels
inside a disposable container — the `--execute` flag says so too.
"""

from __future__ import annotations

import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Final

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
    raise OSError("network disabled by miri (best-effort block)")


socket.socket.connect = _no_network
socket.socket.connect_ex = _no_network
socket.socket.sendto = _no_network
socket.create_connection = _no_network
socket.getaddrinfo = _no_network

_payload = sys.argv[2]
_globals = {"__name__": "__miri_exec__"}
exec(compile(_payload, "<miri-exec>", "exec"), _globals)
"""


class SubprocessResult(BaseModel):
    """Outcome of one child-process execution.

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
    """Extract a wheel archive so the child process can import it.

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


def run_untrusted_code(
    payload: str,
    wheel_root: Path,
    timeout: float | None = None,
) -> SubprocessResult:
    """Execute a Python payload with the extracted wheel importable.

    The payload runs with the caller's privileges; see the module docstring
    for what this does NOT protect against.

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
        return SubprocessResult(
            returncode=-1,
            stdout=(exc.stdout or b"").decode("utf-8", "replace")
            if isinstance(exc.stdout, bytes)
            else (exc.stdout or ""),
            stderr="execution timeout",
            timed_out=True,
        )
    return SubprocessResult(
        returncode=completed.returncode,
        stdout=completed.stdout,
        stderr=completed.stderr,
        timed_out=False,
    )
