"""The five tiered checks (check-v3): substance priced on the ladder.

MIRI-PY-007/014/015/017/037 keep their existing T0 machinery and gain
the 0.6.0 truth rungs. Every clause here is a pure function of the
wheel (and, where a rung declares it, the previous release): static
AST, member lookups and set joins — the T1 boundary sits at the LIE,
so the rung that fails a generated `from _version.py import X` is the
one this module exists to run.

Lean spots, stated: a non-package import root (stdlib or a declared
dependency) is accepted without environment resolution, and attribute
resolution inside a module is name-level (top-level defs, classes,
assignments and import aliases), not object-level. Both directions
only ever ACCEPT more, never fail a truth that holds.
"""

from __future__ import annotations

import ast
import json
import re
from importlib import resources
from typing import Final

import jsonschema

from miri_framework.engine.findings import CheckOutcome
from miri_framework.engine.models import CheckDefinition, Tier
from miri_py.constants.files import ProjectDirectory

from ..constants import FILE_SDK_MANIFEST
from ..context import WheelContext
from ..doc_blocks import unresolved_surface_names
from ._ladder import Rung, climb
from .discovery import check_embedded_docs
from .examples import check_error_handling_shown, check_quickstart_exists

FIELD_QUICK_REFERENCE: Final[str] = "quick_reference"
FIELD_API_INDEX: Final[str] = "api_index"
FIELD_COMMON_IMPORTS: Final[str] = "common_imports"
FIELD_PRIMARY_CLASSES: Final[str] = "primary_classes"
FIELD_KEY_METHODS: Final[str] = "key_methods"
FIELD_ERROR_HANDLING: Final[str] = "error_handling"
SCHEMA_SDK_MANIFEST: Final[str] = "sdk-manifest-v1.json"

_DOTTED_KEY: Final[re.Pattern[str]] = re.compile(
    r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$"
)
_FENCED_PYTHON: Final[re.Pattern[str]] = re.compile(r"```python\n(.*?)```", re.S)
_PREVIOUS_UNASSESSABLE: Final[str] = "previous release not supplied"
#: A star import names everything; there is nothing to resolve.
STAR_IMPORT: Final[str] = "*"


def _module_member(context: WheelContext, module: str) -> str | None:
    """The wheel member a dotted module resolves to.

    Args:
        context: The wheel under analysis.
        module: A dotted module path.

    Returns:
        The member name, or None when the wheel does not carry it.
    """
    base = module.replace(".", "/")
    names = set(context.names)
    for candidate in (f"{base}.py", f"{base}/__init__.py"):
        if candidate in names:
            return candidate
    return None


def _defined_names(context: WheelContext, member: str) -> set[str]:
    """Top-level names a module defines or re-exports.

    Args:
        context: The wheel under analysis.
        member: The module member to parse.

    Returns:
        Definition, class, assignment-target and import-alias names;
        empty when the member does not parse.
    """
    source = context.read_text(member) or ""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return set()
    names: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            names.update(
                target.id for target in node.targets if isinstance(target, ast.Name)
            )
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
        elif isinstance(node, ast.Import | ast.ImportFrom):
            for alias in node.names:
                names.add(alias.asname or alias.name.split(".")[0])
    return names


def _import_problems(context: WheelContext, line: str, where: str) -> list[str]:
    """Why one import line is untrue of the wheel, if it is.

    Args:
        context: The wheel under analysis.
        line: The import statement text.
        where: The document naming it, for the message.

    Returns:
        Problems; empty when the line parses and resolves.
    """
    try:
        tree = ast.parse(line)
    except SyntaxError:
        return [f"{where}: {line!r} does not parse as an import"]
    package = context.package_import_name
    problems: list[str] = []
    for node in tree.body:
        if isinstance(node, ast.ImportFrom):
            module = node.module or ""
            root = module.split(".")[0]
            if root != package:
                continue  # stdlib / declared dependency: accepted (lean)
            member = _module_member(context, module)
            if member is None:
                problems.append(
                    f"{where}: {line!r} names module {module!r} absent from the wheel"
                )
                continue
            defined = _defined_names(context, member)
            problems.extend(
                f"{where}: {line!r} imports {alias.name!r}, " f"not defined in {module}"
                for alias in node.names
                if alias.name != STAR_IMPORT and alias.name not in defined
            )
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] != package:
                    continue
                if _module_member(context, alias.name) is None:
                    problems.append(
                        f"{where}: {line!r} names module "
                        f"{alias.name!r} absent from the wheel"
                    )
        else:
            problems.append(f"{where}: {line!r} is not an import statement")
    return problems


def check_manifest_tiered(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-007: the manifest exists (T0) and is TRUE (T1).

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The graded outcome.
    """
    document, parse_error = context.agent_metadata_json(FILE_SDK_MANIFEST)

    def exists() -> Rung:
        if parse_error is not None:
            return Rung(problems=(f"{FILE_SDK_MANIFEST}: {parse_error}",))
        if not isinstance(document, dict):
            return Rung(problems=(f"no {FILE_SDK_MANIFEST} in agent-metadata/",))
        schema = json.loads(
            (
                resources.files("miri_py")
                / ProjectDirectory.SCHEMAS
                / SCHEMA_SDK_MANIFEST
            ).read_text()
        )
        errors = sorted(
            jsonschema.Draft7Validator(schema).iter_errors(document), key=str
        )
        if errors:
            # One problem PER schema error - the violation unit the
            # definition declares, matching the declarative operator
            # this rung replaced.
            return Rung(
                problems=tuple(
                    f"{FILE_SDK_MANIFEST}: {error.message}" for error in errors
                )
            )
        return Rung.held()

    def true() -> Rung:
        assert isinstance(document, dict)
        reference = document.get(FIELD_QUICK_REFERENCE) or {}
        index = document.get(FIELD_API_INDEX) or {}
        problems: list[str] = []
        for line in reference.get(FIELD_COMMON_IMPORTS, []):
            problems.extend(_import_problems(context, str(line), FIELD_COMMON_IMPORTS))
        problems.extend(
            f"api_index key {key!r} is not a dotted path"
            for key in index
            if not _DOTTED_KEY.fullmatch(str(key))
        )
        problems.extend(
            f"{field} entry {name!r} names no api_index key"
            for field in (FIELD_PRIMARY_CLASSES, FIELD_KEY_METHODS)
            for name in reference.get(field, [])
            if name not in index
        )
        return Rung(problems=tuple(problems)) if problems else Rung.held()

    return climb(
        context.wheel_path.name, definition, [(Tier.T0, exists), (Tier.T1, true)]
    )


def _example_import_problems(context: WheelContext) -> list[str]:
    """Package-rooted imports across shipped examples that do not resolve.

    Args:
        context: The wheel under analysis.

    Returns:
        Problems; empty when every package-rooted import holds.
    """
    problems: list[str] = []
    for member in context.discoverable_example_files:
        source = context.read_text(member) or ""
        try:
            tree = ast.parse(source)
        except SyntaxError:
            problems.append(f"{member}: does not parse")
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Import | ast.ImportFrom):
                problems.extend(_import_problems(context, ast.unparse(node), member))
    return problems


def _package_aliases(tree: ast.AST, package: str) -> set[str]:
    """Every local name bound to the wheel's own package in one module.

    Args:
        tree: The parsed example.
        package: The wheel's import package name.

    Returns:
        The names an attribute access on the package could be spelled
        through — the package itself and any alias it was imported as.
    """
    aliases: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Import):
            continue
        for alias in node.names:
            root = alias.name.split(".")[0]
            if root == package:
                aliases.add(alias.asname or root)
    return aliases


def _example_attribute_problems(context: WheelContext) -> list[str]:
    """Attributes taken on the package that no api_index key names.

    The T1 clause is two halves — imports resolve, AND "every attribute
    path it takes on the package names a key in sdk-manifest.json
    api_index". Only the first half was implemented, so an example
    calling a symbol the package does not publish compiled, imported
    and passed: the standard's `example-lies` arm calls
    `greetlib.shout()`, which appears in no api_index of any release.

    That arm is the one the tier model was introduced for. The MUST
    boundary sits at the lie rather than at thinness, and until this
    existed the boundary was a sentence in a schema.

    Args:
        context: The wheel under analysis.

    Returns:
        Problems; empty when every attribute on the package resolves.
    """
    document, _error = context.agent_metadata_json(FILE_SDK_MANIFEST)
    if not isinstance(document, dict):
        return []
    api_index = document.get(FIELD_API_INDEX)
    if not isinstance(api_index, dict) or not api_index:
        # Nothing to resolve against. An empty or absent index is
        # MIRI-PY-007's finding, not this one's.
        return []

    package = context.package_import_name or ""
    if not package:
        return []

    problems: list[str] = []
    for member in context.discoverable_example_files:
        source = context.read_text(member) or ""
        try:
            tree = ast.parse(source)
        except SyntaxError:
            continue  # T0 already reported this
        aliases = _package_aliases(tree, package)
        if not aliases:
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.Attribute):
                continue
            value = node.value
            if not isinstance(value, ast.Name) or value.id not in aliases:
                continue
            # `__version__`, `__all__` and any `_private` are module
            # attributes no api_index documents: the index describes a
            # published surface, and flagging a dunder as an absent
            # symbol reports a lie where none was told. The arm this
            # clause exists for calls a plain public name.
            if node.attr.startswith("_"):
                continue
            if node.attr not in api_index:
                problems.append(
                    f"{member}: {value.id}.{node.attr} names no api_index entry"
                )
    return problems


def check_quickstart_tiered(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-014: quickstart exists (T0), resolves (T1), joins (T3).

    T3 carries the withdrawn MIRI-PY-016's both-ways join, per the
    0.6.0 redistribution.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The graded outcome.
    """
    from .examples import check_example_index_coherent

    def exists() -> Rung:
        outcome = check_quickstart_exists(context, definition)
        if outcome.violations:
            return Rung(problems=tuple(v.message for v in outcome.violations))
        return Rung.held()

    def true() -> Rung:
        problems = _example_import_problems(context)
        problems += _example_attribute_problems(context)
        return Rung(problems=tuple(problems)) if problems else Rung.held()

    def current() -> Rung:
        outcome = check_example_index_coherent(context, definition)
        if outcome.violations:
            return Rung(problems=tuple(v.message for v in outcome.violations))
        return Rung.held()

    return climb(
        context.wheel_path.name,
        definition,
        [(Tier.T0, exists), (Tier.T1, true), (Tier.T3, current)],
    )


def check_examples_tiered(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-015: examples compile (T0), execute (T1), stay current (T3).

    The runner only schedules this check when execution is enabled, so
    T1 reuses the existing child-process machinery unconditionally; T3
    needs the previous release and is unassessable without it — weight
    capped, never forfeited, since the obligation tier was assessed.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The graded outcome.
    """
    from .execution import check_examples_runnable

    def exists() -> Rung:
        problems = [
            f"{member}: does not compile"
            for member in context.discoverable_example_files
            if _compile_fails(context, member)
        ]
        if not context.discoverable_example_files:
            problems.append("no examples to execute")
        return Rung(problems=tuple(problems)) if problems else Rung.held()

    population: list[int | None] = [None]

    def true() -> Rung:
        outcome = check_examples_runnable(context, definition)
        population[0] = outcome.population
        if outcome.violations:
            return Rung(problems=tuple(v.message for v in outcome.violations))
        return Rung.held()

    def current() -> Rung:
        previous = context.previous_wheel
        if previous is None:
            return Rung(unassessable=_PREVIOUS_UNASSESSABLE)
        removed = _removed_surface(previous, context)
        problems: list[str] = []
        for member in context.discoverable_example_files:
            source = context.read_text(member) or ""
            used = set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", source))
            problems.extend(
                f"{member}: uses {name!r}, removed since the previous release"
                for name in sorted(removed & used)
            )
        return Rung(problems=tuple(problems)) if problems else Rung.held()

    outcome = climb(
        context.wheel_path.name,
        definition,
        [(Tier.T0, exists), (Tier.T1, true), (Tier.T3, current)],
    )
    if population[0] is not None:
        outcome = outcome.model_copy(update={"population": population[0]})
    return outcome


def _compile_fails(context: WheelContext, member: str) -> bool:
    """Whether one example fails to byte-compile.

    Args:
        context: The wheel under analysis.
        member: The example member.

    Returns:
        True when compilation raises.
    """
    try:
        compile(context.read_text(member) or "", member, "exec")
    except SyntaxError:
        return True
    return False


def _removed_surface(previous: WheelContext, current: WheelContext) -> set[str]:
    """Top-level api_index keys the previous release had and this lacks.

    Args:
        previous: The prior release's context.
        current: The wheel under analysis.

    Returns:
        The removed key set, empty when either manifest is unreadable.
    """

    def surface(context: WheelContext) -> set[str]:
        document, _ = context.agent_metadata_json(FILE_SDK_MANIFEST)
        if not isinstance(document, dict):
            return set()
        return {str(key).split(".")[0] for key in (document.get(FIELD_API_INDEX) or {})}

    return surface(previous) - surface(current)


def check_error_handling_tiered(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-017: error handling shown (T0) and attributed truly (T1).

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The graded outcome.
    """

    def exists() -> Rung:
        outcome = check_error_handling_shown(context, definition)
        if outcome.violations:
            return Rung(problems=tuple(v.message for v in outcome.violations))
        return Rung.held()

    def true() -> Rung:
        document, _ = context.agent_metadata_json(FILE_SDK_MANIFEST)
        declared: set[str] = set()
        if isinstance(document, dict):
            declared = set(document.get(FIELD_API_INDEX) or {})
            declared |= set(document.get(FIELD_ERROR_HANDLING) or {})
        problems: list[str] = []
        for member in context.discoverable_example_files:
            source = context.read_text(member) or ""
            try:
                tree = ast.parse(source)
            except SyntaxError:
                continue
            package_names = _package_imported_names(tree, context.package_import_name)
            for node in ast.walk(tree):
                if isinstance(node, ast.ExceptHandler) and isinstance(
                    node.type, ast.Name
                ):
                    caught = node.type.id
                    if caught in package_names and caught not in declared:
                        problems.append(
                            f"{member}: catches {caught!r}, attributed to the "
                            "package but declared nowhere in its manifest"
                        )
        return Rung(problems=tuple(problems)) if problems else Rung.held()

    return climb(
        context.wheel_path.name, definition, [(Tier.T0, exists), (Tier.T1, true)]
    )


def _package_imported_names(tree: ast.AST, package: str) -> set[str]:
    """Names an example imports FROM the package.

    Args:
        tree: The example's parsed AST.
        package: The package import name.

    Returns:
        The package-attributed local names.
    """
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            if node.module.split(".")[0] == package:
                names.update(alias.asname or alias.name for alias in node.names)
    return names


def check_docs_tiered(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-037: docs exist (T0), are true (T1), and current (T3).

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The graded outcome.
    """
    package = context.package_import_name
    manifest, _ = context.agent_metadata_json(FILE_SDK_MANIFEST)
    declared = (
        manifest.get(FIELD_API_INDEX) if isinstance(manifest, dict) else None
    ) or {}
    surface = frozenset(
        str(key).split(".")[0] for key in declared if not str(key).startswith("_")
    )
    rooted = re.compile(rf"`({re.escape(package)}(?:\.[A-Za-z_][A-Za-z0-9_]*)+)`")
    doc_members = [
        name
        for name in context.names
        if name.endswith(("docs/api_reference.md", "docs/troubleshooting.md"))
    ]

    def exists() -> Rung:
        outcome = check_embedded_docs(context, definition)
        if outcome.violations:
            return Rung(problems=tuple(v.message for v in outcome.violations))
        return Rung.held()

    def true() -> Rung:
        problems: list[str] = []
        for member in doc_members:
            text = context.read_text(member) or ""
            for block in _FENCED_PYTHON.findall(text):
                try:
                    ast.parse(block)
                except SyntaxError as error:
                    problems.append(
                        f"{member}: fenced python block does not parse "
                        f"({error.msg})"
                    )
            # Parsing is not running. A block naming a DECLARED symbol
            # that no block imports is the "teaches importing nothing"
            # failure this check's own remediation warns about, and the
            # manifest proves it: the symbol is real, the block is not
            # runnable. Undeclared locals (`client`, an id variable) are
            # a self-containment measure the substance report carries,
            # not a false claim about the API.
            problems.extend(
                f"{member}: fenced python block {ordinal} uses {name!r}, "
                "a declared api_index symbol no block imports"
                for ordinal, name in unresolved_surface_names(text, surface)
            )
            for reference in sorted(set(rooted.findall(text))):
                problems.extend(_reference_problems(context, member, reference))
        return Rung(problems=tuple(problems)) if problems else Rung.held()

    def current() -> Rung:
        document, _ = context.agent_metadata_json(FILE_SDK_MANIFEST)
        index = (
            set((document or {}).get(FIELD_API_INDEX) or {})
            if isinstance(document, dict)
            else set()
        )
        version = context.declared_version or ""
        stamp = re.compile(rf"{re.escape(package)}" rf"[=<>~ v]*([0-9][0-9A-Za-z.\-]*)")
        problems: list[str] = []
        for member in doc_members:
            text = context.read_text(member) or ""
            for reference in sorted(set(rooted.findall(text))):
                terminal = reference.split(".")[-1]
                if terminal[:1].isupper() and terminal not in index:
                    problems.append(
                        f"{member}: documents {reference!r}, absent from api_index"
                    )
            problems.extend(
                f"{member}: names version {found!r}, wheel is {version}"
                for found in stamp.findall(text)
                if version and found != version
            )
        return Rung(problems=tuple(problems)) if problems else Rung.held()

    return climb(
        context.wheel_path.name,
        definition,
        [(Tier.T0, exists), (Tier.T1, true), (Tier.T3, current)],
    )


def _reference_problems(
    context: WheelContext, member: str, reference: str
) -> list[str]:
    """Why one backticked rooted reference is untrue, if it is.

    Args:
        context: The wheel under analysis.
        member: The doc naming it.
        reference: The dotted reference, package-rooted.

    Returns:
        Problems; empty when some prefix is a wheel module and the
        next segment is defined there (name-level resolution).
    """
    # The whole reference may itself be a module - a submodule is not a
    # "defined name" in its parent's __init__, so this must be tried
    # FIRST or every module reference reads as a dangling attribute.
    if _module_member(context, reference) is not None:
        return []
    parts = reference.split(".")
    for split in range(len(parts) - 1, 0, -1):
        module = ".".join(parts[:split])
        found = _module_member(context, module)
        if found is None:
            continue
        if parts[split] in _defined_names(context, found):
            return []
        return [
            f"{member}: references {reference!r}; {parts[split]!r} is not "
            f"defined in {module}"
        ]
    return [f"{member}: references {reference!r}, which the wheel does not carry"]
