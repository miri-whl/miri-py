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


def _collect_bindings(body: list[ast.stmt], names: set[str]) -> None:
    """Names a block binds at module level, recursing into blocks.

    Only `tree.body` was walked, so a name bound inside a top-level
    `try:` was invisible. That is the ordinary way to make an optional
    dependency or a compatibility shim re-exportable, and the check
    called a working re-export a MUST violation.

    `try`, `if` and `with` bodies run at import time and bind into the
    module namespace, so they are walked. Function and class bodies are
    not: those names belong to their own scope, and treating them as
    module-level would accept imports that fail at runtime.

    Args:
        body: Statements to walk.
        names: The set to add bound names to, modified in place.
    """
    for node in body:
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
        elif isinstance(node, ast.Try):
            for block in (node.body, node.orelse, node.finalbody):
                _collect_bindings(block, names)
            for handler in node.handlers:
                _collect_bindings(handler.body, names)
        elif isinstance(node, ast.If):
            _collect_bindings(node.body, names)
            _collect_bindings(node.orelse, names)
        elif isinstance(node, ast.With | ast.AsyncWith):
            _collect_bindings(node.body, names)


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
                if alias.name != STAR_IMPORT
                and alias.name not in defined
                and not _is_submodule(context, module, alias.name)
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
