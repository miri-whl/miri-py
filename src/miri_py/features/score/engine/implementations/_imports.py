"""Does an import line resolve against the wheel?

Split out of `tiered.py` when that file crossed the 700-line cap. These
functions are one question asked of one import statement, and
`MIRI-PY-007` T1 is their only caller.

Two resolution rules were wrong before this moved:

- `from package.sub import name` binds `name` when it is a *module*
  beside `sub`, whether or not `sub/__init__.py` mentions it. A client
  generated one module per endpoint is built entirely this way.
- A name bound inside a top-level `try:`, `if:` or `with:` is a module
  attribute, because those blocks run at import time. Function and
  class bodies do not bind into the module and are not walked.
"""

from __future__ import annotations

import ast
from typing import Final

from .....core.example_imports import STDLIB_MODULES
from ..context import WheelContext

#: `from x import *`. Not a name to resolve.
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


def _is_submodule(context: WheelContext, module: str, name: str) -> bool:
    """Whether `name` is a submodule of `module` in this wheel.

    `from package.sub import thing` binds `thing` when it is a module
    beside `sub`, and `sub/__init__.py` need not mention it. Resolving
    only names defined in `__init__.py` reported every such import as
    unresolved, which is the whole surface of an openapi-python-client
    package, one module per endpoint.

    Args:
        context: The wheel under analysis.
        module: The dotted package the import names.
        name: The imported name.

    Returns:
        True when a module or package of that name sits inside it.
    """
    return _module_member(context, f"{module}.{name}") is not None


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
    _collect_bindings(tree.body, names)
    return names


def _bind_target(target: ast.expr, names: set[str]) -> None:
    """Every name one assignment target binds.

    A target is not always a `Name`. `a, b = ...`, `[f, g] = ...`,
    `a, *rest = ...` and `(c, d), e = ...` all bind through nesting,
    and reading only `ast.Name` saw none of them: a module that unpacks
    a re-export had the name reported as undefined by MIRI-PY-014's T1
    clause (miri-py #45, where three of these forms were reported and
    nine were missing).

    An attribute or subscript target binds nothing new into the module
    namespace, so it is skipped rather than guessed at.

    Args:
        target: The assignment target.
        names: The set to add bound names to, modified in place.
    """
    if isinstance(target, ast.Name):
        names.add(target.id)
    elif isinstance(target, ast.Tuple | ast.List):
        for element in target.elts:
            _bind_target(element, names)
    elif isinstance(target, ast.Starred):
        _bind_target(target.value, names)


def _names_bound_by(node: ast.stmt) -> list[str]:
    """The names a statement binds by spelling them, without a target.

    `except E as name` binds `name` for the block's duration. It is
    unbound again at the end of the handler, so a re-export has to be
    assigned onward inside it; the walk over the handler's body catches
    that, and this catches the handler's own name.

    Args:
        node: The statement.

    Returns:
        A definition's name, an import's names or the handlers' names.
    """
    match node:
        case ast.FunctionDef() | ast.AsyncFunctionDef() | ast.ClassDef():
            return [node.name]
        case ast.Import() | ast.ImportFrom():
            return [alias.asname or alias.name.split(".")[0] for alias in node.names]
        case ast.Try() | ast.TryStar():
            return [handler.name for handler in node.handlers if handler.name]
        case _:
            return []


def _targets_of(node: ast.stmt) -> list[ast.expr]:
    """The assignment targets a statement binds.

    Args:
        node: The statement.

    Returns:
        The targets of an assignment, a `for` or a `with ... as`.
    """
    match node:
        case ast.Assign():
            return node.targets
        case ast.AnnAssign() | ast.AugAssign() | ast.For() | ast.AsyncFor():
            return [node.target]
        case ast.With() | ast.AsyncWith():
            return [
                item.optional_vars
                for item in node.items
                if item.optional_vars is not None
            ]
        case _:
            return []


def _import_time_blocks(node: ast.stmt) -> list[list[ast.stmt]]:
    """The blocks inside a statement that run when the module is imported.

    `try`, `if`, `with` and loop bodies run at import time and bind into
    the module namespace. Function and class bodies are left out: those
    names belong to their own scope, and treating them as module-level
    would accept imports that fail at runtime.

    Args:
        node: The statement.

    Returns:
        Each block's statements.
    """
    match node:
        case ast.Try() | ast.TryStar():
            handlers = [handler.body for handler in node.handlers]
            return [node.body, node.orelse, node.finalbody, *handlers]
        case ast.If() | ast.For() | ast.AsyncFor() | ast.While():
            return [node.body, node.orelse]
        case ast.With() | ast.AsyncWith():
            return [node.body]
        case _:
            return []


def _collect_bindings(body: list[ast.stmt], names: set[str]) -> None:
    """Names a block binds at module level, recursing into blocks.

    Only `tree.body` was walked, so a name bound inside a top-level
    `try:` was invisible. That is the ordinary way to make an optional
    dependency or a compatibility shim re-exportable, and the check
    called a working re-export a MUST violation.

    Args:
        body: Statements to walk.
        names: The set to add bound names to, modified in place.
    """
    for node in body:
        names.update(_names_bound_by(node))
        for target in _targets_of(node):
            _bind_target(target, names)
        for block in _import_time_blocks(node):
            _collect_bindings(block, names)
        for walrus in ast.walk(node):
            # `:=` binds in the ENCLOSING scope, which at module level
            # is the module. It can appear in any expression, so it is
            # swept rather than enumerated per statement kind.
            if isinstance(walrus, ast.NamedExpr):
                _bind_target(walrus.target, names)


def _unaccounted_root(context: WheelContext, root: str) -> bool:
    """Whether a top-level import name nothing in the wheel explains.

    MIRI-PY-014's T1 clause asks that every import resolve "against the
    wheel's own package OR its Requires-Dist". Only the first half was
    done: anything that was not the package was accepted, under a
    comment claiming a stdlib and dependency lookup that did not
    happen. `from patitur import EnhancedClient`, naming a package that
    exists nowhere and is declared nowhere, passed (miri-py #25).

    Decided from the artifact alone, like MIRI-PY-015's third clause,
    and the two share this function so they cannot drift. A dependency
    whose import name differs from its distribution name — `yaml` from
    `PyYAML` — is accounted for by an AGENT_EXAMPLES `dependencies`
    entry, which is the mapping the producer states and no linter can
    derive.

    Args:
        context: The wheel under analysis.
        root: The import's top-level name.

    Returns:
        True when the wheel neither ships it, requires it, nor declares
        it, and the standard library does not provide it.
    """
    from ._example_deps import (
        _normalized,
        declared_dependencies,
        declared_distributions,
    )

    if root in STDLIB_MODULES or root == context.package_import_name:
        return False
    if root in context.import_name_candidates:
        return False
    if _normalized(root) in declared_distributions(context):
        return False
    return not any(root in needed for needed in declared_dependencies(context).values())


def _undeclared_problem(context: WheelContext, root: str, claim: str) -> list[str]:
    """Why an import from outside the package is untrue, if it is.

    Args:
        context: The wheel under analysis.
        root: The import's top-level name.
        claim: What the line says, as the message opens.

    Returns:
        One problem when nothing accounts for the root, else none.
    """
    if not _unaccounted_root(context, root):
        return []
    return [
        f"{claim} {root!r}, which the wheel neither ships nor declares in Requires-Dist"
    ]


def _from_import_problems(
    context: WheelContext, node: ast.ImportFrom, claim: str
) -> list[str]:
    """Why one `from module import name` is untrue of the wheel, if it is.

    Args:
        context: The wheel under analysis.
        node: The parsed statement.
        claim: The document and the line, as each message opens.

    Returns:
        Problems; empty when the module and every name resolve.
    """
    module = node.module or ""
    root = module.split(".")[0]
    outside = root != context.package_import_name
    if outside and node.level:
        # A relative import names this package by construction, and
        # `node.module` is None for `from .. import x`, so the root is
        # the empty string. Reporting it said the wheel does not declare
        # "", which an existing test caught immediately.
        return []
    if outside:
        return _undeclared_problem(context, root, f"{claim} imports from")
    member = _module_member(context, module)
    if member is None:
        return [f"{claim} names module {module!r} absent from the wheel"]
    defined = _defined_names(context, member)
    return [
        f"{claim} imports {alias.name!r}, not defined in {module}"
        for alias in node.names
        if alias.name != STAR_IMPORT
        and alias.name not in defined
        and not _is_submodule(context, module, alias.name)
    ]


def _module_problems(context: WheelContext, module: str, claim: str) -> list[str]:
    """Why one name in an `import module` is untrue of the wheel, if it is.

    Args:
        context: The wheel under analysis.
        module: The dotted module name.
        claim: The document and the line, as each message opens.

    Returns:
        Problems; empty when the module resolves.
    """
    root = module.split(".")[0]
    if root != context.package_import_name:
        return _undeclared_problem(context, root, f"{claim} imports")
    if _module_member(context, module) is None:
        return [f"{claim} names module {module!r} absent from the wheel"]
    return []


def _import_problems(context: WheelContext, line: str, where: str) -> list[str]:
    """Why one import line is untrue of the wheel, if it is.

    Args:
        context: The wheel under analysis.
        line: The import statement text.
        where: The document naming it, for the message.

    Returns:
        Problems; empty when the line parses and resolves.
    """
    claim = f"{where}: {line!r}"
    try:
        tree = ast.parse(line)
    except SyntaxError:
        return [f"{claim} does not parse as an import"]
    problems: list[str] = []
    for node in tree.body:
        if isinstance(node, ast.ImportFrom):
            problems.extend(_from_import_problems(context, node, claim))
        elif isinstance(node, ast.Import):
            for alias in node.names:
                problems.extend(_module_problems(context, alias.name, claim))
        else:
            problems.append(f"{claim} is not an import statement")
    return problems
