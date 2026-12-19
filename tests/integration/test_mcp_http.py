"""`miri serve --http` as a client on the network meets it (phase 0.12.0, M8).

One server process listens on a free loopback port with `MCP_TOKEN` set.
Plain requests show each refusal: 401 without the token, 421 for a Host
the server does not answer to, 403 for a page from another origin. The
SDK's own HTTP client, carrying the token, then lists and calls the
tools, as an agent in a sandbox would.
"""

from __future__ import annotations

import contextlib
import os
import secrets
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any, Final

import pytest

pytest.importorskip("mcp")

import anyio  # noqa: E402
import httpx  # noqa: E402
from mcp import Client  # noqa: E402
from mcp.client.streamable_http import (  # noqa: E402
    create_mcp_http_client,
    streamable_http_client,
)

from miri_py.app.mcp import TOOLS  # noqa: E402
from miri_py.app.mcp.http import TOKEN_VARIABLE  # noqa: E402

pytestmark = [pytest.mark.integration, pytest.mark.slow]

START_TIMEOUT_SECONDS: Final[float] = 30.0
POLL_SECONDS: Final[float] = 0.2
STOP_TIMEOUT_SECONDS: Final[float] = 10.0
INITIALIZE: Final[dict[str, Any]] = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "test", "version": "1"},
    },
}
MCP_HEADERS: Final[dict[str, str]] = {
    "Content-Type": "application/json",
    "Accept": "application/json, text/event-stream",
}


class Listening:
    """A running `miri serve --http`: where it is, its token, its stderr.

    Attributes:
        url: The endpoint.
        port: The port it listens on.
        token: The token every request must carry.
        process: The server process.
    """

    def __init__(self, port: int, token: str, process: subprocess.Popen[str]) -> None:
        """Record a started server.

        Args:
            port: Its port.
            token: Its token.
            process: Its process.
        """
        self.port = port
        self.url = f"http://127.0.0.1:{port}/mcp"
        self.token = token
        self.process = process

    def post(self, **headers: str) -> httpx.Response:
        """POST an initialize request with the given extra headers.

        Args:
            headers: Header names (underscores for dashes) and values.

        Returns:
            The response.
        """
        sent = MCP_HEADERS | {
            name.replace("_", "-"): value for name, value in headers.items()
        }
        return httpx.post(self.url, json=INITIALIZE, headers=sent, timeout=10)

    @property
    def bearer(self) -> str:
        """The Authorization header value that is let in.

        Returns:
            `Bearer <token>`.
        """
        return f"Bearer {self.token}"


def _free_port() -> int:
    """A loopback port nothing listens on now.

    Returns:
        The port.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        port: int = probe.getsockname()[1]
        return port


def _wait_until_listening(port: int, process: subprocess.Popen[str]) -> None:
    """Block until the port accepts a connection.

    Args:
        port: The port.
        process: The server, which must not have exited.

    Raises:
        AssertionError: When it exits or never listens.
    """
    deadline = time.monotonic() + START_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        assert process.poll() is None, process.stderr.read() if process.stderr else ""
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=POLL_SECONDS):
                return
        except OSError:
            time.sleep(POLL_SECONDS)
    raise AssertionError(f"miri serve --http never listened on {port}")


@contextlib.contextmanager
def _serving(project: Path) -> Iterator[Listening]:
    """Start `miri serve --http` on a free port with a fresh token, and stop it.

    Args:
        project: The folder it serves.

    Yields:
        The running server.
    """
    port, token = _free_port(), secrets.token_urlsafe(32)
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "miri_py",
            "serve",
            "--http",
            "--port",
            str(port),
            "-C",
            str(project),
        ],
        env=os.environ | {TOKEN_VARIABLE: token},
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        _wait_until_listening(port, process)
        yield Listening(port, token, process)
    finally:
        if process.poll() is None:
            process.terminate()
            process.communicate(timeout=STOP_TIMEOUT_SECONDS)


@pytest.fixture(scope="module")
def listening(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Listening]:
    """One server for the module's requests.

    Args:
        tmp_path_factory: pytest's session-wide temporary folders.

    Yields:
        The running server.
    """
    with _serving(tmp_path_factory.mktemp("http-project")) as server:
        yield server


class TestRefusals:
    """Each check answers with its own status, before the SDK sees anything."""

    def test_no_token_is_401(self, listening: Listening) -> None:
        """The challenge names the scheme a client should use."""
        response = listening.post()
        assert response.status_code == 401
        assert response.headers["www-authenticate"] == "Bearer"

    def test_a_wrong_token_is_401(self, listening: Listening) -> None:
        """Close is not enough."""
        response = listening.post(Authorization=f"{listening.bearer}x")
        assert response.status_code == 401

    def test_a_foreign_host_is_421(self, listening: Listening) -> None:
        """A rebinding page sends its own name, token or not."""
        response = listening.post(
            Authorization=listening.bearer, Host=f"evil.example:{listening.port}"
        )
        assert response.status_code == 421

    def test_a_page_on_another_local_port_is_403(self, listening: Listening) -> None:
        """Another server on localhost is another origin."""
        response = listening.post(
            Authorization=listening.bearer, Origin="http://localhost:3000"
        )
        assert response.status_code == 403

    def test_the_right_token_reaches_the_server(self, listening: Listening) -> None:
        """Through all three checks to the MCP handshake."""
        response = listening.post(Authorization=listening.bearer)
        assert response.status_code == 200


class TestAClient:
    """The SDK's HTTP client, as an agent in a sandbox would use it."""

    def test_it_lists_and_calls_the_tools(self, listening: Listening) -> None:
        """Every tool in the table, and a call that answers its envelope."""

        async def go() -> tuple[set[str], Any]:
            headers = {"Authorization": listening.bearer}
            async with create_mcp_http_client(headers=headers) as http:
                async with Client(
                    streamable_http_client(listening.url, http_client=http)
                ) as client:
                    listed = await client.list_tools()
                    called = await client.call_tool("version", {})
                    return {
                        tool.name for tool in listed.tools
                    }, called.structured_content

        names, version = anyio.run(go)
        assert names == {spec.name for spec in TOOLS}
        assert version["ok"] is True
        assert version["command"] == "version"


def test_the_token_is_never_printed(tmp_path: Path) -> None:
    """Not on stdout, not on stderr, at start or while serving.

    Its own server, stopped here to read all it printed.

    Args:
        tmp_path: pytest's per-test folder.
    """
    with _serving(tmp_path) as server:
        server.post(Authorization=server.bearer)
        server.post(Authorization="Bearer wrong")
        server.process.terminate()
        stdout, stderr = server.process.communicate(timeout=STOP_TIMEOUT_SECONDS)
    assert server.url in stderr
    assert server.token not in stdout
    assert server.token not in stderr
