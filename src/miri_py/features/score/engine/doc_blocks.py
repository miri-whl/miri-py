"""Do the fenced blocks in a teaching document actually run?

MIRI-PY-037 T1 asked only whether each block parses. A block can parse
perfectly and still be useless: this project shipped one that called
``current()`` without importing it — valid Python, and a crash on the
first line for anyone who copied it. "A reference without runnable code
teaches importing nothing" is the check's own wording, and it could not
detect the case it describes.

The lens here is a pure function of the document bytes: walk each
block's AST, collect what it binds, and report every name it loads that
nothing bound. Blocks accumulate in document order, because that is how
a reader runs them — block two may legitimately use what block one
imported.

Two different defects hide in that set, and only one is a truth
violation:

* A block uses a name from the package's OWN declared surface without
  importing it. The document points at a real symbol and still cannot
  run — ``unresolved_surface_names``. This is what MIRI-PY-037 T1
  verifies, and it is provable from the manifest.
* A block uses an undeclared local the author had in mind — ``client``,
  ``response``, an id variable. Extremely common in reference docs, and
  a real obstacle to copying the block, but not a false claim about the
  API. That is ``unbound_local_names``, a substance-report measure of
  self-containment. Patitur ships 2470 blocks and 1695 such names;
  reporting those as violations would bury every finding that matters.
"""

from __future__ import annotations

import ast
import builtins
import re
from functools import singledispatch
from typing import Final

FENCED_PYTHON: Final[re.Pattern[str]] = re.compile(r"```python\n(.*?)```", re.DOTALL)
#: Names every block may use without binding them itself.
_ALWAYS_BOUND: Final[frozenset[str]] = frozenset(
    set(dir(builtins)) | {"__name__", "__file__", "__doc__", "self", "cls"}
)


@singledispatch
def _names_bound_by(node: ast.AST) -> tuple[str, ...]:
    """The names one node binds, by the kind of node it is.

    Args:
        node: The node.

    Returns:
        The names; empty for a node of a kind that binds nothing.
    """
    return ()


@_names_bound_by.register
def _bound_by_import(node: ast.Import | ast.ImportFrom) -> tuple[str, ...]:
    """The first part of each imported name, or its alias.

    Args:
        node: The node.

    Returns:
        The names.
    """
    return tuple((alias.asname or alias.name).split(".")[0] for alias in node.names)


@_names_bound_by.register
def _bound_by_name(node: ast.Name) -> tuple[str, ...]:
    """The name, where it is assigned or deleted rather than read.

    Args:
        node: The node.

    Returns:
        The names.
    """
    return (node.id,) if isinstance(node.ctx, ast.Store | ast.Del) else ()


@_names_bound_by.register
def _bound_by_function(node: ast.FunctionDef | ast.AsyncFunctionDef) -> tuple[str, ...]:
    """The function's name and every parameter's.

    Args:
        node: The node.

    Returns:
        The names.
    """
    arguments = node.args
    parameters = [
        *arguments.posonlyargs,
        *arguments.args,
        *arguments.kwonlyargs,
        *filter(None, (arguments.vararg, arguments.kwarg)),
    ]
    return (node.name, *(parameter.arg for parameter in parameters))


@_names_bound_by.register
def _bound_by_class(node: ast.ClassDef) -> tuple[str, ...]:
    """The class's name.

    Args:
        node: The node.

    Returns:
        The names.
    """
    return (node.name,)


@_names_bound_by.register
def _bound_by_optional_name(
    node: ast.ExceptHandler | ast.MatchAs | ast.MatchStar,
) -> tuple[str, ...]:
    """The name an `except` or a `case` pattern gives, when it gives one.

    Args:
        node: The node.

    Returns:
        The names.
    """
    # `except E:` binds nothing; only `except E as name:` does.
    return (node.name,) if node.name else ()


@_names_bound_by.register
def _bound_by_declaration(node: ast.Global | ast.Nonlocal) -> tuple[str, ...]:
    """The names a `global` or `nonlocal` statement declares.

    Args:
        node: The node.

    Returns:
        The names.
    """
    return tuple(node.names)


def _bound_names(tree: ast.AST) -> set[str]:
    """Every name a block binds, by any binding form.

    Args:
        tree: The block's parsed AST.

    Returns:
        The bound names — imports, assignments, definitions, loop and
        comprehension targets, except-clause names, parameters, and
        anything a ``global``/``nonlocal`` statement declares.
    """
    return {name for node in ast.walk(tree) for name in _names_bound_by(node)}


def _loaded_names(tree: ast.AST) -> list[str]:
    """Every name a block reads, in source order.

    Args:
        tree: The block's parsed AST.

    Returns:
        The loaded names, duplicates collapsed but order preserved so
        the first offender is reported first.
    """
    seen: list[str] = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Name)
            and isinstance(node.ctx, ast.Load)
            and node.id not in seen
        ):
            seen.append(node.id)
    return seen


def unbound_local_names(text: str) -> list[tuple[int, str]]:
    """Names the document's fenced blocks use without ever binding.

    Blocks accumulate in document order: a later block may use what an
    earlier one imported, which is how a reader works through a page.

    Args:
        text: The markdown document.

    Returns:
        (block ordinal starting at 1, name) per offender, in order.
    """
    carried: set[str] = set(_ALWAYS_BOUND)
    problems: list[tuple[int, str]] = []
    for ordinal, block in enumerate(FENCED_PYTHON.findall(text), start=1):
        try:
            tree = ast.parse(block)
        except SyntaxError:
            continue  # the parse rung already reports this block
        bound = _bound_names(tree)
        problems.extend(
            (ordinal, name)
            for name in _loaded_names(tree)
            if name not in bound and name not in carried
        )
        carried |= bound
    return problems


def unresolved_surface_names(
    text: str, surface: frozenset[str]
) -> list[tuple[int, str]]:
    """Declared API symbols a block uses but no block imports.

    The provable half: the document names a symbol the package itself
    declares, so the reference is real, and the block still cannot run
    because nothing brought it into scope. A reader who copies it gets
    a NameError on a symbol the docs just told them to use.

    Args:
        text: The markdown document.
        surface: The package's declared api_index symbols.

    Returns:
        (block ordinal starting at 1, symbol) per offender.
    """
    return [
        (ordinal, name)
        for ordinal, name in unbound_local_names(text)
        if name in surface
    ]
