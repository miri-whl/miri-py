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

from miri_framework.documents import ShippedQuickReference
from miri_framework.engine.findings import CheckOutcome, SkipReason
from miri_framework.engine.models import CheckDefinition, Tier
from miri_py.constants.files import ProjectDirectory

from ..constants import FILE_SDK_MANIFEST
from ..context import WheelContext
from ..doc_blocks import unresolved_surface_names
from ._imports import (
    _defined_names as _defined_names,
)
from ._imports import (
    _import_problems as _import_problems,
)
from ._imports import (
    _module_member as _module_member,
)
from ._ladder import Problem, Rung, climb
from .discovery import check_embedded_docs
from .examples import check_error_handling_shown, check_quickstart_exists

FIELD_COMMON_IMPORTS: Final[str] = "common_imports"
FIELD_PRIMARY_CLASSES: Final[str] = "primary_classes"
FIELD_KEY_METHODS: Final[str] = "key_methods"
SCHEMA_SDK_MANIFEST: Final[str] = "sdk-manifest-v1.json"

_DOTTED_KEY: Final[re.Pattern[str]] = re.compile(
    r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$"
)
_FENCED_PYTHON: Final[re.Pattern[str]] = re.compile(r"```python\n(.*?)```", re.S)
_PREVIOUS_UNASSESSABLE: Final[str] = "previous release not supplied"
#: A star import names everything; there is nothing to resolve.
STAR_IMPORT: Final[str] = "*"


def _index_names(context: WheelContext) -> list[str]:
    """Every api_index key a wheel's manifest gives.

    Args:
        context: The wheel to read.

    Returns:
        The keys; empty when the manifest or its index is absent or isn't
        an object.
    """
    manifest = context.shipped.manifest
    return [] if manifest is None else manifest.index_names()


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
    _document, parse_error = context.agent_metadata_json(FILE_SDK_MANIFEST)

    def exists() -> Rung:
        if parse_error is not None:
            return Rung(problems=(f"{FILE_SDK_MANIFEST}: {parse_error}",))
        manifest = context.shipped.manifest
        if manifest is None:
            return Rung(problems=(f"no {FILE_SDK_MANIFEST} in agent-metadata/",))
        schema = json.loads(
            (
                resources.files("miri_py")
                / ProjectDirectory.SCHEMAS
                / SCHEMA_SDK_MANIFEST
            ).read_text()
        )
        errors = sorted(
            jsonschema.Draft7Validator(schema).iter_errors(manifest.as_written()),
            key=str,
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
        manifest = context.shipped.manifest
        assert manifest is not None
        reference = manifest.quick_reference or ShippedQuickReference()
        index = manifest.index_names()
        problems: list[str] = []
        for line in reference.common_imports:
            problems.extend(_import_problems(context, line, FIELD_COMMON_IMPORTS))
        problems.extend(
            f"api_index key {key!r} is not a dotted path"
            for key in index
            if not _DOTTED_KEY.fullmatch(key)
        )
        named = (
            (FIELD_PRIMARY_CLASSES, reference.primary_classes),
            (FIELD_KEY_METHODS, reference.key_methods),
        )
        problems.extend(
            f"{field} entry {name!r} names no api_index key"
            for field, names in named
            for name in names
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


def _undeclared_attributes(
    tree: ast.AST, member: str, package: str, api_index: set[str]
) -> list[str]:
    """Attributes one example takes on the package that no key names.

    Args:
        tree: The parsed example.
        member: The example's path in the wheel.
        package: The wheel's import package name.
        api_index: Every api_index key.

    Returns:
        Problems; empty when every attribute on the package resolves.
    """
    aliases = _package_aliases(tree, package)
    problems: list[str] = []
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
        if node.attr.startswith("_") or node.attr in api_index:
            continue
        problems.append(f"{member}: {value.id}.{node.attr} names no api_index entry")
    return problems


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
    api_index = set(_index_names(context))
    if not api_index:
        # Nothing to resolve against. An empty or absent index is
        # MIRI-PY-007's finding, not this one's.
        return []

    package = context.package_import_name or ""
    if not package:
        return []

    problems: list[str] = []
    for member in context.discoverable_example_files:
        try:
            tree = ast.parse(context.read_text(member) or "")
        except SyntaxError:
            continue  # T0 already reported this
        problems.extend(_undeclared_attributes(tree, member, package, api_index))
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
    from ._example_deps import undeclared_imports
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
        # The probe can come back saying it could not run at all —
        # a declared dependency this linter never installed (#42).
        # That is not a defect in the examples, so the rung is
        # unassessable rather than failing, and T1 is the obligation
        # tier so the check forfeits with the probe's own blocker.
        if outcome.skip_reason is SkipReason.NOT_IMPLEMENTED:
            return Rung.unimplemented(outcome.blocker)
        # T1 is "exits zero in a clean virtual environment holding only
        # the built wheel and its declared dependencies". Running the
        # example tests the first half; this tests the second, and it
        # is the half an execution that happens to find the module
        # already installed cannot test at all. 0.8.0's third clause,
        # unimplementable before it because `dependencies` had no
        # schema and no producer emitted it (miri-py #25).
        # Each violation already knows which example it came from, so
        # the location travels with it instead of being replaced by the
        # wheel's name further down the ladder (miri-py #46).
        problems: list[str | Problem] = [
            Problem(message=v.message, location=v.location or "")
            for v in outcome.violations
        ]
        # One violation per EXAMPLE, which is the check's own violation
        # unit ("each example that fails to compile or execute"). An
        # example that both fails to run and imports something nothing
        # accounts for is one defective example, and reporting it twice
        # would price it as two.
        reported = {v.location for v in outcome.violations}
        problems.extend(
            f"{member}: {message}"
            for member, message in sorted(undeclared_imports(context).items())
            if member not in reported
        )
        # The probe counted how many examples it actually ran; T1
        # is the rung that says so. Without it a pass reads the
        # same at 3 of 74 as at 74 of 74 (miri-py #50).
        return (
            Rung(problems=tuple(problems))
            if problems
            else Rung.held(evidence=outcome.evidence)
        )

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
        outcome = outcome.with_population(population[0])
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
        return {key.split(".")[0] for key in _index_names(context)}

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
        manifest = context.shipped.manifest
        declared = set(_index_names(context))
        if manifest is not None:
            declared |= set(manifest.error_handling)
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


def _rooted_references(text: str, package: str) -> list[str]:
    """Every backticked dotted name a doc roots in the package.

    Args:
        text: The document.
        package: The wheel's import package name.

    Returns:
        The names, sorted, each once.
    """
    rooted = re.compile(rf"`({re.escape(package)}(?:\.[A-Za-z_][A-Za-z0-9_]*)+)`")
    return sorted(set(rooted.findall(text)))


def _untrue_doc_problems(
    context: WheelContext, member: str, text: str, surface: frozenset[str]
) -> list[str]:
    """What one doc says that the wheel does not bear out.

    Args:
        context: The wheel under analysis.
        member: The doc's path in the wheel.
        text: The document.
        surface: The top-level names the manifest declares.

    Returns:
        Problems; empty when every block parses and every name resolves.
    """
    problems: list[str] = []
    for block in _FENCED_PYTHON.findall(text):
        try:
            ast.parse(block)
        except SyntaxError as error:
            problems.append(
                f"{member}: fenced python block does not parse ({error.msg})"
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
    for reference in _rooted_references(text, context.package_import_name):
        problems.extend(_reference_problems(context, member, reference))
    return problems


def _outdated_doc_problems(context: WheelContext, member: str, text: str) -> list[str]:
    """What one doc says about another version of the package.

    Args:
        context: The wheel under analysis.
        member: The doc's path in the wheel.
        text: The document.

    Returns:
        Problems; empty when the doc names this version's API and number.
    """
    index = set(_index_names(context))
    package = context.package_import_name
    version = context.declared_version or ""
    stamp = re.compile(rf"{re.escape(package)}" rf"[=<>~ v]*([0-9][0-9A-Za-z.\-]*)")
    problems: list[str] = []
    for reference in _rooted_references(text, package):
        terminal = reference.split(".")[-1]
        if terminal[:1].isupper() and terminal not in index:
            problems.append(f"{member}: documents {reference!r}, absent from api_index")
    problems.extend(
        f"{member}: names version {found!r}, wheel is {version}"
        for found in stamp.findall(text)
        if version and found != version
    )
    return problems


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
    surface = frozenset(
        key.split(".")[0] for key in _index_names(context) if not key.startswith("_")
    )
    docs = {
        name: context.read_text(name) or ""
        for name in context.names
        if name.endswith(("docs/api_reference.md", "docs/troubleshooting.md"))
    }

    def exists() -> Rung:
        outcome = check_embedded_docs(context, definition)
        if outcome.violations:
            return Rung(problems=tuple(v.message for v in outcome.violations))
        return Rung.held()

    def true() -> Rung:
        problems = [
            problem
            for member, text in docs.items()
            for problem in _untrue_doc_problems(context, member, text, surface)
        ]
        return Rung(problems=tuple(problems)) if problems else Rung.held()

    def current() -> Rung:
        problems = [
            problem
            for member, text in docs.items()
            for problem in _outdated_doc_problems(context, member, text)
        ]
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
