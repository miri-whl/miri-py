"""A network trap: a loopback proxy that records each connection and refuses it.

Checks MIRI-CLI-026, 027 and 041 ask what a command does on the network:
whether an ordinary command phones home, whether `check-update` degrades
when the network is gone, whether a command declared `open_world: false`
reaches out. The judge can't watch a process's sockets portably, so it
offers the subject a proxy instead. `HTTP_PROXY`, `HTTPS_PROXY` and
`ALL_PROXY` point at a listener on the loopback address, which reads the
request line, records the host the client asked for, and answers 403.

The trap sees clients that honour the proxy variables: urllib, requests,
httpx, curl and Go's net/http all do. A client that opens its own sockets
passes unseen, so an empty record means "nothing reached the trap", never
"nothing reached the network". Every outcome built on it says so.
"""

from __future__ import annotations

import socket
import threading
from types import TracebackType
from typing import Final

#: The loopback address the trap listens on; port 0 lets the OS choose.
TRAP_HOST: Final[str] = "127.0.0.1"
#: How long the trap waits for a client's request line.
READ_TIMEOUT_SECONDS: Final[float] = 2.0
#: How often the accept loop looks at its stop flag.
ACCEPT_POLL_SECONDS: Final[float] = 0.1
#: The most of a request the trap reads to find its first line.
REQUEST_BYTES: Final[int] = 4096
#: What every client is told: the proxy refuses.
REFUSAL: Final[bytes] = (
    b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
)
#: The variables a client reads for its proxy, both spellings, since
#: curl reads the lower case and most libraries read either.
PROXY_VARIABLES: Final[tuple[str, ...]] = (
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "ALL_PROXY",
    "http_proxy",
    "https_proxy",
    "all_proxy",
)
#: The variables that would let a client go round the proxy.
BYPASS_VARIABLES: Final[tuple[str, ...]] = ("NO_PROXY", "no_proxy")
#: What a connection that sent no readable request line records.
UNREADABLE_REQUEST: Final[str] = "a connection with no readable request line"
#: What the outcome of a check built on the trap says about its limit.
TRAP_LIMIT: Final[str] = (
    "the trap sees clients that honour HTTP_PROXY, HTTPS_PROXY and ALL_PROXY; "
    "one that opens its own sockets is not seen"
)
CONNECT_METHOD: Final[str] = "CONNECT"
URL_SCHEME_SEPARATOR: Final[str] = "://"


def requested_host(request_line: str) -> str:
    """The host a proxied request line asks for.

    Args:
        request_line: The first line a client sent, such as
            `CONNECT api.github.com:443 HTTP/1.1` or
            `GET http://example.com/x HTTP/1.1`.

    Returns:
        The host, with its port when the line names one; the line itself
        when it names no host.
    """
    parts = request_line.split()
    if len(parts) < 2:
        return request_line or UNREADABLE_REQUEST
    method, target = parts[0], parts[1]
    if method.upper() == CONNECT_METHOD:
        return target
    if URL_SCHEME_SEPARATOR in target:
        return target.split(URL_SCHEME_SEPARATOR, 1)[1].split("/", 1)[0]
    return request_line


class NetworkTrap:
    """A loopback proxy that records each connection and refuses it.

    Use it as a context manager around one invocation, and pass `env()`
    into the subject's environment.
    """

    def __init__(self) -> None:
        """Make a trap that is not listening yet."""
        self._server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._reaches: list[str] = []
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._serve, daemon=True)

    def __enter__(self) -> NetworkTrap:
        """Start listening.

        Returns:
            The trap.
        """
        self._server.bind((TRAP_HOST, 0))
        self._server.listen()
        self._server.settimeout(ACCEPT_POLL_SECONDS)
        self._thread.start()
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        """Stop listening and wait for the accept loop to end.

        Args:
            kind: The exception type, if one is propagating.
            error: The exception, if one is propagating.
            trace: Its traceback.
        """
        self._stop.set()
        self._thread.join()
        self._server.close()

    @property
    def url(self) -> str:
        """The proxy URL a client is given.

        Returns:
            `http://127.0.0.1:<port>`.
        """
        host, port = self._server.getsockname()
        return f"http://{host}:{port}"

    def env(self, base: dict[str, str]) -> dict[str, str]:
        """An environment that sends a client's requests to the trap.

        Args:
            base: The environment to start from.

        Returns:
            A copy with every proxy variable pointing at the trap and the
            bypass variables removed.
        """
        environment = {
            name: value for name, value in base.items() if name not in BYPASS_VARIABLES
        }
        environment.update(dict.fromkeys(PROXY_VARIABLES, self.url))
        return environment

    def reaches(self) -> tuple[str, ...]:
        """What clients asked the trap for, in arrival order.

        Returns:
            One host per connection.
        """
        with self._lock:
            return tuple(self._reaches)

    def _serve(self) -> None:
        """Accept, record and refuse until told to stop."""
        while not self._stop.is_set():
            try:
                client, _ = self._server.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            with client:
                host = requested_host(self._first_line(client))
                with self._lock:
                    self._reaches.append(host)
                try:
                    client.sendall(REFUSAL)
                except OSError:
                    continue

    @staticmethod
    def _first_line(client: socket.socket) -> str:
        """The first line a client sent, or empty when it sent none.

        Args:
            client: The accepted connection.

        Returns:
            The line, decoded leniently.
        """
        client.settimeout(READ_TIMEOUT_SECONDS)
        try:
            data = client.recv(REQUEST_BYTES)
        except OSError:
            return ""
        return data.split(b"\r\n", 1)[0].decode("latin-1").strip()
