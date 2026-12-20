"""Serving the producer server over HTTP, and the guard in front of it (M8).

stdio needs the client to start miri itself. An agent in a sandbox or a
container cannot, so `miri serve --http` listens instead: on
127.0.0.1:8765 unless told otherwise, at `/mcp`, speaking MCP's
streamable HTTP.

Every request passes three checks, in this order, before the SDK sees it:

1. **Host** (421): the name the client used must be one this server
   answers to, with its port. A web page that rebinds a name of its own
   to 127.0.0.1 sends that name, and is refused here.
2. **Origin** (403): a browser names the page that made the request. A
   page from anywhere but this server is refused, a page on another port
   of localhost included; a request with no Origin is not a browser's.
3. **Bearer token** (401): when `MCP_TOKEN` is set, every request carries
   it as `Authorization: Bearer ...`, compared in constant time.

Binding beyond loopback without `MCP_TOKEN` is refused: anything that can
reach the port could otherwise write into the project. The token is read
from the environment only, never from an option, which other users of the
machine could read in the process list, and it is never printed.

Nothing here imports the MCP SDK or a web framework: the guard is a plain
ASGI wrapper, so it is tested without either.
"""

from __future__ import annotations

import hmac
import ipaddress
import re
from collections.abc import Iterable, Mapping
from typing import TYPE_CHECKING, Final

from pydantic import BaseModel, ConfigDict, SecretStr

from miri_framework.cli.output import ErrorCode

from ...core.service import ServiceError

if TYPE_CHECKING:
    # The ASGI types, for the checker only: starlette comes with the mcp
    # extra, and `miri serve --help` must work without it.
    from starlette.types import ASGIApp, Receive, Scope, Send

#: The variable the token is read from.
TOKEN_VARIABLE: Final[str] = "MCP_TOKEN"
#: The shortest token accepted: `secrets.token_urlsafe(32)` gives 43.
MIN_TOKEN_LENGTH: Final[int] = 32
DEFAULT_HOST: Final[str] = "127.0.0.1"
DEFAULT_PORT: Final[int] = 8765
#: Where the server answers, the SDK's own default.
ENDPOINT_PATH: Final[str] = "/mcp"
#: The names a loopback client may use, whichever loopback is bound.
LOOPBACK_NAMES: Final[tuple[str, ...]] = ("127.0.0.1", "localhost", "[::1]")
LOCALHOST: Final[str] = "localhost"
USAGE_EXIT: Final[int] = 2

SCOPE_TYPE: Final[str] = "type"
SCOPE_HEADERS: Final[str] = "headers"
SCOPE_HTTP: Final[str] = "http"
HEADER_HOST: Final[bytes] = b"host"
HEADER_ORIGIN: Final[bytes] = b"origin"
HEADER_AUTHORIZATION: Final[bytes] = b"authorization"
HEADER_AUTHENTICATE: Final[bytes] = b"www-authenticate"
HEADER_CONTENT_TYPE: Final[bytes] = b"content-type"
CONTENT_TYPE_TEXT: Final[bytes] = b"text/plain; charset=utf-8"
SCHEME_BEARER: Final[str] = "bearer"
CHALLENGE_BEARER: Final[bytes] = b"Bearer"
HEADER_ENCODING: Final[str] = "latin-1"

STATUS_MISDIRECTED: Final[int] = 421
STATUS_FORBIDDEN: Final[int] = 403
STATUS_UNAUTHORIZED: Final[int] = 401
REFUSED_HOST: Final[str] = "this server does not answer to that Host"
REFUSED_ORIGIN: Final[str] = "requests from that Origin are refused"
REFUSED_TOKEN: Final[str] = "missing or wrong bearer token"

#: A name with its port: `host:8765`, or `[::1]:8765`.
NAME_WITH_PORT: Final[re.Pattern[str]] = re.compile(r"^(\[[^\]]+\]|[^:\[\]]+):\d+$")

ERROR_NO_TOKEN: Final[str] = (
    "--host {host} reaches beyond this machine, and anything that can reach "
    "the port could write into the project; set " + TOKEN_VARIABLE + " to a "
    "token of at least {length} characters, or serve on 127.0.0.1"
)
ERROR_SHORT_TOKEN: Final[str] = (
    TOKEN_VARIABLE + " is shorter than {length} characters; make one with "
    "python -c 'import secrets; print(secrets.token_urlsafe(32))'"
)
ERROR_BAD_PORT: Final[str] = "--port {port} is not a port: give 1 to 65535"
MAX_PORT: Final[int] = 65535


def is_loopback(host: str) -> bool:
    """Whether a bind address keeps the server on this machine.

    Args:
        host: The address or name to bind.

    Returns:
        True for `localhost` and any loopback address.
    """
    if host == LOCALHOST:
        return True
    try:
        return ipaddress.ip_address(host.strip("[]")).is_loopback
    except ValueError:
        return False


def _bracketed(name: str) -> str:
    """A name as it appears in a Host header: an IPv6 address in brackets.

    Args:
        name: A host name or address.

    Returns:
        The name, bracketed when it is an IPv6 address.
    """
    try:
        address = ipaddress.ip_address(name.strip("[]"))
    except ValueError:
        return name.lower()
    return f"[{address}]" if address.version == 6 else str(address)


def _is_unspecified(host: str) -> bool:
    """Whether a bind address means every interface, which no client names.

    Args:
        host: The address to bind.

    Returns:
        True for 0.0.0.0 and ::.
    """
    try:
        return ipaddress.ip_address(host.strip("[]")).is_unspecified
    except ValueError:
        return False


class HttpSettings(BaseModel):
    """Where the server listens, the names it answers to, and its token.

    Attributes:
        host: The address it binds.
        port: The port it binds.
        hosts: The Host header values it answers to, each `name:port`.
        address: The `name:port` a client is told to use, one of `hosts`.
        token: The bearer token every request must carry, or None.
    """

    model_config = ConfigDict(frozen=True)

    host: str
    port: int
    hosts: frozenset[str]
    address: str
    token: SecretStr | None

    @classmethod
    def choose(
        cls,
        host: str | None,
        port: int | None,
        allow_hosts: Iterable[str],
        environ: Mapping[str, str],
    ) -> HttpSettings:
        """The settings for `--http`, refusing a bind that would be open.

        Args:
            host: `--host`, or None for 127.0.0.1.
            port: `--port`, or None for 8765.
            allow_hosts: Each `--allow-host`: a further name clients use,
                such as `host.docker.internal`, with or without a port.
            environ: The process environment, which holds the token.

        Returns:
            The settings.

        Raises:
            ServiceError: USAGE_ERROR for a port out of range, a short
                token, or a bind beyond loopback without a token.
        """
        host = host or DEFAULT_HOST
        port = DEFAULT_PORT if port is None else port
        if not 1 <= port <= MAX_PORT:
            raise ServiceError(
                ErrorCode.USAGE_ERROR,
                ERROR_BAD_PORT.format(port=port),
                exit_code=USAGE_EXIT,
            )
        given = environ.get(TOKEN_VARIABLE, "")
        if given and len(given) < MIN_TOKEN_LENGTH:
            raise ServiceError(
                ErrorCode.USAGE_ERROR,
                ERROR_SHORT_TOKEN.format(length=MIN_TOKEN_LENGTH),
                exit_code=USAGE_EXIT,
            )
        if not given and not is_loopback(host):
            raise ServiceError(
                ErrorCode.USAGE_ERROR,
                ERROR_NO_TOKEN.format(host=host, length=MIN_TOKEN_LENGTH),
                exit_code=USAGE_EXIT,
            )
        unspecified = _is_unspecified(host)
        names = [*LOOPBACK_NAMES, *([] if unspecified else [host])]
        hosts = {f"{_bracketed(name)}:{port}" for name in names}
        allowed = [
            name.lower() if NAME_WITH_PORT.match(name) else f"{_bracketed(name)}:{port}"
            for name in allow_hosts
        ]
        hosts.update(allowed)
        # A client cannot name 0.0.0.0 or ::, and the Host check refuses
        # it, so the address it is told is a name it can use: the first
        # --allow-host, which is why one was given, else this machine.
        if not unspecified:
            address = f"{_bracketed(host)}:{port}"
        elif allowed:
            address = allowed[0]
        else:
            address = f"{DEFAULT_HOST}:{port}"
        return cls(
            host=host,
            port=port,
            hosts=frozenset(hosts),
            address=address,
            token=SecretStr(given) if given else None,
        )

    @property
    def url(self) -> str:
        """Where a client reaches the server, at a name the Host check accepts.

        Returns:
            The endpoint's URL.
        """
        return f"http://{self.address}{ENDPOINT_PATH}"

    def origins(self) -> frozenset[str]:
        """The page origins a browser may send: this server's own.

        Returns:
            `http://name:port` for each name it answers to.
        """
        return frozenset(f"http://{host}" for host in self.hosts)


def _header(scope: Scope, name: bytes) -> str | None:
    """One request header, decoded, or None when it is absent.

    Args:
        scope: The ASGI request scope.
        name: The header's name, lower case.

    Returns:
        Its first value.
    """
    for key, value in scope.get(SCOPE_HEADERS, []):
        if key.lower() == name:
            return bytes(value).decode(HEADER_ENCODING)
    return None


def _token_matches(header: str | None, token: SecretStr) -> bool:
    """Whether an Authorization header carries the token.

    Args:
        header: The header's value, or None.
        token: The token.

    Returns:
        True when it is `Bearer <token>`; the comparison takes the same
        time however much of the token is right.
    """
    scheme, _, given = (header or "").partition(" ")
    if scheme.lower() != SCHEME_BEARER:
        return False
    expected = token.get_secret_value().encode()
    return hmac.compare_digest(given.strip().encode(), expected)


class HttpGuard:
    """An ASGI wrapper that checks Host, Origin and the token, then passes on.

    Attributes:
        app: The application behind it: the SDK's streamable HTTP app.
        settings: What it checks against.
    """

    def __init__(self, app: ASGIApp, settings: HttpSettings) -> None:
        """Wrap an application.

        Args:
            app: The application behind the guard.
            settings: What it checks against.
        """
        self.app = app
        self.settings = settings
        self._origins = settings.origins()

    def refusal(self, scope: Scope) -> tuple[int, str] | None:
        """Why a request is refused, if it is.

        Args:
            scope: The ASGI request scope.

        Returns:
            The status and the reason, or None to let it through.
        """
        host = (_header(scope, HEADER_HOST) or "").lower()
        if host not in self.settings.hosts:
            return STATUS_MISDIRECTED, REFUSED_HOST
        origin = _header(scope, HEADER_ORIGIN)
        if origin is not None and origin.lower() not in self._origins:
            return STATUS_FORBIDDEN, REFUSED_ORIGIN
        token = self.settings.token
        if token is not None and not _token_matches(
            _header(scope, HEADER_AUTHORIZATION), token
        ):
            return STATUS_UNAUTHORIZED, REFUSED_TOKEN
        return None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Answer a refused request; hand every other one on.

        Lifespan events, which carry no request, always pass.

        Args:
            scope: The ASGI scope.
            receive: The ASGI receive callable.
            send: The ASGI send callable.
        """
        refused = self.refusal(scope) if scope.get(SCOPE_TYPE) == SCOPE_HTTP else None
        if refused is None:
            await self.app(scope, receive, send)
            return
        status, reason = refused
        headers = [(HEADER_CONTENT_TYPE, CONTENT_TYPE_TEXT)]
        if status == STATUS_UNAUTHORIZED:
            headers.append((HEADER_AUTHENTICATE, CHALLENGE_BEARER))
        await send(
            {"type": "http.response.start", "status": status, "headers": headers}
        )
        await send({"type": "http.response.body", "body": reason.encode()})
