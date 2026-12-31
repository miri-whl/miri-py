"""document.* operators: metadata documents present and schema-valid."""

from __future__ import annotations

import json
from pathlib import Path

import jsonschema

from ..artifact import ArtifactContext
from ..engine.findings import CheckOutcome, Violation
from ..engine.models import CheckDefinition
from ..foreign import as_object
from ..json_types import JsonObject


def _load_schema(schema_path: Path) -> JsonObject:
    """One document schema, parsed.

    Args:
        schema_path: The schema file, resolved by the caller against
            the configured family schemas directory.

    Returns:
        The parsed schema document.
    """
    document = as_object(json.loads(schema_path.read_text()))
    if document is None:
        raise ValueError(f"{schema_path} does not contain a JSON object")
    return document


def schema_valid(
    context: ArtifactContext,
    definition: CheckDefinition,
    *,
    document_name: str,
    schema_path: Path,
    required: bool,
) -> CheckOutcome:
    """Present-and-valid for one metadata document.

    Args:
        context: The artifact under analysis.
        definition: The check being evaluated.
        document_name: The document to look up and validate.
        schema_path: The schema file to validate against.
        required: Whether absence is a failure (vs a pass).

    Returns:
        The outcome, with one violation per schema error when invalid.
    """
    document, parse_error = context.document(document_name)
    if parse_error is not None:
        return CheckOutcome.failed(
            definition,
            [Violation.for_check(definition, parse_error, location=document_name)],
        )
    if document is None:
        if required:
            return CheckOutcome.failed(
                definition,
                [
                    Violation.for_check(
                        definition,
                        f"{document_name} missing",
                        location=document_name,
                    )
                ],
            )
        return CheckOutcome.passed(definition)
    schema = _load_schema(schema_path)
    validator = jsonschema.Draft7Validator(schema)
    violations = [
        Violation.for_check(
            definition,
            error.message,
            location=(
                f"{document_name}:"
                f"{'/'.join(str(part) for part in error.absolute_path)}"
            ),
        )
        for error in validator.iter_errors(document)
    ]
    if violations:
        return CheckOutcome.failed(definition, violations)
    return CheckOutcome.passed(definition)
