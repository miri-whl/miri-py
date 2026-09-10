"""Category F static checks: discovery and degradation (MIRI-PY-037…039)."""

from __future__ import annotations

import json
import re

from ..constants import (
    DOC_API_REFERENCE_PREFIX,
    DOC_TROUBLESHOOTING_PREFIX,
    DOCS_DIR_NAME,
    FILE_EXT_PY,
    FILE_PROMPT_TEMPLATES,
    FILE_TEMPLATES_INDEX,
    MARKDOWN_HEADING_PREFIX,
)
from ..context import WheelContext
from ..findings import CheckOutcome, SkipReason, Violation
from ..models import CheckDefinition
from ._shared import _single_violation


def check_embedded_docs(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-037: docs/ holds a real API reference and troubleshooting.

    Two of three clauses were implemented. The third reads "Either file
    is a stub — zero-length or headings with no body content", and it is
    the one that matters: a wheel shipping `docs/api_reference.md`
    containing the single line `# API` satisfied a check whose point is
    that an agent can read the docs. The project's own test fixture was
    exactly that file.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    doc_members = [
        name
        for name in context.names
        if f"/{DOCS_DIR_NAME}/" in name and not name.endswith("/")
    ]
    if not doc_members:
        return _single_violation(
            definition, context, [f"no {DOCS_DIR_NAME}/ directory in the package"]
        )

    problems: list[str] = []
    for label, prefix in (
        ("api_reference", DOC_API_REFERENCE_PREFIX),
        ("troubleshooting", DOC_TROUBLESHOOTING_PREFIX),
    ):
        member = next(
            (
                name
                for name in doc_members
                if name.rsplit("/", 1)[-1].startswith(prefix)
            ),
            None,
        )
        if member is None:
            problems.append(f"docs/ lacks a {label} document")
            continue
        stub = _stub_reason(context.read_text(member) or "")
        if stub:
            problems.append(f"docs/{member.rsplit('/', 1)[-1]} {stub}")

    if problems:
        return _single_violation(definition, context, problems)
    return CheckOutcome.passed(definition)


def _stub_reason(text: str) -> str:
    """Why a documentation file is a stub, if it is.

    Args:
        text: The file's content.

    Returns:
        The reason, or "" when the file has body content.
    """
    if not text.strip():
        return "is zero-length"
    body = [
        line
        for line in text.splitlines()
        if line.strip() and not line.lstrip().startswith(MARKDOWN_HEADING_PREFIX)
    ]
    if not body:
        return "is headings with no body content"
    return ""


def check_templates_coherent(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-038: TEMPLATES.json entries ↔ template files; placeholders documented.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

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
        definition: The standard definition of this check.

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
