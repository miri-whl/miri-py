"""Network-required checks (MIRI-PY-005, 026, 027).

These contact live endpoints and therefore run only when the linter has the
``network`` capability; otherwise the runner skips them with
``network_unavailable`` per the standard's requirements field.

HTTP access goes through :func:`http_fetch` so tests can stub the wire. The
checks fetch package-declared URLs, so the fetcher is hardened against
being used as an SSRF primitive: HTTPS only, hosts must resolve to public
(global) addresses only, and every redirect target is re-validated under
the same rules before it is followed. All requests carry a hard timeout.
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

from ....core.naming import normalize_name
from ..context import WheelContext
from ..findings import CheckOutcome, SkipReason
from ..models import CheckDefinition
from ._shared import (
    DISTRIBUTION_PRIVATE,
    SimpleIndexResponse,
    UrlScheme,
    VexDocument,
    _declared_identity,
    _declared_registry_base,
    _lifecycle_document,
    _single_violation,
)

HTTP_TIMEOUT_SECONDS: Final[float] = 10.0
USER_AGENT: Final[str] = "miri-py-linter"

# Registry integrity API for PEP 740 attestations (404 = none published).
# Relative to the declared registry base (identity.registry), PyPI by default.
PROVENANCE_PATH: Final[str] = "/integrity/{name}/{version}/{filename}/provenance"

# PEP 691 simple index, used to enumerate a project's published versions.
SIMPLE_INDEX_PATH: Final[str] = "/simple/{name}/"
SIMPLE_INDEX_ACCEPT: Final[str] = "application/vnd.pypi.simple.v1+json"

# Markers identifying a VEX document in either supported format.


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
    # answers, and the two used to be three separate string literals.
    if parsed.scheme != UrlScheme.HTTPS:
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


def fetch_published_versions(context: WheelContext) -> list | None:
    """The project's published versions per its declared registry (PEP 691).

    Args:
        context: The wheel under analysis (declared name + registry).

    Returns:
        The version list ([] when the project is unknown to the index, i.e.
        never published), or None when the index could not be queried.
    """
    name = context.declared_name
    if not name:
        return None
    url = _declared_registry_base(context) + SIMPLE_INDEX_PATH.format(
        name=normalize_name(name)
    )
    result = http_fetch(url, accept=SIMPLE_INDEX_ACCEPT)
    if result.not_found():
        return []
    if not result.ok():
        return None
    try:
        body = json.loads(result.body)
    except ValueError:
        return None
    index = SimpleIndexResponse.of(body)
    return None if index is None else list(index.declared_versions())


def check_publish_attestations(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-005: the release carries index-hosted PEP 740 attestations.

    Consults the wheel's own identity block: private distributions are out
    of scope (no public index to host attestations), and a declared registry
    replaces the pypi.org default rather than being ignored.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    0.5.0's precedence rule, which this check is one of five subject to:
    evaluate the condition first. A private distribution has no public
    index to host attestations, so the obligation does not exist and the
    check is EXCLUDED — the capability is irrelevant. A public one is
    obliged, so a run that cannot reach the index FORFEITS rather than
    failing: "nobody looked" is not "it is absent".

    That distinction was the defect. An unreachable index reported a
    violation, so a capability-less run would have failed an artifact
    for something nobody checked — and the 404 case is the *only* one
    where absence is established. The runner gated this check before the
    implementation saw it, which masked the fault rather than fixing it.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    identity = _declared_identity(context)
    if identity.distribution == DISTRIBUTION_PRIVATE:
        return CheckOutcome.skipped(definition, SkipReason.CONDITION_NOT_APPLICABLE)
    if not context.network_allowed:
        return CheckOutcome.skipped(definition, SkipReason.NETWORK_UNAVAILABLE)
    name = context.declared_name
    version = context.declared_version
    if not name or not version:
        return _single_violation(
            definition, context, ["no name/version to query the index with"]
        )
    url = _declared_registry_base(context) + PROVENANCE_PATH.format(
        name=normalize_name(name),
        version=version,
        filename=context.wheel_path.name,
    )
    result = http_fetch(url)
    if result.ok():
        return CheckOutcome.passed(definition)
    # A 404 is the index answering: it holds no attestations for this
    # file. Anything else is the index not answering.
    if result.not_found():
        return _single_violation(
            definition,
            context,
            ["no index-hosted attestations for this file (PEP 740)"],
        )
    return CheckOutcome.skipped(definition, SkipReason.NETWORK_UNAVAILABLE)


def check_vex_wellformed(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-026: the vex URL, if present, serves a VEX document.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    document = _lifecycle_document(context)
    vex_url = document.vex if document else ""
    if not vex_url:
        return CheckOutcome.passed(definition)  # if-present check
    result = http_fetch(vex_url)
    if not result.ok():
        return _single_violation(
            definition,
            context,
            [f"vex URL does not resolve (HTTP {result.status or 'error'})"],
        )
    try:
        body = json.loads(result.body)
    except ValueError:
        return _single_violation(
            definition, context, ["vex URL does not serve a JSON document"]
        )
    if not VexDocument.of(body).is_recognisable():
        return _single_violation(
            definition,
            context,
            ["document at vex URL is neither OpenVEX nor CycloneDX VEX"],
        )
    return CheckOutcome.passed(definition)


def check_security_policy(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-027: support.security_policy is present and resolvable.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    document = _lifecycle_document(context)
    policy_url = document.support.security_policy if document else ""
    if not policy_url:
        return _single_violation(
            definition, context, ["support.security_policy not declared"]
        )
    result = http_fetch(str(policy_url))
    if result.unreachable():
        return _single_violation(
            definition,
            context,
            [
                f"security policy URL does not resolve "
                f"(HTTP {result.status or 'error'})"
            ],
        )
    return CheckOutcome.passed(definition)
