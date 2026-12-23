"""Each command's error codes in `--describe` cover what its code raises.

describe-v2 lists the codes a command can raise, so an agent learns the
set without a side table. miri's list is a table
(`constants.errors.COMMAND_ERROR_CODES`, plus the shared usage and crash
codes), and a table drifts. This test reads each command's own code for
the `ErrorCode` members it names and fails when the table misses one.

What "a command's own code" is: the module that defines its click
callback, and every module of the same feature it imports, followed
transitively. Shared plumbing in `miri_py.core` is read per function,
because every command imports `core.service` for `ServiceError` and only
three call the function there that raises CONFLICT. So a command gets a
core function's codes when its feature imports that function by name.

The table may list a code the scan doesn't find (a code raised through a
path the scan can't follow is still raised); it may never miss one the
scan finds.
"""

from __future__ import annotations

import ast
import importlib.util
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Final

import pytest

from miri_framework.cli.output import ErrorCode
from miri_py.app.cli import miri
from miri_py.constants.errors import COMMAND_ERROR_CODES, SHARED_ERROR_CODES

pytestmark = pytest.mark.unit

#: The package whose functions are read one at a time.
CORE: Final[str] = "miri_py.core"
#: How deep a feature's package name goes: `miri_py.features.<name>`.
FEATURE_DEPTH: Final[int] = 3
FEATURES: Final[str] = "features"
#: The name the scan looks for in front of a member.
ENUM_NAME: Final[str] = "ErrorCode"


@dataclass(frozen=True)
class Module:
    """One parsed module.

    Attributes:
        tree: Its syntax tree.
        package: The package its relative imports start from.
    """

    tree: ast.Module
    package: str


@cache
def parsed(name: str) -> Module | None:
    """A module's source, parsed, when it is a Python file of this project.

    Args:
        name: The dotted module name.

    Returns:
        The module, or None when the name is not a module with source.
    """
    try:
        spec = importlib.util.find_spec(name)
    except (ModuleNotFoundError, ValueError):
        return None
    if spec is None or spec.origin is None or not spec.origin.endswith(".py"):
        return None
    path = Path(spec.origin)
    package = name if path.name == "__init__.py" else name.rpartition(".")[0]
    return Module(ast.parse(path.read_text(encoding="utf-8")), package)


def members_named(node: ast.AST) -> set[str]:
    """The `ErrorCode` members a piece of code names.

    Args:
        node: The code.

    Returns:
        Each member's name.
    """
    return {
        found.attr
        for found in ast.walk(node)
        if isinstance(found, ast.Attribute)
        and isinstance(found.value, ast.Name)
        and found.value.id == ENUM_NAME
    }


def imported(module: Module) -> Iterator[tuple[str, str]]:
    """What a module imports by `from ... import`, made absolute.

    Args:
        module: The module.

    Yields:
        The source module and each name taken from it.
    """
    for node in ast.walk(module.tree):
        if not isinstance(node, ast.ImportFrom):
            continue
        base = node.module or ""
        if node.level:
            parts = module.package.split(".")
            kept = parts[: len(parts) - node.level + 1]
            base = ".".join([*kept, *([base] if base else [])])
        for alias in node.names:
            yield base, alias.name


def core_function_codes(module: str, name: str) -> set[str]:
    """The members one function or class of `miri_py.core` names.

    Args:
        module: The core module.
        name: The function or class taken from it.

    Returns:
        The members named in its body; empty when it names none.
    """
    source = parsed(module)
    if source is None:
        return set()
    for node in ast.walk(source.tree):
        if isinstance(node, ast.FunctionDef | ast.ClassDef) and node.name == name:
            return members_named(node)
    return set()


def scanned(command: str) -> set[str]:
    """The codes a command's own code names, in published names.

    Args:
        command: The command.

    Returns:
        The standard name of each member found.
    """
    start = miri.commands[command].callback.__module__
    parts = start.split(".")
    feature = ".".join(parts[:FEATURE_DEPTH]) if parts[1] == FEATURES else start
    seen: set[str] = set()
    waiting = [start]
    members: set[str] = set()
    while waiting:
        name = waiting.pop()
        source = parsed(name)
        if name in seen or source is None:
            continue
        seen.add(name)
        members |= members_named(source.tree)
        for base, taken in imported(source):
            if base.startswith(feature):
                waiting.extend([f"{base}.{taken}", base])
            elif base.startswith(CORE):
                members |= core_function_codes(base, taken)
    return {ErrorCode(member).standard_name().value for member in members}


def declared(command: str) -> set[str]:
    """What the table says a command can raise.

    Args:
        command: The command.

    Returns:
        Its own codes and the shared ones.
    """
    return set(SHARED_ERROR_CODES | COMMAND_ERROR_CODES.get(command, frozenset()))


@pytest.mark.parametrize("command", sorted(miri.commands))
def test_the_table_misses_no_code_the_command_raises(command: str) -> None:
    """The scan's codes are a subset of the table's."""
    missing = scanned(command) - declared(command)

    assert not missing, f"{command} raises {sorted(missing)}; add them to the table"


def test_the_table_names_only_commands_that_exist() -> None:
    """A renamed command would otherwise keep a dead row."""
    assert set(COMMAND_ERROR_CODES) <= set(miri.commands)


def test_every_code_is_a_published_name() -> None:
    """The table speaks the wire's names, which are ErrorCode's standard names."""
    published = {code.standard_name().value for code in ErrorCode}
    every = set(SHARED_ERROR_CODES).union(*COMMAND_ERROR_CODES.values())

    assert every <= published, sorted(every - published)


def test_the_scan_sees_what_it_should() -> None:
    """A control: the scan finds a known raise, so an empty result means something.

    build calls core's check_expected_version, which raises CONFLICT; version
    calls nothing that raises.
    """
    assert "CONFLICT" in scanned("build")
    assert "CONFLICT" not in scanned("version")
    assert "CONFIRMATION_REQUIRED" in scanned("score")
