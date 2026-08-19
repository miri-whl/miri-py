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

import jsonschema
from packaging.version import InvalidVersion, Version

from .constants import (
    CORE_METADATA_MAJOR_PREFIX,
    FIELD_SDK_VERSION,
    FILE_API_GRAPH,
    FILE_EXT_JSON,
    FILE_MIGRATION_GUIDE,
    FILE_SDK_MANIFEST,
    FILE_USAGE_PATTERNS,
    HEADER_METADATA_VERSION,
    HEADER_NAME,
    HEADER_VERSION,
    REQUIRED_DIST_INFO_FILES,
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
