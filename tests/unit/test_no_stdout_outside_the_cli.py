"""Stdout belongs to the front that owns the process.

Under `--json` stdout carries one JSON document, and under the MCP server
it carries the protocol's messages. A domain module that prints to stdout
corrupts both: the readiness audit (F6) found eleven such prints in the
schema loader, the version stamper and the example extractors. They log
now, and this test keeps it that way.

The service layer goes further and prints nothing at all, to either
stream: what a person should see comes back in its result, and each
front decides where it goes.
"""

import ast
from pathlib import Path
from typing import Final

SOURCE_ROOT: Final[Path] = Path(__file__).resolve().parents[2] / "src" / "miri_py"

# Folders whose stdout is the point. The linter's probes are scripts a
# check runs in a fresh interpreter and reads back as JSON from stdout;
# templates and examples are code written into a user's project.
OWN_STDOUT: Final[tuple[str, ...]] = (
    "cli",
    "features/score/engine/probes",
    "templates",
    "examples",
)
SERVICE: Final[str] = "service"


def _prints(path: Path) -> list[ast.Call]:
    """Every call to the `print` builtin in a source file.

    Args:
        path: A Python source file.

    Returns:
        The calls, in source order.
    """
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    return [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "print"
    ]


def _to_stdout(call: ast.Call) -> bool:
    """Whether a `print` call writes to stdout.

    Args:
        call: A call to `print`.

    Returns:
        True unless the call names a `file=` to write to.
    """
    return not any(keyword.arg == "file" for keyword in call.keywords)


def _relative(path: Path) -> str:
    """A source file's path under the package, with forward slashes.

    Args:
        path: A file under `SOURCE_ROOT`.

    Returns:
        The relative path.
    """
    return path.relative_to(SOURCE_ROOT).as_posix()


def test_no_domain_module_prints_to_stdout() -> None:
    """Outside the folders that own stdout, nothing prints to it."""
    offenders = [
        f"{_relative(path)}:{call.lineno}"
        for path in sorted(SOURCE_ROOT.rglob("*.py"))
        if not _relative(path).startswith(OWN_STDOUT)
        for call in _prints(path)
        if _to_stdout(call)
    ]

    assert not offenders, "print to stdout outside the CLI:\n" + "\n".join(offenders)


def test_the_service_layer_prints_nothing() -> None:
    """A service function returns what a person should see; it never prints."""
    offenders = [
        f"{_relative(path)}:{call.lineno}"
        for path in sorted((SOURCE_ROOT / SERVICE).rglob("*.py"))
        for call in _prints(path)
    ]

    assert not offenders, "print in the service layer:\n" + "\n".join(offenders)
