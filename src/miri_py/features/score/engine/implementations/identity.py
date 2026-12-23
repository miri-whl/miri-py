"""Category D checks: identity and security (MIRI-PY-018…025).

MIRI-PY-023, the update check, is in `update_check.py`.
"""

from __future__ import annotations

import json
import re
from typing import Final
from urllib.parse import urlparse

from pydantic import JsonValue

from miri_framework.purl import Purl

from .....core.naming import normalize_name
from ..constants import (
    ADVISORY_TYPE_PUBLIC_OSV,
    DISTRIBUTION_OPEN_SOURCE,
    DISTRIBUTION_PRIVATE,
    DISTRIBUTION_VALUES,
    FIELD_ADVISORY_SOURCES,
    FIELD_COMPONENTS,
    FIELD_NAME,
    FIELD_PURL,
    FILE_EXT_JSON,
    INTERNAL_HOST_MARKERS,
    PROJECT_PAGE_SEGMENTS,
    PUBLIC_INDEX_HOSTS,
    PUBLIC_OSV_HOST,
    PURL_TYPE_PYPI,
    REGISTRY_PLACEHOLDERS,
    AdvisorySourceType,
)
from ..context import WheelContext
from ..findings import CheckOutcome, SkipReason, Violation
from ..models import CheckDefinition
from ._shared import (
    _is_wellformed_url,
    _single_violation,
)

#: Where a problem about the whole advisory list sorts: before every entry's.
NO_ENTRY: Final[int] = -1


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
    document = context.shipped.lifecycle
    if document is None:
        return _single_violation(
            definition, context, ["lifecycle.json missing or unparsable"]
        )
    identity = document.identity
    purl = identity.purl
    # A purl written as anything but a string is quoted as written.
    shown = identity.written(FIELD_PURL) if identity.misread(FIELD_PURL) else purl
    # Parsed, not matched: the qualifiers of `pkg:generic/x@1.0?repository_url=`
    # are not part of the version, and reading them as part of it failed
    # every wheel that declared its channel the way 0.10.0 asks.
    parsed = Purl.parse(purl)
    if parsed is None:
        return _single_violation(
            definition,
            context,
            [
                f"purl {shown!r} is not a versioned purl "
                "(expected pkg:<type>/<name>@<version>)"
            ],
        )
    problems: list[str] = []
    problems.extend(_purl_type_problems(parsed, purl, identity.registry))
    declared_name = context.declared_name or ""
    if normalize_name(parsed.name) != normalize_name(declared_name):
        problems.append(
            f"purl name {parsed.name!r} does not match METADATA Name {declared_name!r}"
        )
    if parsed.version != context.declared_version:
        problems.append(
            f"purl version {parsed.version!r} does not match METADATA "
            f"Version {context.declared_version!r}"
        )
    if problems:
        return _single_violation(definition, context, problems)
    return CheckOutcome.passed(definition)


def _purl_type_problems(parsed: Purl, purl: str, registry: str) -> list[str]:
    """Clauses 4 and 5: the purl's type names the channel the wheel comes from.

    The clause reads "the purl type is not `pkg:pypi` **for a wheel
    distributed through a Python index**", and that condition was never
    implemented: any type but `pypi` was refused, with a message saying
    the purl was "not a valid pkg:pypi purl". The schema says otherwise.
    `lifecycle-v1.json` constrains `identity.purl` with
    `^pkg:[a-z][a-z0-9.+-]*/.+@.+`, which admits every purl type, so the
    message named a rule the document it cited does not contain. Clause
    3 of the same check repeats that misreading in prose; clause 4 is
    the one with the condition, and the condition is the point.

    The channel is `identity.registry`, judged by the same shape test
    MIRI-PY-020 clause 4 uses. A registry that is index-shaped is a
    Python index and its purl type must be `pypi`, so dependency
    confusion is still caught exactly where it can happen. A registry
    that is not index-shaped already fails 020, and piling a second
    MUST on the same declaration reported one defect twice.

    Standard 0.10.0 added clause 5 for a wheel no index distributes: its
    purl is `pkg:generic` and MUST carry a `repository_url`, which names
    the repository as its channel. That repository is then the wheel's
    registry, so clause 4 does not read it as an index. A registry that
    is index-shaped and is not that repository still is one, and a
    `pkg:generic` purl on it is the mismatch clause 4 exists for.

    Args:
        parsed: The purl, split.
        purl: The whole purl, for the message.
        registry: The declared registry URL.

    Returns:
        One message per clause that fires, else empty.
    """
    if parsed.type == PURL_TYPE_PYPI:
        return []
    if parsed.is_generic and not parsed.repository_url:
        return [
            f"purl {purl!r} is pkg:generic with no repository_url qualifier, "
            "so it names no channel to join advisories against"
        ]
    if parsed.is_direct and _same_location(parsed.repository_url, registry):
        return []
    if not _is_index_shaped(registry):
        return []
    return [
        f"purl {purl!r} is type {parsed.type!r}, but identity.registry "
        f"{registry!r} is a Python index, which serves pkg:pypi"
    ]


def _same_location(first: str, second: str) -> bool:
    """Whether two URLs name one place, ignoring case and a trailing slash.

    Args:
        first: One URL.
        second: The other.

    Returns:
        True when they match once normalized.
    """
    return first.rstrip("/").lower() == second.rstrip("/").lower()


def _is_index_shaped(registry: str) -> bool:
    """Whether a registry URL looks like an index rather than a page.

    Args:
        registry: The declared registry URL.

    Returns:
        True when the URL is absolute and carries no project-page
        segment. An unset registry is not an index.
    """
    if not registry or not _is_wellformed_url(registry):
        return False
    path = (urlparse(registry).path or "").lower()
    return not any(segment in path for segment in PROJECT_PAGE_SEGMENTS)


def check_distribution_registry(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-020: the distribution and registry declarations, all four clauses.

    This implemented two of the definition's four clauses and its
    docstring said "well-formed index URL", conflating a URL that parses
    with a URL pip could install from. A release page
    (`https://github.com/org/repo/releases`) passed: it is well-formed,
    and nothing looked at what it pointed to. Reported by the standards
    team against their own wheel, which scored a check that should have
    failed.

    Each clause below is a pure function of the artifact, as check-v3
    requires — no clause consults the network or a judgement of taste.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    document = context.shipped.lifecycle
    if document is None:
        return _single_violation(
            definition, context, ["lifecycle.json missing or unparsable"]
        )
    identity = document.identity
    problems: list[str] = []

    # Clause 1: the value is one of a closed pair, not merely present.
    distribution = identity.distribution
    if not distribution:
        problems.append("identity.distribution not set")
    elif distribution not in DISTRIBUTION_VALUES:
        problems.append(
            f"identity.distribution {distribution!r} is not one of "
            f"{sorted(DISTRIBUTION_VALUES)}"
        )

    registry = identity.registry
    # 0.10.0: where the purl is pkg:generic, the repository IS the
    # installable channel, so clause 4's page test does not apply to it.
    parsed = Purl.parse(identity.purl)
    problems.extend(
        _registry_problems(
            registry, pages_matter=parsed is None or not parsed.is_generic
        )
    )

    # Clause 3: the two declarations must not contradict each other.
    if distribution and registry:
        problems.extend(_contradiction_problems(distribution, registry))

    if problems:
        return _single_violation(definition, context, problems)
    return CheckOutcome.passed(definition)


def _registry_host(registry: str) -> str:
    """The host of a registry URL, lower-cased.

    Args:
        registry: The declared registry URL.

    Returns:
        The host, or an empty string when the URL has none.
    """
    return (urlparse(registry).hostname or "").lower()


def _registry_problems(registry: str, *, pages_matter: bool = True) -> list[str]:
    """Clauses 2 and 4: the registry URL itself.

    Args:
        registry: The declared registry URL.
        pages_matter: Whether clause 4 applies; False for a `pkg:generic`
            wheel, whose registry is its repository.

    Returns:
        One message per clause that fires; empty when the URL is an
        absolute, non-placeholder, index-shaped location.
    """
    if not registry:
        return ["identity.registry not set"]
    if registry.strip().lower() in REGISTRY_PLACEHOLDERS:
        return [f"identity.registry {registry!r} is a placeholder, not a registry"]
    if not _is_wellformed_url(registry):
        return [f"identity.registry {registry!r} is not an absolute http(s) URL"]

    # Clause 4: a page a person reads is not an index pip can be pointed
    # at. Judged on the path, because the host alone cannot tell them
    # apart - pypi.org serves both /simple/ and /project/.
    if not pages_matter:
        return []
    path = (urlparse(registry).path or "").lower()
    for segment in PROJECT_PAGE_SEGMENTS:
        if segment in path:
            return [
                f"identity.registry {registry!r} points at a project page "
                f"({segment!r}), not an installable index URL"
            ]
    return []


def _contradiction_problems(distribution: str, registry: str) -> list[str]:
    """Clause 3: a private package on a public index, or the reverse.

    Args:
        distribution: The declared distribution kind.
        registry: The declared registry URL.

    Returns:
        One message when the pair contradicts itself, else empty.
    """
    host = _registry_host(registry)
    if distribution == DISTRIBUTION_PRIVATE and host in PUBLIC_INDEX_HOSTS:
        return [
            f"identity.distribution is {DISTRIBUTION_PRIVATE!r} but "
            f"identity.registry {registry!r} is a public index"
        ]
    internal = any(marker in host for marker in INTERNAL_HOST_MARKERS)
    if distribution == DISTRIBUTION_OPEN_SOURCE and internal:
        return [
            f"identity.distribution is {DISTRIBUTION_OPEN_SOURCE!r} but "
            f"identity.registry {registry!r} is an internal-only index"
        ]
    return []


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
    document = context.shipped.lifecycle
    if document is None:
        return _single_violation(
            definition, context, ["lifecycle.json missing or unparsable"]
        )
    sources = document.advisory_sources
    left_out = document.dropped(FIELD_ADVISORY_SOURCES)
    problems: list[tuple[int, str]] = []
    if document.misread(FIELD_ADVISORY_SOURCES):
        problems.append((NO_ENTRY, "advisory_sources is not a list"))
    elif not sources and not left_out:
        problems.append((NO_ENTRY, "advisory_sources is empty"))
    problems.extend(
        (item.index, f"entry {item.index}: not an object")
        for item in left_out
        if item.index is not None
    )
    for index, source in document.indexed(FIELD_ADVISORY_SOURCES, sources):
        source_type = source.type
        declared = AdvisorySourceType.of(source_type)
        if declared is None:
            problems.append((index, f"entry {index}: unknown type {source_type!r}"))
        location = source.location()
        if not location:
            problems.append((index, f"entry {index}: no url or path"))
        # Whether a location must be a URL is a property of the source
        # type, so the type answers it. This compared against the bare
        # literal "osv-local" — silently false if either spelling
        # drifted, which would have demanded a URL of a local path.
        #
        # An undeclared type still requires a URL, which is what the
        # literal comparison did: it already reported the unknown type
        # above, and dropping the location problem as well would have
        # said less about a document than before. A parity check across
        # every input caught that; the first rewrite reported one
        # problem where this reports two.
        elif (
            declared is None or declared.location_is_a_url
        ) and not _is_wellformed_url(location):
            problems.append(
                (index, f"entry {index}: url {location!r} is not well-formed")
            )
    if problems:
        # In the document's order: an entry left out sits where it was written.
        ordered = sorted(problems, key=lambda problem: problem[0])
        return _single_violation(definition, context, [text for _at, text in ordered])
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
    document = context.shipped.lifecycle
    if document is None:
        return _single_violation(
            definition, context, ["lifecycle.json missing or unparsable"]
        )
    if document.identity.distribution != DISTRIBUTION_PRIVATE:
        return CheckOutcome.passed(definition)
    sources = document.advisory_sources
    non_public = [
        source
        for source in sources
        if source.type != ADVISORY_TYPE_PUBLIC_OSV or PUBLIC_OSV_HOST not in source.url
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
    if not context.sbom_files:
        return _single_violation(
            definition,
            context,
            ["binary components present but no .dist-info/sboms/ data (PEP 770)"],
        )
    # Clause 2. Presence was all this checked, which is the vacuous
    # reading: a document covering a library the wheel does not carry
    # satisfies a directory test and leaves the bundled component as
    # invisible to a scanner as shipping no SBOM at all. The standard's
    # own fixture pack has an arm for exactly this (native-mismatch:
    # bundles libgreet, declares libssl) and it passed here until the
    # coverage test below existed.
    if not _sbom_covers_a_bundled_component(context):
        return _single_violation(
            definition,
            context,
            [
                ".dist-info/sboms/ data covers no bundled component "
                "(PEP 770); the components it declares are not in this wheel"
            ],
        )
    return CheckOutcome.passed(definition)


def _sbom_covers_a_bundled_component(context: WheelContext) -> bool:
    """Whether any SBOM component names a library the wheel carries.

    Matching is by name rather than by purl, because a purl carries a
    type and a version the file inventory does not: the wheel has
    `libs/libgreet-2.1.so` and the document says
    `pkg:generic/libgreet@2.1.0`. The name is the part both can agree on.

    Args:
        context: The wheel under analysis.

    Returns:
        True when at least one declared component is present here.
    """
    bundled = context.bundled_component_names
    if not bundled:
        return False
    for member in context.sbom_files:
        text = context.read_text(member)
        if text is None:
            continue
        try:
            document = json.loads(text)
        except ValueError:
            continue  # malformed SBOM JSON is MIRI-PY-013 territory
        for name in _collect_component_names(document):
            candidate = name.lower()
            if candidate in bundled or candidate.removeprefix("lib") in bundled:
                return True
    return False


def _collect_component_names(node: JsonValue) -> list[str]:
    """Every component name a parsed SBOM declares.

    Reads `name` only under a `components` list, so the document's own
    metadata.component — which names the wheel, not a bundled library —
    cannot satisfy coverage of itself.

    Args:
        node: Any parsed JSON node.

    Returns:
        The declared component names, in document order.
    """
    found: list[str] = []
    if isinstance(node, dict):
        for key, value in node.items():
            if key == FIELD_COMPONENTS and isinstance(value, list):
                for item in value:
                    if not isinstance(item, dict):
                        continue
                    name = item.get(FIELD_NAME)
                    if isinstance(name, str):
                        found.append(name)
            else:
                found.extend(_collect_component_names(value))
    elif isinstance(node, list):
        for item in node:
            found.extend(_collect_component_names(item))
    return found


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
