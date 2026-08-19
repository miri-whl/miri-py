"""Standard check implementations, keyed by MIRI-PY ID.

Each implementation takes the shared :class:`WheelContext` and its committee
definition and returns a :class:`CheckOutcome`. Severity always comes from the
definition; implementations decide only pass/fail/skip and count violations in
the definition's ``violation_unit``.

Which check ID maps to which implementation is declared in ``bindings.yaml``
(loaded by :mod:`.bindings`), never hardcoded here. Checks not yet implemented
are reported as skipped with ``execution_disabled`` — weight forfeited, never
silently passed.
"""

from __future__ import annotations

import json
import re
from importlib import resources
from typing import Callable, Final
from urllib.parse import urlparse

import jsonschema
from packaging.version import InvalidVersion, Version

from .constants import (
    ADVISORY_SOURCE_TYPES,
    ADVISORY_TYPE_PUBLIC_OSV,
    BUILD_WINDOW_TOLERANCE_SECONDS,
    CORE_METADATA_MAJOR_PREFIX,
    DISTRIBUTION_PRIVATE,
    DOC_API_REFERENCE_PREFIX,
    DOC_TROUBLESHOOTING_PREFIX,
    DOCS_DIR_NAME,
    EXAMPLES_DIR_NAME,
    FIELD_GENERATED_AT,
    FIELD_PURL,
    FIELD_SDK_VERSION,
    FILE_AGENT_EXAMPLES,
    FILE_API_GRAPH,
    FILE_EXT_JSON,
    FILE_EXT_PY,
    FILE_LIFECYCLE,
    FILE_MIGRATION_GUIDE,
    FILE_PROMPT_TEMPLATES,
    FILE_QUICKSTART,
    FILE_SDK_MANIFEST,
    FILE_TEMPLATES_INDEX,
    FILE_USAGE_PATTERNS,
    HEADER_METADATA_VERSION,
    HEADER_NAME,
    HEADER_VERSION,
    PUBLIC_OSV_HOST,
    PURL_PYPI_PATTERN,
    REQUIRED_DIST_INFO_FILES,
    UPDATE_CHECK_TYPES,
)
from .context import METADATA_SCHEMAS, WheelContext, normalize_name
from .findings import CheckOutcome, OutcomeStatus, SkipReason, Violation
from .models import CheckDefinition

CheckImpl = Callable[[WheelContext, CheckDefinition], CheckOutcome]
"""Signature every bound check implementation satisfies."""

_SCHEMAS_PACKAGE: Final[str] = "miri_py.schemas"


def _load_metadata_schema(schema_filename: str) -> dict:
    """Load one vendored agent-metadata JSON Schema.

    Args:
        schema_filename: Schema file name in the miri_py.schemas package.

    Returns:
        The parsed schema document.
    """
    schema_text = (resources.files(_SCHEMAS_PACKAGE) / schema_filename).read_text()
    return json.loads(schema_text)


def _single_violation(
    definition: CheckDefinition, context: WheelContext, problems: list[str]
) -> CheckOutcome:
    """Fail with ONE violation for per-artifact violation units.

    Args:
        definition: The failing check.
        context: The wheel under analysis (used for the location).
        problems: Individual findings, joined into the single violation.

    Returns:
        A failed outcome with exactly one violation.
    """
    return CheckOutcome.failed(
        definition,
        [
            Violation.for_check(
                definition, "; ".join(problems), location=context.wheel_path.name
            )
        ],
    )


def check_wheel_structure(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-001: dist-info with METADATA/WHEEL/RECORD; archive matches RECORD.

    Args:
        context: The wheel under analysis.
        definition: The committee definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    if context.archive is None:
        return _single_violation(definition, context, ["not a readable zip archive"])
    problems: list[str] = []
    if context.dist_info is None:
        count = len(context.dist_info_dirs)
        problems.append(
            "no .dist-info directory"
            if count == 0
            else f"{count} .dist-info directories"
        )
    else:
        for required in REQUIRED_DIST_INFO_FILES:
            if f"{context.dist_info}/{required}" not in context.names:
                problems.append(f"missing {context.dist_info}/{required}")
        record = context.record_paths
        if record is not None:
            unrecorded = [
                name
                for name in context.names
                if name not in record
                and not name.endswith("/RECORD")
                and not name.endswith("/")
            ]
            if unrecorded:
                problems.append(
                    f"{len(unrecorded)} archive member(s) not listed in RECORD"
                )
    if problems:
        return _single_violation(definition, context, problems)
    return CheckOutcome.passed(definition)


def check_core_metadata(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-002: METADATA parses as Core Metadata 2.x; name normalized.

    Args:
        context: The wheel under analysis.
        definition: The committee definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    headers = context.metadata_headers
    if headers is None:
        return _single_violation(
            definition, context, ["METADATA missing or unparsable"]
        )
    problems: list[str] = []
    metadata_version = headers.get(HEADER_METADATA_VERSION, "")
    if not metadata_version.startswith(CORE_METADATA_MAJOR_PREFIX):
        problems.append(f"Metadata-Version {metadata_version!r} is not 2.x")
    name = headers.get(HEADER_NAME)
    if not name:
        problems.append("Name header missing")
    if not headers.get(HEADER_VERSION):
        problems.append("Version header missing")
    if name:
        filename_distribution = context.wheel_path.name.split("-", 1)[0]
        if normalize_name(name) != normalize_name(filename_distribution):
            problems.append(
                f"normalized Name {normalize_name(name)!r} does not match "
                f"wheel filename distribution {filename_distribution!r}"
            )
    if problems:
        return _single_violation(definition, context, problems)
    return CheckOutcome.passed(definition)


def check_version_scheme(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-003: the version parses under the canonical PEP 440 scheme.

    Args:
        context: The wheel under analysis.
        definition: The committee definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    version = context.declared_version
    if version is None:
        return _single_violation(definition, context, ["no Version declared"])
    try:
        Version(version)
    except InvalidVersion:
        return _single_violation(
            definition, context, [f"version {version!r} is not valid PEP 440"]
        )
    return CheckOutcome.passed(definition)


def check_agent_metadata_present(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-006: the agent-metadata/ directory exists in the package.

    Args:
        context: The wheel under analysis.
        definition: The committee definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    if context.has_agent_metadata_dir:
        return CheckOutcome.passed(definition)
    return _single_violation(definition, context, ["no agent-metadata/ directory"])


def _schema_check(
    context: WheelContext,
    definition: CheckDefinition,
    basename: str,
    required: bool,
) -> CheckOutcome:
    """Shared present-and-valid logic for the agent-metadata documents.

    Args:
        context: The wheel under analysis.
        definition: The check being evaluated.
        basename: The document basename to look up and validate.
        required: Whether absence is a failure (vs a pass).

    Returns:
        The outcome, with one violation per schema error when invalid.
    """
    document, parse_error = context.agent_metadata_json(basename)
    if parse_error is not None:
        return CheckOutcome.failed(
            definition,
            [Violation.for_check(definition, parse_error, location=basename)],
        )
    if document is None:
        if required:
            return CheckOutcome.failed(
                definition,
                [
                    Violation.for_check(
                        definition, f"{basename} missing", location=basename
                    )
                ],
            )
        return CheckOutcome.passed(definition)
    schema = _load_metadata_schema(METADATA_SCHEMAS[basename])
    validator = jsonschema.Draft7Validator(schema)
    violations = [
        Violation.for_check(
            definition,
            error.message,
            location=f"{basename}:{'/'.join(str(part) for part in error.absolute_path)}",
        )
        for error in validator.iter_errors(document)
    ]
    if violations:
        return CheckOutcome.failed(definition, violations)
    return CheckOutcome.passed(definition)


def check_sdk_manifest(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-007: sdk-manifest.json present and schema-valid.

    Args:
        context: The wheel under analysis.
        definition: The committee definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    return _schema_check(context, definition, FILE_SDK_MANIFEST, required=True)


def check_usage_patterns(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-008: usage-patterns.json present and schema-valid.

    Args:
        context: The wheel under analysis.
        definition: The committee definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    return _schema_check(context, definition, FILE_USAGE_PATTERNS, required=True)


def check_migration_guide(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-009: migration-guide.json for non-initial releases (conditional).

    Whether this release is non-initial cannot be determined offline; when the
    file is absent the condition is treated as not applicable (full weight,
    normative per the check-requirements response §2), and when present it
    must validate.

    Args:
        context: The wheel under analysis.
        definition: The committee definition of this check.

    Returns:
        The check outcome (validated, or condition-not-applicable skip).
    """
    if FILE_MIGRATION_GUIDE not in context.agent_metadata_files:
        return CheckOutcome.skipped(definition, SkipReason.CONDITION_NOT_APPLICABLE)
    return _schema_check(context, definition, FILE_MIGRATION_GUIDE, required=False)


def check_api_graph(context: WheelContext, definition: CheckDefinition) -> CheckOutcome:
    """MIRI-PY-010: api-graph.json, if present, validates against its schema.

    Args:
        context: The wheel under analysis.
        definition: The committee definition of this check.

    Returns:
        The check outcome (absent counts as a pass for this SHOULD check).
    """
    return _schema_check(context, definition, FILE_API_GRAPH, required=False)


def check_version_coherence(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-012: sdk_version in every metadata file equals the wheel version.

    Args:
        context: The wheel under analysis.
        definition: The committee definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    wheel_version = context.declared_version
    if wheel_version is None:
        return _single_violation(definition, context, ["no wheel version to compare"])
    violations: list[Violation] = []
    for basename in sorted(context.agent_metadata_files):
        if not basename.endswith(FILE_EXT_JSON):
            continue
        document, _error = context.agent_metadata_json(basename)
        if not isinstance(document, dict):
            continue
        declared = document.get(FIELD_SDK_VERSION)
        if declared is not None and str(declared) != wheel_version:
            violations.append(
                Violation.for_check(
                    definition,
                    f"sdk_version {declared!r} != wheel version {wheel_version!r}",
                    location=basename,
                )
            )
    if violations:
        return CheckOutcome.failed(definition, violations)
    return CheckOutcome.passed(definition)


def check_json_hygiene(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-013: all metadata files parse as strict UTF-8 RFC 8259 JSON.

    Args:
        context: The wheel under analysis.
        definition: The committee definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    json_files = [
        basename
        for basename in sorted(context.agent_metadata_files)
        if basename.endswith(FILE_EXT_JSON)
    ]
    violations: list[Violation] = []
    for basename in json_files:
        _document, error = context.agent_metadata_json(basename)
        if error is not None:
            violations.append(Violation.for_check(definition, error, location=basename))
    population = (
        len(json_files) if definition.severity.population_unit is not None else None
    )
    if violations:
        return CheckOutcome.failed(definition, violations, population=population)
    return CheckOutcome(
        check_id=definition.id,
        status=OutcomeStatus.PASSED,
        population=population,
    )


def _lifecycle_document(context: WheelContext) -> dict | None:
    """The parsed lifecycle.json document, when present and parseable.

    Args:
        context: The wheel under analysis.

    Returns:
        The parsed document, or None when absent or malformed.
    """
    document, _error = context.agent_metadata_json(FILE_LIFECYCLE)
    return document if isinstance(document, dict) else None


def check_lifecycle_valid(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-018: lifecycle.json present and valid against lifecycle-v1.

    Args:
        context: The wheel under analysis.
        definition: The committee definition of this check.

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
        definition: The committee definition of this check.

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


def _is_wellformed_url(value: str) -> bool:
    """Whether a string is a well-formed http(s) URL.

    Args:
        value: The candidate URL.

    Returns:
        True for http/https URLs with a host ("reachable-by-construction"
        per the lifecycle spec — never probed live).
    """
    parsed = urlparse(value)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def check_distribution_registry(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-020: distribution set; registry a well-formed index URL.

    Args:
        context: The wheel under analysis.
        definition: The committee definition of this check.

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
        definition: The committee definition of this check.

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
        definition: The committee definition of this check.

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
        definition: The committee definition of this check.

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
        definition: The committee definition of this check.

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


def _collect_purls(node: object) -> list[str]:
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
        definition: The committee definition of this check.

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


def check_build_time_generation(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-011: generated_at timestamps sit within the build window.

    Offline determination: every metadata document's generated_at must parse
    and must not postdate the newest archive member beyond clock-skew
    tolerance — metadata edited after packaging cannot predate its archive.

    Args:
        context: The wheel under analysis.
        definition: The committee definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    import datetime as _datetime

    newest = context.newest_member_timestamp
    if newest is None:
        return _single_violation(definition, context, ["unreadable archive"])
    violations: list[Violation] = []
    for basename in sorted(context.agent_metadata_files):
        if not basename.endswith(FILE_EXT_JSON):
            continue
        document, _error = context.agent_metadata_json(basename)
        if not isinstance(document, dict) or FIELD_GENERATED_AT not in document:
            continue
        raw = str(document[FIELD_GENERATED_AT])
        try:
            stamp = _datetime.datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            violations.append(
                Violation.for_check(
                    definition,
                    f"generated_at {raw!r} is not an ISO timestamp",
                    location=basename,
                )
            )
            continue
        naive = stamp.replace(tzinfo=None)
        skew = (naive - newest).total_seconds()
        if skew > BUILD_WINDOW_TOLERANCE_SECONDS:
            violations.append(
                Violation.for_check(
                    definition,
                    f"generated_at {raw!r} postdates packaging by {skew:.0f}s",
                    location=basename,
                )
            )
    if violations:
        return CheckOutcome.failed(definition, violations)
    return CheckOutcome.passed(definition)


def check_quickstart_exists(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-014: examples/quickstart.py is present.

    Args:
        context: The wheel under analysis.
        definition: The committee definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    if any(name.endswith(f"/{FILE_QUICKSTART}") for name in context.example_files):
        return CheckOutcome.passed(definition)
    return _single_violation(
        definition,
        context,
        [f"no {EXAMPLES_DIR_NAME}/{FILE_QUICKSTART} in the package"],
    )


def _indexed_example_names(document: object) -> list[str]:
    """Example file names listed in an AGENT_EXAMPLES-style index.

    Args:
        document: The parsed index document.

    Returns:
        The file names declared by its entries (file/path/filename keys, or
        bare strings), basenames only.
    """
    entries = document.get("examples", []) if isinstance(document, dict) else []
    names: list[str] = []
    for entry in entries:
        if isinstance(entry, str):
            names.append(entry.rsplit("/", 1)[-1])
        elif isinstance(entry, dict):
            for key in ("file", "path", "filename"):
                value = entry.get(key)
                if isinstance(value, str):
                    names.append(value.rsplit("/", 1)[-1])
                    break
    return names


def check_example_index_coherent(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-016: AGENT_EXAMPLES.json entries ↔ files on disk, both ways.

    Args:
        context: The wheel under analysis.
        definition: The committee definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    text = context.dist_info_text(FILE_AGENT_EXAMPLES)
    if text is None:
        return _single_violation(
            definition, context, [f"{FILE_AGENT_EXAMPLES} missing from dist-info"]
        )
    try:
        document = json.loads(text)
    except ValueError as exc:
        return _single_violation(
            definition, context, [f"{FILE_AGENT_EXAMPLES} unparsable: {exc}"]
        )
    indexed = set(_indexed_example_names(document))
    on_disk = {name.rsplit("/", 1)[-1] for name in context.example_files}
    violations: list[Violation] = []
    for missing_file in sorted(indexed - on_disk):
        violations.append(
            Violation.for_check(
                definition,
                f"indexed example {missing_file!r} has no file on disk",
                location=FILE_AGENT_EXAMPLES,
            )
        )
    for unindexed in sorted(on_disk - indexed):
        violations.append(
            Violation.for_check(
                definition,
                f"example file {unindexed!r} is not in the index",
                location=unindexed,
            )
        )
    if violations:
        return CheckOutcome.failed(definition, violations)
    return CheckOutcome.passed(definition)


def check_error_handling_shown(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-017: examples demonstrate error/exception handling.

    Passes when at least one example handles errors; otherwise one violation
    per example lacking handling, in the committee's violation unit.

    Args:
        context: The wheel under analysis.
        definition: The committee definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    import ast as _ast

    if not context.example_files:
        return _single_violation(definition, context, ["no examples to inspect"])
    lacking: list[str] = []
    demonstrated = False
    for member in context.example_files:
        source = context.read_text(member) or ""
        try:
            tree = _ast.parse(source)
        except SyntaxError:
            lacking.append(member)
            continue
        has_handling = any(
            isinstance(node, (_ast.Try, _ast.Raise)) for node in _ast.walk(tree)
        )
        if has_handling:
            demonstrated = True
        else:
            lacking.append(member)
    if demonstrated:
        return CheckOutcome.passed(definition)
    violations = [
        Violation.for_check(
            definition, "example demonstrates no error handling", location=member
        )
        for member in lacking
    ]
    population = (
        len(context.example_files)
        if definition.severity.population_unit is not None
        else None
    )
    return CheckOutcome.failed(definition, violations, population=population)


def check_embedded_docs(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-037: docs/ directory with API reference and troubleshooting.

    Args:
        context: The wheel under analysis.
        definition: The committee definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    doc_members = [
        name
        for name in context.names
        if f"/{DOCS_DIR_NAME}/" in name and not name.endswith("/")
    ]
    problems: list[str] = []
    if not doc_members:
        problems.append(f"no {DOCS_DIR_NAME}/ directory in the package")
    else:
        basenames = [name.rsplit("/", 1)[-1] for name in doc_members]
        if not any(name.startswith(DOC_API_REFERENCE_PREFIX) for name in basenames):
            problems.append("docs/ lacks an api_reference document")
        if not any(name.startswith(DOC_TROUBLESHOOTING_PREFIX) for name in basenames):
            problems.append("docs/ lacks a troubleshooting document")
    if problems:
        return _single_violation(definition, context, problems)
    return CheckOutcome.passed(definition)


def check_templates_coherent(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-038: TEMPLATES.json entries ↔ template files; placeholders documented.

    Args:
        context: The wheel under analysis.
        definition: The committee definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    text = context.dist_info_text(FILE_TEMPLATES_INDEX)
    template_members = {
        name.rsplit("/", 1)[-1]
        for name in context.names
        if "/templates/" in name
        and name.endswith(FILE_EXT_PY)
        and not name.endswith("__init__.py")
    }
    if text is None:
        if template_members:
            return _single_violation(
                definition,
                context,
                [f"template files present but {FILE_TEMPLATES_INDEX} missing"],
            )
        return CheckOutcome.skipped(definition, SkipReason.CONDITION_NOT_APPLICABLE)
    try:
        document = json.loads(text)
    except ValueError as exc:
        return _single_violation(
            definition, context, [f"{FILE_TEMPLATES_INDEX} unparsable: {exc}"]
        )
    violations: list[Violation] = []
    indexed: set = set()
    for entry in document.get("templates", []) if isinstance(document, dict) else []:
        if not isinstance(entry, dict):
            continue
        file_name = str(entry.get("file", "")).rsplit("/", 1)[-1]
        if file_name:
            indexed.add(file_name)
        if file_name and file_name not in template_members:
            violations.append(
                Violation.for_check(
                    definition,
                    f"indexed template {file_name!r} has no file",
                    location=FILE_TEMPLATES_INDEX,
                )
            )
        if "placeholders" not in entry:
            violations.append(
                Violation.for_check(
                    definition,
                    f"template entry {file_name or '?'} documents no placeholders",
                    location=FILE_TEMPLATES_INDEX,
                )
            )
    for unindexed in sorted(template_members - indexed):
        violations.append(
            Violation.for_check(
                definition,
                f"template file {unindexed!r} is not in the index",
                location=unindexed,
            )
        )
    if violations:
        return CheckOutcome.failed(definition, violations)
    return CheckOutcome.passed(definition)


def check_prompt_templates(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-039: prompt-templates.md, if present, follows the structure.

    Args:
        context: The wheel under analysis.
        definition: The committee definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    member = context.agent_metadata_files.get(FILE_PROMPT_TEMPLATES)
    if member is None:
        return CheckOutcome.passed(definition)
    text = context.read_text(member) or ""
    if re.search(r"^#{1,6}\s+\S", text, re.MULTILINE):
        return CheckOutcome.passed(definition)
    return _single_violation(
        definition,
        context,
        [f"{FILE_PROMPT_TEMPLATES} has no markdown section headings"],
    )
