"""Category D checks: identity and security (MIRI-PY-018…025)."""

from __future__ import annotations

import json
import re

from pydantic import JsonValue

from ....core.naming import normalize_name
from ..constants import (
    ADVISORY_SOURCE_TYPES,
    ADVISORY_TYPE_PUBLIC_OSV,
    DISTRIBUTION_PRIVATE,
    FIELD_PURL,
    FILE_EXT_JSON,
    FILE_LIFECYCLE,
    PUBLIC_OSV_HOST,
    PURL_PYPI_PATTERN,
    UPDATE_CHECK_TYPES,
)
from ..context import WheelContext
from ..findings import CheckOutcome, SkipReason, Violation
from ..models import CheckDefinition
from ._shared import (
    _is_wellformed_url,
    _lifecycle_document,
    _schema_check,
    _single_violation,
)


def check_lifecycle_valid(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-018: lifecycle.json present and valid against lifecycle-v1.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    return _schema_check(context, definition, FILE_LIFECYCLE, required=True)


def check_purl_coherence(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-019: identity.purl name+version exactly match METADATA.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    document = _lifecycle_document(context)
    if document is None:
        return _single_violation(
            definition, context, ["lifecycle.json missing or unparsable"]
        )
    purl = document.get("identity", {}).get(FIELD_PURL, "")
    match = re.match(PURL_PYPI_PATTERN, purl)
    if match is None:
        return _single_violation(
            definition, context, [f"purl {purl!r} is not a valid pkg:pypi purl"]
        )
    purl_name, purl_version = match.group(1), match.group(2)
    problems: list[str] = []
    declared_name = context.declared_name or ""
    if normalize_name(purl_name) != normalize_name(declared_name):
        problems.append(
            f"purl name {purl_name!r} does not match METADATA Name {declared_name!r}"
        )
    if purl_version != context.declared_version:
        problems.append(
            f"purl version {purl_version!r} does not match METADATA "
            f"Version {context.declared_version!r}"
        )
    if problems:
        return _single_violation(definition, context, problems)
    return CheckOutcome.passed(definition)


def check_distribution_registry(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-020: distribution set; registry a well-formed index URL.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    document = _lifecycle_document(context)
    if document is None:
        return _single_violation(
            definition, context, ["lifecycle.json missing or unparsable"]
        )
    identity = document.get("identity", {})
    problems: list[str] = []
    if not identity.get("distribution"):
        problems.append("identity.distribution not set")
    registry = identity.get("registry", "")
    if not _is_wellformed_url(registry):
        problems.append(f"identity.registry {registry!r} is not a well-formed URL")
    if problems:
        return _single_violation(definition, context, problems)
    return CheckOutcome.passed(definition)


def check_advisory_sources(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-021: at least one advisory source with valid type and URL.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    document = _lifecycle_document(context)
    if document is None:
        return _single_violation(
            definition, context, ["lifecycle.json missing or unparsable"]
        )
    sources = document.get("advisory_sources") or []
    problems: list[str] = []
    if not sources:
        problems.append("advisory_sources is empty")
    for index, source in enumerate(sources):
        source_type = source.get("type", "")
        if source_type not in ADVISORY_SOURCE_TYPES:
            problems.append(f"entry {index}: unknown type {source_type!r}")
        location = source.get("url") or source.get("path") or ""
        if not location:
            problems.append(f"entry {index}: no url or path")
        elif source_type != "osv-local" and not _is_wellformed_url(location):
            problems.append(f"entry {index}: url {location!r} is not well-formed")
    if problems:
        return _single_violation(definition, context, problems)
    return CheckOutcome.passed(definition)


def check_private_source_rule(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-022: private distribution must not rely solely on public OSV.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    document = _lifecycle_document(context)
    if document is None:
        return _single_violation(
            definition, context, ["lifecycle.json missing or unparsable"]
        )
    if document.get("identity", {}).get("distribution") != DISTRIBUTION_PRIVATE:
        return CheckOutcome.passed(definition)
    sources = document.get("advisory_sources") or []
    non_public = [
        source
        for source in sources
        if source.get("type") != ADVISORY_TYPE_PUBLIC_OSV
        or PUBLIC_OSV_HOST not in (source.get("url") or "")
    ]
    if not non_public:
        return _single_violation(
            definition,
            context,
            [
                "private distribution relies solely on public OSV — empty "
                "results would be indistinguishable from 'not vulnerable'"
            ],
        )
    return CheckOutcome.passed(definition)


def check_update_check(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-023: update_check type and URL are valid.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    document = _lifecycle_document(context)
    if document is None:
        return _single_violation(
            definition, context, ["lifecycle.json missing or unparsable"]
        )
    update_check = document.get("update_check", {})
    problems: list[str] = []
    check_type = update_check.get("type", "")
    if check_type not in UPDATE_CHECK_TYPES:
        problems.append(
            f"update_check.type {check_type!r} not in {sorted(UPDATE_CHECK_TYPES)}"
        )
    url = update_check.get("url", "")
    if not _is_wellformed_url(url):
        problems.append(f"update_check.url {url!r} is not a well-formed URL")
    if problems:
        return _single_violation(definition, context, problems)
    return CheckOutcome.passed(definition)


def check_sbom_presence(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-024: wheels bundling non-Python components carry SBOMs.

    Conditional: pure-Python wheels skip with full weight (PEP 770 applies
    only when binary components are bundled).

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    if not context.has_binary_components:
        return CheckOutcome.skipped(definition, SkipReason.CONDITION_NOT_APPLICABLE)
    if context.sbom_files:
        return CheckOutcome.passed(definition)
    return _single_violation(
        definition,
        context,
        ["binary components present but no .dist-info/sboms/ data (PEP 770)"],
    )


def _collect_purls(node: JsonValue) -> list[str]:
    """Recursively collect values of 'purl' keys from a parsed document.

    Args:
        node: Any parsed JSON node.

    Returns:
        Every string found under a 'purl' key, in document order.
    """
    found: list[str] = []
    if isinstance(node, dict):
        for key, value in node.items():
            if key == FIELD_PURL and isinstance(value, str):
                found.append(value)
            else:
                found.extend(_collect_purls(value))
    elif isinstance(node, list):
        for item in node:
            found.extend(_collect_purls(item))
    return found


def check_sbom_purls(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-025: SBOM component purls are well-formed.

    Conditional: skips with full weight when no SBOM data is present.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    if not context.sbom_files:
        return CheckOutcome.skipped(definition, SkipReason.CONDITION_NOT_APPLICABLE)
    violations: list[Violation] = []
    for member in context.sbom_files:
        if not member.endswith(FILE_EXT_JSON):
            continue
        text = context.read_text(member)
        if text is None:
            continue
        try:
            document = json.loads(text)
        except ValueError:
            continue  # malformed SBOM JSON is MIRI-PY-024/013 territory
        for purl in _collect_purls(document):
            if not re.match(r"^pkg:[a-z0-9.+-]+/", purl):
                violations.append(
                    Violation.for_check(
                        definition,
                        f"malformed component purl {purl!r}",
                        location=member,
                    )
                )
    if violations:
        return CheckOutcome.failed(definition, violations)
    return CheckOutcome.passed(definition)
