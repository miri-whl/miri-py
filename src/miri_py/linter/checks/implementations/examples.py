"""Category C checks: embedded examples (MIRI-PY-014, 016, 017)."""

from __future__ import annotations

import json
from typing import Final

from pydantic import JsonValue

from ..constants import EXAMPLES_DIR_NAME, FILE_AGENT_EXAMPLES, FILE_QUICKSTART
from ..context import WheelContext
from ..findings import CheckOutcome, Violation
from ..models import CheckDefinition
from ._shared import _single_violation


def check_quickstart_exists(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-014: examples/quickstart.py is present.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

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


# The keys an index entry may carry its file name under. The index
# format admits all three, so a reader must try each.
EXAMPLE_NAME_KEYS: Final[tuple[str, ...]] = ("file", "path", "filename")


def _indexed_example_names(document: JsonValue) -> list[str]:
    """Example file names listed in an AGENT_EXAMPLES-style index.

    Args:
        document: The parsed index document.

    Returns:
        The file names declared by its entries (file/path/filename keys, or
        bare strings), basenames only.
    """
    declared = document.get("examples") if isinstance(document, dict) else None
    entries = declared if isinstance(declared, list) else []

    return [name for entry in entries if (name := _entry_basename(entry))]


def _entry_basename(entry: JsonValue) -> str:
    """The file an index entry names, without its directories.

    Args:
        entry: One entry of the index's `examples` array — either the
            name itself, or an object carrying it under one of three
            keys.

    Returns:
        The basename, or an empty string when the entry names no file.
    """
    if isinstance(entry, str):
        return entry.rsplit("/", 1)[-1]
    if not isinstance(entry, dict):
        return ""

    for key in EXAMPLE_NAME_KEYS:
        value = entry.get(key)
        if isinstance(value, str):
            return value.rsplit("/", 1)[-1]

    return ""


def check_example_index_coherent(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-016: AGENT_EXAMPLES.json entries ↔ files on disk, both ways.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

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
    per example lacking handling, in the standard's violation unit.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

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
            isinstance(node, _ast.Try | _ast.Raise) for node in _ast.walk(tree)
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
