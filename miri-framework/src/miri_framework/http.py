"""Fetching a URL that a package declared, without being steered by it.

Three callers fetch: the wheel family's network checks, miri's
`check-update`, and the cli family's release-SBOM rule, which fetches a URL
the subject's own `--describe` names. All go through this module, so tests
stub one seam and every request gets the same guard. The URLs come from package metadata,
which is attacker-controlled input, so the fetcher refuses to become an
SSRF primitive: HTTPS only, hosts must resolve to public (global)
addresses only, and every redirect target is re-validated under the same
rules before it is followed. All requests carry a hard timeout.

Moved out of the score feature's `network` checks, where `check-update`
had to borrow it, then out of miri's `core` into the framework, where the
cli family's rules could reach it.
"""

from __future__ import annotations

import ipaddress
import json
import os
import socket
import urllib.error
import urllib.parse
import urllib.request
from enum import StrEnum
from http import HTTPStatus
from http.client import HTTPMessage
from typing import IO, Final

from pydantic import BaseModel, ConfigDict, Field

from .json_types import JsonObject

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
#: How much of a binary download (an advisory archive) is read. A larger
#: archive is cut short, fails to open, and reads as unreachable.
MAX_BINARY_BYTES: Final[int] = 8 * 1024 * 1024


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


class BinaryFetchResult(FetchResult):
    """A response read as bytes, for a body that is not text.

    Attributes:
        content: The response bytes, cut at `MAX_BINARY_BYTES`.
    """

    content: bytes = Field(default=b"")


class UnsafeFetchUrl(Exception):
    """A URL failed the fetcher's SSRF safety rules."""


def github_token() -> str | None:
    """The GitHub token in the environment, if there is one.

    Callers send it only to `GITHUB_API_ROOT`, as an unredirected header,
    so neither another host nor a redirect target ever sees it.

    Returns:
        The first of GH_TOKEN and GITHUB_TOKEN that is set and not empty,
        or None.
    """
    return next(
        (os.environ[name] for name in GITHUB_TOKEN_VARIABLES if os.environ.get(name)),
        None,
    )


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
#: The media type GitHub's REST API documents for its JSON responses.
GITHUB_API_ACCEPT: Final[str] = "application/vnd.github+json"
#: The API host. A GitHub token is sent to URLs under it and no other.
GITHUB_API_ROOT: Final[str] = "https://api.github.com/"
#: What a release asset's API URL needs, to serve the file itself.
OCTET_STREAM: Final[str] = "application/octet-stream"
#: Where a GitHub token is looked for, in order: the GitHub CLI's
#: variable, then the one GitHub Actions provides.
GITHUB_TOKEN_VARIABLES: Final[tuple[str, ...]] = ("GH_TOKEN", "GITHUB_TOKEN")
#: The Authorization scheme a token-bearing API (GitHub's) expects.
BEARER_SCHEME: Final[str] = "Bearer"


class HttpHeader(StrEnum):
    """The request headers this linter sets.

    HTTP's vocabulary, not ours, and the exact spelling is the
    contract — `Content-Type` is not `content-type` to a server that
    matches case, and a typo here is a header silently not sent rather
    than an error. Three literals at one call site, named once.
    """

    USER_AGENT = "User-Agent"
    ACCEPT = "Accept"
    AUTHORIZATION = "Authorization"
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
    url: str,
    accept: str | None = None,
    json_body: JsonObject | None = None,
    bearer_token: str | None = None,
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
        bearer_token: When given, sent as `Authorization: Bearer` to this
            URL's host only. It is an unredirected header, which urllib
            leaves off a redirected request, so a redirect cannot carry
            the token to another host.

    Returns:
        The status/body pair; refusals and failures yield status 0, HTTP
        errors their status.
    """
    status, content = _request(
        url,
        accept=accept,
        json_body=json_body,
        bearer_token=bearer_token,
        limit=MAX_BODY_BYTES,
    )
    return FetchResult(status=status, body=content.decode("utf-8", "replace"))


def http_fetch_bytes(
    url: str, accept: str | None = None, bearer_token: str | None = None
) -> BinaryFetchResult:
    """Fetch a binary document under the same rules as `http_fetch`.

    Args:
        url: The URL to request.
        accept: Optional Accept header (`application/octet-stream` for a
            GitHub release asset).
        bearer_token: Sent to this URL's host only, as `http_fetch` sends it.

    Returns:
        The status and the bytes, cut at `MAX_BINARY_BYTES`.
    """
    status, content = _request(
        url,
        accept=accept,
        json_body=None,
        bearer_token=bearer_token,
        limit=MAX_BINARY_BYTES,
    )
    return BinaryFetchResult(status=status, content=content)


def _request(
    url: str,
    *,
    accept: str | None,
    json_body: JsonObject | None,
    bearer_token: str | None,
    limit: int,
) -> tuple[int, bytes]:
    """Make one request under the safety rules, and read at most `limit` bytes.

    Args:
        url: The URL to request.
        accept: Optional Accept header.
        json_body: When given, sent as a JSON POST body.
        bearer_token: When given, an unredirected Authorization header.
        limit: The most bytes read from the body.

    Returns:
        The status and the bytes read; status 0 and no bytes when the URL
        is refused or the request never reached a server, and no bytes
        with an HTTP error's status.
    """
    if _unsafe_url_reason(url) is not None:
        return REQUEST_FAILED, b""
    headers = {HttpHeader.USER_AGENT.value: USER_AGENT}
    if accept:
        headers[HttpHeader.ACCEPT] = accept
    payload: bytes | None = None
    if json_body is not None:
        payload = json.dumps(json_body).encode("utf-8")
        headers[HttpHeader.CONTENT_TYPE] = CONTENT_TYPE_JSON
    request = urllib.request.Request(url, data=payload, headers=headers)  # noqa: S310
    if bearer_token:
        request.add_unredirected_header(
            HttpHeader.AUTHORIZATION, f"{BEARER_SCHEME} {bearer_token}"
        )
    try:
        with _OPENER.open(request, timeout=HTTP_TIMEOUT_SECONDS) as response:
            return response.status, response.read(limit)
    except urllib.error.HTTPError as exc:
        return exc.code, b""
    except (UnsafeFetchUrl, urllib.error.URLError, OSError, ValueError):
        return REQUEST_FAILED, b""
