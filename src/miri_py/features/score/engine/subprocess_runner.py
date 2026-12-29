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

import inspect
import json
import subprocess
import sys
import zipfile
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType
from typing import Final, Self

from pydantic import BaseModel, ConfigDict, JsonValue

DEFAULT_TIMEOUT_SECONDS: Final[float] = 20.0

#: What the child reports when it was killed by the hard timeout. A
#: timeout leaves no traceback, so this is the only reason available.
REASON_TIMED_OUT: Final[str] = "timed out"

#: Prefix for the reason when a child exits non-zero saying nothing at
#: all -- the exit code is then the whole of what is known.
REASON_EXIT_PREFIX: Final[str] = "exit "

# Runs before any payload: put the extracted wheel first on sys.path and
# disable outbound network so example code cannot reach out. The socket
# CLASS stays intact — ssl/urllib3 subclass socket.socket at import time,
# so replacing the class with a function breaks innocent imports ("function()
# argument 'code' must be code"). Blocking happens at the connection layer.
#
# This is the one piece of Python here that stays a string, and the
# probes it launches deliberately do not. It IS the `-c` argument, so
# there is nothing for it to be read out of: as a module run by path,
# CPython puts that module's own directory on `sys.path[0]`, and the
# probes package would then shadow same-named modules in the wheel under
# analysis. A `-P` flag fixes that and is newer than the floor this
# package supports. Keep it short enough to read in one screen; anything
# with logic belongs in `probes/`, where the tools can see it.
_BOOTSTRAP: Final[str] = """
import json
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

# A probe module (see `probes/`) defines `main`, and its arguments arrive
# as a JSON array in argv[3]. A plain source payload passes no argv[3] and
# reaches none of this.
if len(sys.argv) > 3:
    _globals["main"](*json.loads(sys.argv[3]))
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

    @classmethod
    def from_completed(cls, completed: subprocess.CompletedProcess[str]) -> Self:
        """The result of a child that ended before the timeout.

        Args:
            completed: The finished process, its output captured as text.

        Returns:
            Its exit code and output.
        """
        return cls(
            returncode=completed.returncode,
            stdout=completed.stdout,
            stderr=completed.stderr,
            timed_out=False,
        )

    @property
    def ok(self) -> bool:
        """Whether the payload ran to completion successfully.

        Returns:
            True when the process exited 0 without timing out.
        """
        return self.returncode == 0 and not self.timed_out

    @property
    def failure_reason(self) -> str:
        """One line saying why the child failed.

        A Python traceback names its exception on the *last* line; every
        line before it is the bootstrap frames, which are identical for
        every failure. Two callers took the leading 200 characters and so
        reported the same sentence whatever went wrong -- a message that
        does not vary across failures that plainly differ.

        Returns:
            The timeout reason, else the final line of stderr, else the
            exit code.
        """
        if self.timed_out:
            return REASON_TIMED_OUT
        stderr = self.stderr.strip()
        if stderr:
            return stderr.splitlines()[-1]
        return f"{REASON_EXIT_PREFIX}{self.returncode}"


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
    arguments: Sequence[JsonValue] | None = None,
) -> SubprocessResult:
    """Execute a Python payload with the extracted wheel importable.

    The payload runs with the caller's privileges; see the module docstring
    for what this does NOT protect against.

    Args:
        payload: Python source to execute in the child process.
        wheel_root: Extracted wheel directory, placed first on sys.path.
        timeout: Hard wall-clock limit; DEFAULT_TIMEOUT_SECONDS when None.
        arguments: When given, the payload must define `main` and it is
            called in the child with these arguments. `run_probe` is the
            way to use this; a plain payload leaves it None.

    Returns:
        The captured result; a timeout yields returncode -1 with timed_out
        set instead of raising.
    """
    command = [sys.executable, "-c", _BOOTSTRAP, str(wheel_root), payload]
    if arguments is not None:
        command.append(json.dumps(arguments))
    try:
        completed = subprocess.run(
            command,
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
    return SubprocessResult.from_completed(completed)


def run_probe(
    probe: ModuleType,
    wheel_root: Path,
    arguments: Sequence[JsonValue] = (),
    timeout: float | None = None,
) -> SubprocessResult:
    """Execute a probe module against the extracted wheel.

    A probe is an ordinary module under `probes/` -- ruff formats it, mypy
    types it and a test can import it -- whose `main` prints one JSON
    document to stdout. Its source is shipped to the child verbatim and
    `main` is called there with `arguments`, so nothing is interpolated
    into source text.

    Args:
        probe: The probe module; must define `main` and import only the
            standard library, since it runs with the target wheel first on
            `sys.path`.
        wheel_root: Extracted wheel directory, placed first on sys.path.
        arguments: JSON-encodable positional arguments for `main`.
        timeout: Hard wall-clock limit; DEFAULT_TIMEOUT_SECONDS when None.

    Returns:
        The captured result, exactly as `run_untrusted_code` returns it.
    """
    return run_untrusted_code(
        inspect.getsource(probe),
        wheel_root,
        timeout=timeout,
        arguments=list(arguments),
    )
