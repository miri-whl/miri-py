"""Fetching a URL that a package declared, without being steered by it.

Two features fetch: the network checks (MIRI-PY-005, 026, 027) and
`check-update`. Both go through `http_fetch`, so tests stub one seam and
every request gets the same guard. The URLs come from package metadata,
which is attacker-controlled input, so the fetcher refuses to become an
SSRF primitive: HTTPS only, hosts must resolve to public (global)
addresses only, and every redirect target is re-validated under the same
rules before it is followed. All requests carry a hard timeout.

Moved out of the score feature's `network` checks, where `check-update`
had to borrow it.
"""

from __future__ import annotations

import ipaddress
import json
import socket
import urllib.error
import urllib.parse
import urllib.request
from enum import StrEnum
from http import HTTPStatus
from http.client import HTTPMessage
from typing import IO, Final

from pydantic import BaseModel, ConfigDict, Field

HTTP_TIMEOUT_SECONDS: Final[float] = 10.0
USER_AGENT: Final[str] = "miri-py-linter"

#: The one scheme a declared URL may use.
HTTPS: Final[str] = "https"

# The fetcher reports a failure that never reached a server as status
# zero, which is not an HTTP code and has no HTTPStatus member.
REQUEST_FAILED: Final[int] = 0

# How much of a response body a check ever needs to read. Was a bare
# 65536 at the one call site.
MAX_BODY_BYTES: Final[int] = 65536


class FetchResult(BaseModel):
    """Minimal HTTP response surface the checks consume.

    What a status *means* is asked here rather than at each call site.
    Seven sites compared `result.status` against a bare 200, 404 or 400,
    which is both a magic number and the same derivation written seven
    times — and one of them also had to remember that zero means the
    request never left the process.

    Attributes:
        status: HTTP status code; REQUEST_FAILED when the request failed
            outright.
        body: Response body text (possibly truncated by the caller's
            needs).
    """

    model_config = ConfigDict(frozen=True)

    status: int = Field(default=REQUEST_FAILED)
    body: str = Field(default="")

    def ok(self) -> bool:
        """Whether the server answered successfully.

        Returns:
            True for 200 OK.
        """
        return self.status == HTTPStatus.OK

    def not_found(self) -> bool:
        """Whether the server said the resource does not exist.

        Returns:
            True for 404.
        """
        return self.status == HTTPStatus.NOT_FOUND

    def unreachable(self) -> bool:
        """Whether the URL failed to resolve to a usable response.

        Returns:
            True for any error status, and for a request that never
            reached a server at all.
        """
        return self.status >= HTTPStatus.BAD_REQUEST or self.status == REQUEST_FAILED


class UnsafeFetchUrl(Exception):
    """A URL failed the fetcher's SSRF safety rules."""


def _resolve_addresses(host: str) -> list[str]:
    """Resolve a hostname to its addresses (test seam).

    Args:
        host: The hostname to resolve.

    Returns:
        All resolved IP address strings.

    Raises:
        OSError: When the name does not resolve.
    """
    return [str(entry[4][0]) for entry in socket.getaddrinfo(host, None)]


# The one media type this linter sends.
CONTENT_TYPE_JSON: Final[str] = "application/json"


class HttpHeader(StrEnum):
    """The request headers this linter sets.

    HTTP's vocabulary, not ours, and the exact spelling is the
    contract — `Content-Type` is not `content-type` to a server that
    matches case, and a typo here is a header silently not sent rather
    than an error. Three literals at one call site, named once.
    """

    USER_AGENT = "User-Agent"
    ACCEPT = "Accept"
    CONTENT_TYPE = "Content-Type"


def _unsafe_url_reason(url: str) -> str | None:
    """Why a URL must not be fetched, or None when it is safe.

    Package-declared URLs are attacker-controlled input; this enforces
    HTTPS and public (global) destination addresses so the linter cannot
    be steered at loopback, RFC 1918, link-local, or cloud-metadata
    endpoints. Resolution is checked up front — a best-effort defense; a
    DNS answer that changes between this check and the connection (DNS
    rebinding) is out of scope for a lint tool and is why `--network`
    stays off by default.

    Args:
        url: The candidate URL.

    Returns:
        A human-readable refusal reason, or None when the URL is fetchable.
    """
    parsed = urllib.parse.urlparse(url)
    # A security policy URL must be https specifically — this is the
    # transport question, not the reachability one `UrlScheme.is_reachable`
    # answers in the checks.
    if parsed.scheme != HTTPS:
        return f"scheme {parsed.scheme!r} refused (security URLs must be https)"
    if not parsed.hostname:
        return "URL has no host"
    try:
        addresses = _resolve_addresses(parsed.hostname)
    except OSError:
        return f"host {parsed.hostname!r} does not resolve"
    if not addresses:
        return f"host {parsed.hostname!r} does not resolve"
    for address in addresses:
        try:
            ip = ipaddress.ip_address(address)
        except ValueError:
            return f"host {parsed.hostname!r} resolved to unparsable {address!r}"
        if not ip.is_global:
            return (
                f"host {parsed.hostname!r} resolves to non-public address "
                f"{address} (private/loopback/link-local/metadata ranges "
                "are refused)"
            )
    return None


class _ValidatedRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Redirect handler that re-validates every target before following.

    A public https URL 302-ing into internal http (or a private address)
    is the classic SSRF laundering move; each hop must independently pass
    the same rules as the original URL.
    """

    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: IO[bytes],
        code: int,
        # typeshed declares `msg` as a str, not a message object.
        msg: str,
        headers: HTTPMessage,
        newurl: str,
    ) -> urllib.request.Request | None:
        """Validate the redirect target, then defer to urllib.

        Args:
            req: The original request.
            fp: The response file object.
            code: The HTTP redirect status.
            msg: The HTTP status message.
            headers: The response headers.
            newurl: The redirect target.

        Returns:
            The follow-up request urllib should issue.

        Raises:
            UnsafeFetchUrl: When the target fails the safety rules.
        """
        reason = _unsafe_url_reason(newurl)
        if reason is not None:
            raise UnsafeFetchUrl(f"redirect to {newurl!r} refused: {reason}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER: Final[urllib.request.OpenerDirector] = urllib.request.build_opener(
    _ValidatedRedirectHandler
)


def http_fetch(
    url: str, accept: str | None = None, json_body: dict | None = None
) -> FetchResult:
    """Fetch a URL with a hard timeout and SSRF safety rules.

    Tests monkeypatch this single seam; implementations never touch urllib
    directly. HTTPS only; hosts must resolve to public addresses; redirect
    targets are re-validated per hop.

    Args:
        url: The URL to request.
        accept: Optional Accept header (e.g. the PEP 691 JSON content type).
        json_body: When given, the request becomes a POST carrying this
            object as JSON. Query APIs that take a body (OSV's, for one)
            need it, and routing them through this seam keeps them under
            the same SSRF guard as every other fetch rather than growing
            a second, unguarded path.

    Returns:
        The status/body pair; refusals and failures yield status 0, HTTP
        errors their status.
    """
    if _unsafe_url_reason(url) is not None:
        return FetchResult(status=REQUEST_FAILED, body="")
    headers = {HttpHeader.USER_AGENT.value: USER_AGENT}
    if accept:
        headers[HttpHeader.ACCEPT] = accept
    payload: bytes | None = None
    if json_body is not None:
        payload = json.dumps(json_body).encode("utf-8")
        headers[HttpHeader.CONTENT_TYPE] = CONTENT_TYPE_JSON
    request = urllib.request.Request(url, data=payload, headers=headers)  # noqa: S310
    try:
        with _OPENER.open(request, timeout=HTTP_TIMEOUT_SECONDS) as response:
            return FetchResult(
                status=response.status,
                body=response.read(MAX_BODY_BYTES).decode("utf-8", "replace"),
            )
    except urllib.error.HTTPError as exc:
        return FetchResult(status=exc.code, body="")
    except (UnsafeFetchUrl, urllib.error.URLError, OSError, ValueError):
        return FetchResult(status=REQUEST_FAILED, body="")
