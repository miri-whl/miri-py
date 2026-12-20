"""The HTTP guard and its settings: Host, Origin and token, checked in that order (M8).

The guard is a plain ASGI wrapper, so these drive it with ASGI messages
and a stand-in application, with no network, SDK or web framework.
"""

from __future__ import annotations

from collections.abc import MutableMapping
from typing import Any, Final

import anyio
import pytest

from miri_framework.cli.output import ErrorCode
from miri_py.app.mcp.http import (
    DEFAULT_HOST,
    DEFAULT_PORT,
    MIN_TOKEN_LENGTH,
    TOKEN_VARIABLE,
    HttpGuard,
    HttpSettings,
    is_loopback,
)
from miri_py.core.service import ServiceError

TOKEN: Final[str] = "t" * MIN_TOKEN_LENGTH
PORT: Final[int] = 8765
HOST: Final[str] = f"127.0.0.1:{PORT}"
PASSED: Final[int] = 200


def _settings(token: str | None = TOKEN, **options: Any) -> HttpSettings:
    """Settings as `--http` would choose them, with a token by default.

    Args:
        token: The token in the environment, or None for none.
        options: `host`, `port` and `allow_hosts`, as the command passes them.

    Returns:
        The settings.
    """
    environ = {TOKEN_VARIABLE: token} if token else {}
    return HttpSettings.choose(
        options.get("host"),
        options.get("port"),
        options.get("allow_hosts", ()),
        environ,
    )


async def _inner(scope: Any, receive: Any, send: Any) -> None:
    """The application behind the guard: answers 200 to whatever reaches it.

    Args:
        scope: The ASGI scope.
        receive: Unused.
        send: The ASGI send callable.
    """
    await send({"type": "http.response.start", "status": PASSED, "headers": []})
    await send({"type": "http.response.body", "body": b"reached"})


def _request(
    settings: HttpSettings,
    host: str | None = HOST,
    origin: str | None = None,
    authorization: str | None = f"Bearer {TOKEN}",
) -> tuple[int, dict[bytes, bytes], bytes]:
    """Send one request through the guard.

    Args:
        settings: What the guard checks against.
        host: The Host header, or None to leave it out.
        origin: The Origin header, or None to leave it out.
        authorization: The Authorization header, or None to leave it out.

    Returns:
        The status, the headers and the body of the answer.
    """
    headers = [
        (name, value.encode())
        for name, value in (
            (b"host", host),
            (b"origin", origin),
            (b"authorization", authorization),
        )
        if value is not None
    ]
    scope: MutableMapping[str, Any] = {
        "type": "http",
        "method": "POST",
        "path": "/mcp",
        "headers": headers,
    }
    sent: list[MutableMapping[str, Any]] = []

    async def receive() -> MutableMapping[str, Any]:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: MutableMapping[str, Any]) -> None:
        sent.append(message)

    anyio.run(HttpGuard(_inner, settings), scope, receive, send)
    start, body = sent
    return start["status"], dict(start["headers"]), body["body"]


@pytest.mark.unit
class TestChoosing:
    """Where it listens, and when it refuses to."""

    def test_the_defaults_are_loopback_8765(self) -> None:
        """With nothing given, only this machine can reach it."""
        settings = _settings(token=None)
        assert (settings.host, settings.port) == (DEFAULT_HOST, DEFAULT_PORT)
        assert settings.url == f"http://127.0.0.1:{DEFAULT_PORT}/mcp"
        assert settings.token is None

    @pytest.mark.parametrize("host", ["0.0.0.0", "192.168.1.20", "::", "myhost"])
    def test_beyond_loopback_needs_a_token(self, host: str) -> None:
        """Anything that could reach the port could write into the project."""
        with pytest.raises(ServiceError) as raised:
            _settings(token=None, host=host)
        assert raised.value.code is ErrorCode.USAGE_ERROR
        assert TOKEN_VARIABLE in raised.value.message

    def test_beyond_loopback_with_a_token_is_allowed(self) -> None:
        """The token is what makes a network bind safe."""
        assert _settings(host="0.0.0.0").host == "0.0.0.0"

    def test_a_short_token_is_refused(self) -> None:
        """A guessable token is no guard; the refusal says how to make one."""
        with pytest.raises(ServiceError, match="token_urlsafe"):
            _settings(token="short")

    @pytest.mark.parametrize("port", [0, 70000])
    def test_a_port_out_of_range_is_refused(self, port: int) -> None:
        """The refusal comes before anything binds."""
        with pytest.raises(ServiceError, match="not a port"):
            _settings(port=port)

    def test_the_token_is_never_in_the_settings_text(self) -> None:
        """A log line or a traceback showing the settings hides it."""
        settings = _settings()
        assert TOKEN not in repr(settings)
        assert TOKEN not in str(settings.model_dump())

    @pytest.mark.parametrize(
        ("host", "loopback"),
        [("127.0.0.1", True), ("127.0.0.2", True), ("::1", True), ("localhost", True)]
        + [("0.0.0.0", False), ("10.0.0.1", False), ("example.com", False)],
    )
    def test_loopback_is_told_apart(self, host: str, loopback: bool) -> None:
        """Every loopback address keeps the server on this machine."""
        assert is_loopback(host) is loopback


@pytest.mark.unit
class TestNames:
    """The Host values it answers to."""

    def test_loopback_names_carry_the_port(self) -> None:
        """A client on this machine may use any loopback name."""
        hosts = _settings(port=9000).hosts
        assert {"127.0.0.1:9000", "localhost:9000", "[::1]:9000"} <= hosts

    def test_every_interface_is_not_a_name(self) -> None:
        """No client sends 0.0.0.0 as its Host."""
        assert not any(
            host.startswith("0.0.0.0") for host in _settings(host="0.0.0.0").hosts
        )

    @pytest.mark.parametrize(
        ("options", "address"),
        [
            ({}, f"127.0.0.1:{DEFAULT_PORT}"),
            ({"host": "myhost"}, f"myhost:{DEFAULT_PORT}"),
            ({"host": "0.0.0.0"}, f"127.0.0.1:{DEFAULT_PORT}"),
            ({"host": "::"}, f"127.0.0.1:{DEFAULT_PORT}"),
            (
                {"host": "0.0.0.0", "allow_hosts": ("host.docker.internal",)},
                f"host.docker.internal:{DEFAULT_PORT}",
            ),
            ({"host": "0.0.0.0", "allow_hosts": ("proxy:443",)}, "proxy:443"),
        ],
    )
    def test_the_url_names_an_address_the_check_accepts(
        self, options: dict[str, Any], address: str
    ) -> None:
        """The printed configuration works: its URL is never refused with 421.

        Every interface is no name a client can send, so a bind to it gives
        the first `--allow-host`, else this machine.
        """
        settings = _settings(**options)
        assert settings.url == f"http://{address}/mcp"
        assert settings.address in settings.hosts

    def test_an_allowed_name_takes_the_port_unless_it_has_one(self) -> None:
        """`--allow-host` adds a name, at this port or the one it gives."""
        hosts = _settings(allow_hosts=("host.docker.internal", "proxy:443")).hosts
        assert "host.docker.internal:8765" in hosts
        assert "proxy:443" in hosts


@pytest.mark.unit
class TestTheGuard:
    """421 for the Host, 403 for the Origin, 401 for the token."""

    def test_a_good_request_reaches_the_server(self) -> None:
        """Right Host, no Origin, right token."""
        status, _, body = _request(_settings())
        assert (status, body) == (PASSED, b"reached")

    @pytest.mark.parametrize("host", ["evil.example:8765", "127.0.0.1:9999", None])
    def test_a_wrong_host_is_misdirected(self, host: str | None) -> None:
        """A rebinding page sends its own name, and is refused with 421."""
        status, _, _ = _request(_settings(), host=host)
        assert status == 421

    @pytest.mark.parametrize(
        "origin",
        ["http://localhost:3000", "https://evil.example", "http://127.0.0.1", "null"],
    )
    def test_a_foreign_origin_is_forbidden(self, origin: str) -> None:
        """A page anywhere else, another local port included, gets 403."""
        status, _, _ = _request(_settings(), origin=origin)
        assert status == 403

    def test_the_server_s_own_origin_passes(self) -> None:
        """A page this server served is not foreign."""
        status, _, _ = _request(_settings(), origin=f"http://{HOST}")
        assert status == PASSED

    @pytest.mark.parametrize(
        "authorization",
        [None, "Bearer wrong", f"Basic {TOKEN}", f"Bearer {TOKEN}x", "Bearer"],
    )
    def test_a_missing_or_wrong_token_is_unauthorized(
        self, authorization: str | None
    ) -> None:
        """401, with the challenge naming the scheme, and the token never echoed."""
        status, headers, body = _request(_settings(), authorization=authorization)
        assert status == 401
        assert headers[b"www-authenticate"] == b"Bearer"
        assert TOKEN.encode() not in body

    def test_the_scheme_is_case_blind(self) -> None:
        """RFC 7235: `bearer` and `Bearer` are the same scheme."""
        status, _, _ = _request(_settings(), authorization=f"bearer {TOKEN}")
        assert status == PASSED

    def test_without_a_token_loopback_needs_none(self) -> None:
        """MCP_TOKEN unset on loopback: Host and Origin still checked."""
        settings = _settings(token=None)
        assert _request(settings, authorization=None)[0] == PASSED
        assert _request(settings, host="evil.example:8765")[0] == 421

    def test_the_host_is_checked_before_the_token(self) -> None:
        """A request for another name is misdirected, whatever it carries."""
        status, _, _ = _request(
            _settings(), host="evil.example:8765", authorization=None
        )
        assert status == 421

    def test_lifespan_events_pass(self) -> None:
        """Startup and shutdown carry no request, and reach the SDK."""
        reached: list[str] = []

        async def inner(scope: Any, receive: Any, send: Any) -> None:
            reached.append(scope["type"])

        async def nothing() -> dict[str, Any]:
            return {}

        async def ignore(message: Any) -> None:
            return None

        anyio.run(HttpGuard(inner, _settings()), {"type": "lifespan"}, nothing, ignore)
        assert reached == ["lifespan"]
