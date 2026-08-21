"""Network-required checks (MIRI-PY-005, 026, 027).

These contact live endpoints and therefore run only when the linter has the
``network`` capability; otherwise the runner skips them with
``network_unavailable`` per the committee's requirements field.

HTTP access goes through :func:`http_fetch` so tests can stub the wire; all
requests carry a hard timeout and never follow more than a handful of
redirects (urllib's default).
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Final, Optional

from ..context import WheelContext, normalize_name
from ..findings import CheckOutcome, SkipReason
from ..models import CheckDefinition
from ._shared import (
    DISTRIBUTION_PRIVATE,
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
OPENVEX_CONTEXT_MARKER: Final[str] = "openvex"
CYCLONEDX_FORMAT_MARKER: Final[str] = "CycloneDX"


class FetchResult:
    """Minimal HTTP response surface the checks consume.

    Attributes:
        status: HTTP status code; 0 when the request failed outright.
        body: Response body text (possibly truncated by the caller's needs).
    """

    def __init__(self, status: int, body: str):
        """Store the response pair.

        Args:
            status: HTTP status code.
            body: Response body text.
        """
        self.status = status
        self.body = body


def http_fetch(url: str, accept: str | None = None) -> FetchResult:
    """Fetch a URL with a hard timeout.

    Tests monkeypatch this single seam; implementations never touch urllib
    directly.

    Args:
        url: The URL to GET.
        accept: Optional Accept header (e.g. the PEP 691 JSON content type).

    Returns:
        The status/body pair; failures yield status 0 (network error) or the
        HTTP error status.
    """
    scheme = urllib.parse.urlparse(url).scheme
    if scheme not in ("http", "https"):
        # Metadata-supplied URLs must never open local files or custom schemes.
        return FetchResult(0, "")
    headers = {"User-Agent": USER_AGENT}
    if accept:
        headers["Accept"] = accept
    request = urllib.request.Request(url, headers=headers)  # noqa: S310
    try:
        with urllib.request.urlopen(  # noqa: S310 — scheme validated above
            request, timeout=HTTP_TIMEOUT_SECONDS
        ) as response:
            return FetchResult(
                response.status, response.read(65536).decode("utf-8", "replace")
            )
    except urllib.error.HTTPError as exc:
        return FetchResult(exc.code, "")
    except (urllib.error.URLError, OSError, ValueError):
        return FetchResult(0, "")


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
    if result.status == 404:
        return []
    if result.status != 200:
        return None
    try:
        body = json.loads(result.body)
    except ValueError:
        return None
    versions = body.get("versions")
    return [str(v) for v in versions] if isinstance(versions, list) else None


def check_publish_attestations(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-005: the release carries index-hosted PEP 740 attestations.

    Consults the wheel's own identity block: private distributions are out
    of scope (no public index to host attestations), and a declared registry
    replaces the pypi.org default rather than being ignored.

    Args:
        context: The wheel under analysis.
        definition: The committee definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    identity = _declared_identity(context)
    if identity.get("distribution") == DISTRIBUTION_PRIVATE:
        return CheckOutcome.skipped(definition, SkipReason.CONDITION_NOT_APPLICABLE)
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
    if result.status == 200:
        return CheckOutcome.passed(definition)
    if result.status == 404:
        return _single_violation(
            definition,
            context,
            ["no index-hosted attestations for this file (PEP 740)"],
        )
    return _single_violation(
        definition,
        context,
        [f"integrity API unreachable (HTTP {result.status or 'error'})"],
    )


def check_vex_wellformed(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-026: the vex URL, if present, serves a VEX document.

    Args:
        context: The wheel under analysis.
        definition: The committee definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    document = _lifecycle_document(context)
    vex_url = (document or {}).get("vex")
    if not vex_url:
        return CheckOutcome.passed(definition)  # if-present check
    result = http_fetch(str(vex_url))
    if result.status != 200:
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
    context_value = str(body.get("@context", ""))
    is_openvex = OPENVEX_CONTEXT_MARKER in context_value.lower()
    is_cyclonedx = body.get("bomFormat") == CYCLONEDX_FORMAT_MARKER
    if not (is_openvex or is_cyclonedx or "statements" in body):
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
        definition: The committee definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    document = _lifecycle_document(context)
    policy_url = ((document or {}).get("support") or {}).get("security_policy")
    if not policy_url:
        return _single_violation(
            definition, context, ["support.security_policy not declared"]
        )
    result = http_fetch(str(policy_url))
    if result.status >= 400 or result.status == 0:
        return _single_violation(
            definition,
            context,
            [
                f"security policy URL does not resolve "
                f"(HTTP {result.status or 'error'})"
            ],
        )
    return CheckOutcome.passed(definition)
