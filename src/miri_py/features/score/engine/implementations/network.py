"""Network-required checks (MIRI-PY-005, 026, 027).

These contact live endpoints and therefore run only when the linter has the
``network`` capability; otherwise the runner skips them with
``network_unavailable`` per the standard's requirements field.

HTTP access goes through `miri_framework.http.http_fetch`, imported here so tests
stub the wire by patching this module's `http_fetch`. The fetcher holds
the SSRF guard: package-declared URLs are attacker-controlled input.
"""

from __future__ import annotations

import json
from typing import Final

from miri_framework.http import http_fetch

from .....core.naming import normalize_name
from ..context import WheelContext
from ..findings import CheckOutcome, SkipReason
from ..models import CheckDefinition
from ._shared import (
    DISTRIBUTION_PRIVATE,
    SimpleIndexResponse,
    VexDocument,
    _declared_identity,
    _declared_registry_base,
    _lifecycle_document,
    _single_violation,
)

# Registry integrity API for PEP 740 attestations (404 = none published).
# Relative to the declared registry base (identity.registry), PyPI by default.
PROVENANCE_PATH: Final[str] = "/integrity/{name}/{version}/{filename}/provenance"

# PEP 691 simple index, used to enumerate a project's published versions.
SIMPLE_INDEX_PATH: Final[str] = "/simple/{name}/"
SIMPLE_INDEX_ACCEPT: Final[str] = "application/vnd.pypi.simple.v1+json"


def fetch_published_versions(context: WheelContext) -> list[str] | None:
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
