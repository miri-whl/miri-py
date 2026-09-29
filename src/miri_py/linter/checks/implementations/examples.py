"""Category C checks: embedded examples (MIRI-PY-014, 016, 017)."""

from __future__ import annotations

import ast
import json
from typing import Final

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    ValidationError,
    field_validator,
)

from ..constants import EXAMPLES_DIR_NAME, FILE_AGENT_EXAMPLES, FILE_QUICKSTART
from ..context import WheelContext
from ..findings import CheckOutcome, Violation
from ..models import CheckDefinition
from ._shared import _single_violation


def check_quickstart_exists(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-014: examples/quickstart.py is present and is a quickstart.

    The check tested presence only, which is two thirds short of what it
    declares. Its third `fires_when` clause reads "quickstart.py exists
    but never imports the package it ships in, or contains no executable
    statements (empty stub)" — so a zero-byte file, a file holding a
    single comment, and a file whose only statement is `pass` all
    satisfied "Quickstart exists". The point of the check is that an
    agent can read one file and see the package used; an empty stub
    shows nothing.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    quickstarts = [
        name
        for name in context.discoverable_example_files
        if name.endswith(f"/{FILE_QUICKSTART}")
    ]
    if not quickstarts:
        # Absent and MISPLACED are different defects with different
        # fixes, and this said "no quickstart in the package" for both.
        # It is literally true either way, and it reads as "you did not
        # write one" — so the fix card told a producer who HAD written
        # one to write another. Name the placement when that is what
        # happened, because the remedy is a move, not a file.
        orphaned = [
            name
            for name in context.example_files
            if name.endswith(f"/{FILE_QUICKSTART}")
        ]
        if orphaned:
            return _single_violation(
                definition,
                context,
                [
                    f"{orphaned[0]} ships but installs outside the import "
                    f"package, where no consumer can reach it — move it to "
                    f"{context.package_import_name}/{EXAMPLES_DIR_NAME}/{FILE_QUICKSTART}"
                ],
            )
        return _single_violation(
            definition,
            context,
            [f"no {EXAMPLES_DIR_NAME}/{FILE_QUICKSTART} in the package"],
        )

    # A dual-package wheel can carry several examples trees; the check
    # judges the SUBJECT package's quickstart, so prefer the one that
    # ships inside it (miri_framework/examples/ sorting ahead of
    # miri_py/examples/ made [0] judge the framework's file against the
    # product's name). Single-package wheels are unchanged: their only
    # quickstart either carries the prefix or is the lone fallback.
    package = context.package_import_name
    preferred = [name for name in quickstarts if package and f"{package}/" in name]
    member = (preferred or quickstarts)[0]
    source = context.read_text(member) or ""
    problems = _quickstart_problems(source, context)
    if problems:
        return _single_violation(definition, context, problems)
    return CheckOutcome.passed(definition)


def _quickstart_problems(source: str, context: WheelContext) -> list[str]:
    """What stops a quickstart from being one.

    Args:
        source: The file's text.
        context: The wheel under analysis, for the package's own name.

    Returns:
        One message per problem, empty when the file is a quickstart.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError as error:
        return [f"{FILE_QUICKSTART} does not parse: {error.msg}"]

    body = [node for node in tree.body if not _is_inert(node)]
    if not body:
        return [f"{FILE_QUICKSTART} contains no executable statements (empty stub)"]

    package = context.package_import_name
    if package and not _imports_package(tree, package):
        return [
            f"{FILE_QUICKSTART} never imports {package!r}, " "the package it ships in"
        ]
    return []


def _is_inert(node: ast.stmt) -> bool:
    """Whether a top-level statement does nothing.

    A module docstring, a bare string, and `pass` are all present in the
    file and absent from what it demonstrates.

    Args:
        node: A top-level statement.

    Returns:
        True when the statement shows nothing.
    """
    if isinstance(node, ast.Pass):
        return True
    return isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)


def _imports_package(tree: ast.Module, package: str) -> bool:
    """Whether a module imports the package it ships in.

    Args:
        tree: The parsed quickstart.
        package: The package's import name.

    Returns:
        True when any import names that package or a module inside it.
    """
    return any(
        _import_names_package(node, package)
        for node in ast.walk(tree)
        if isinstance(node, ast.Import | ast.ImportFrom)
    )


def _import_names_package(node: ast.Import | ast.ImportFrom, package: str) -> bool:
    """Whether one import statement names the package or something in it.

    Split out because the walk that called it branched four levels deep
    on the node type and then on each form's own fields — two questions
    in one loop. The walk asks "is this about the package"; this answers
    it for a single statement.

    Args:
        node: One import statement.
        package: The package's import name.

    Returns:
        True when the statement names the package or a module inside it.
    """
    if isinstance(node, ast.Import):
        return any(_same_package(alias.name, package) for alias in node.names)
    # A relative import inside the package resolves to it, whatever it
    # names — `from . import x` has no module at all.
    if node.level:
        return True
    return bool(node.module) and _same_package(node.module or "", package)


def _same_package(dotted: str, package: str) -> bool:
    """Whether a dotted import names a package or something inside it.

    Args:
        dotted: The imported name.
        package: The package's import name.

    Returns:
        True for the package itself and for any submodule of it.
    """
    return dotted == package or dotted.startswith(f"{package}.")


# The keys an index entry may carry its file name under. The index
# format admits all three, so a reader must try each.
EXAMPLE_NAME_KEYS: Final[tuple[str, ...]] = ("file", "path", "filename")


class ExampleIndexDocument(BaseModel):
    """A publisher's AGENT_EXAMPLES-style index, as MIRI-PY-016 reads it.

    The writer's side of this document is `ExamplesIndex` in
    `core/wheel_enhancer.py`. They are separate on purpose: that one is
    what this project emits and has one entry shape, this one is what
    any publisher may ship and admits three spellings of the file name
    plus a bare string.

    Attributes:
        examples: The declared entries, whatever shape each one is.
    """

    model_config = ConfigDict(frozen=True, extra="allow")

    examples: list[JsonValue] = Field(default_factory=list)

    @field_validator("examples", mode="before")
    @classmethod
    def _absent_unless_a_list(cls, value: JsonValue) -> JsonValue:
        """An `examples` of the wrong type indexes nothing.

        Args:
            value: The raw `examples` value.

        Returns:
            The value, or an empty list when it is not a list — which is
            what the `isinstance(declared, list)` guard decided.
        """
        return value if isinstance(value, list) else []

    @classmethod
    def of(cls, document: JsonValue) -> ExampleIndexDocument:
        """One parsed index, or an empty one.

        Args:
            document: The parsed document, of whatever shape it is.

        Returns:
            The index; a document that is not an object indexes nothing.
        """
        try:
            return cls.model_validate(document)
        except ValidationError:
            return cls()

    def declared_names(self) -> list[str]:
        """The example file names this index declares.

        Returns:
            Basenames only, skipping entries that name no file.
        """
        return [name for entry in self.examples if (name := _entry_basename(entry))]


def _indexed_example_names(document: JsonValue) -> list[str]:
    """Example file names listed in an AGENT_EXAMPLES-style index.

    Args:
        document: The parsed index document.

    Returns:
        The file names declared by its entries (file/path/filename keys, or
        bare strings), basenames only.
    """
    return ExampleIndexDocument.of(document).declared_names()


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
    on_disk = {name.rsplit("/", 1)[-1] for name in context.discoverable_example_files}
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

    if not context.discoverable_example_files:
        return _single_violation(definition, context, ["no examples to inspect"])
    lacking: list[str] = []
    demonstrated = False
    for member in context.discoverable_example_files:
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
        len(context.discoverable_example_files)
        if definition.severity.population_unit is not None
        else None
    )
    return CheckOutcome.failed(definition, violations, population=population)
