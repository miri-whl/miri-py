"""Find references that break silently when a module moves.

Splitting `linter/main.py` surfaced three defects that had been latent for
releases. None was subtle in itself; all three shared one shape:

    a reference resolved against the module's *location or namespace*
    + a failure path that swallows the miss

The built-in rules directory resolved against `__file__`; a miss logged a
warning and returned, leaving a linter with zero rules that still scored
packages and reported success. `LinterReport.model_rebuild()` resolved a
forward reference against whatever module happened to call it. A
function-local relative import carried a depth ruff never checks.

That class does not need a refactor to be dangerous — a refactor is only
what makes it visible. This finds it directly, whether or not the file is
about to move.

Lens A: location- and namespace-fragile references.
Lens B: whether the failure is swallowed — by the enclosing frame, or by
    a caller. The caller case is what the first version of this script
    missed: splitting `core/generator.py` moved two function-local
    imports one package deeper, and neither sat in a `try`. Their caller
    did. Two whole metadata documents stopped being produced, the run
    printed "Failed to generate ...", and every test still passed.
A finding in both lenses is a silent failure and is reported first.
"""

from __future__ import annotations

import ast
import sys
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
TESTS = ROOT / "tests"


class Fragility(StrEnum):
    """Why a reference is sensitive to where its module lives."""

    FILE_RELATIVE = "path resolved against __file__"
    LOCAL_RELATIVE_IMPORT = "relative import inside a function body"
    PARENTS_INDEX = "path walked up by a fixed number of parents"
    FORWARD_REF_REBUILD = "forward references rebuilt in this namespace"
    MODULE_NAME_STRING = "a module path written as a string"


@dataclass(frozen=True)
class Finding:
    """One fragile reference.

    Attributes:
        path: File it appears in.
        line: Line number.
        kind: Which fragility.
        detail: The source line, trimmed.
        swallowed: Whether its enclosing frame discards failures.
        swallow_reason: How the failure is discarded.
    """

    path: Path
    line: int
    kind: Fragility
    detail: str
    swallowed: bool = False
    swallow_reason: str = ""

    def is_silent(self) -> bool:
        """Whether a break here would produce no signal.

        Returns:
            True when the reference is fragile *and* its failure is
            discarded — the combination that hides.
        """
        return self.swallowed

    def rendered(self) -> str:
        """This finding as one line.

        Returns:
            Path, line, kind, and the swallow reason when there is one.
        """
        where = f"{self.path.relative_to(ROOT)}:{self.line}"
        tail = f"  [{self.swallow_reason}]" if self.swallowed else ""
        return f"  {where:<58} {self.kind.value}{tail}\n      {self.detail}"


@dataclass
class Report:
    """Everything found, grouped by whether it can fail silently.

    Attributes:
        findings: Every fragile reference.
    """

    findings: list[Finding] = field(default_factory=list)

    def silent(self) -> list[Finding]:
        """Fragile references whose failure is swallowed.

        Returns:
            The findings that would break with no signal.
        """
        return [f for f in self.findings if f.is_silent()]

    def loud(self) -> list[Finding]:
        """Fragile references that would at least raise.

        Returns:
            The findings that are fragile but not silent.
        """
        return [f for f in self.findings if not f.is_silent()]


def _swallowed_callees(roots: list[Path]) -> set[str]:
    """Functions that are called from inside an exception-swallowing frame.

    A fragile reference does not need a `try` around it to fail silently
    — it only needs one somewhere up the call stack. Matching on bare
    name is deliberately loose: this reports for a human to read, and a
    false positive costs a glance while a false negative costs a
    release.

    Args:
        roots: Directories to scan.

    Returns:
        Names of every function called inside a swallowing handler.
    """
    called: set[str] = set()
    for root in roots:
        for path in root.rglob("*.py"):
            try:
                tree = ast.parse(path.read_text())
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                if not isinstance(node, ast.Try):
                    continue
                broad = any(
                    handler.type is None
                    or (
                        isinstance(handler.type, ast.Name)
                        and handler.type.id == "Exception"
                    )
                    for handler in node.handlers
                )
                if not broad:
                    continue
                for inner in ast.walk(node):
                    if isinstance(inner, ast.Call):
                        func = inner.func
                        if isinstance(func, ast.Attribute):
                            called.add(func.attr)
                        elif isinstance(func, ast.Name):
                            called.add(func.id)
    return called


def _enclosing_function(node: ast.AST, tree: ast.AST) -> str:
    """The function a node sits in.

    Args:
        node: The node to place.
        tree: The module tree it belongs to.

    Returns:
        The function's name, or "" at module level.
    """
    for parent in ast.walk(tree):
        if isinstance(parent, ast.FunctionDef | ast.AsyncFunctionDef):
            if any(inner is node for inner in ast.walk(parent)):
                return parent.name
    return ""


def _swallowing_frame(node: ast.AST, tree: ast.AST) -> tuple[bool, str]:
    """Whether a node sits inside something that discards failures.

    Args:
        node: The node to place.
        tree: The module tree it belongs to.

    Returns:
        Whether the failure is discarded, and how.
    """
    for parent in ast.walk(tree):
        for handler in getattr(parent, "handlers", []):
            if not any(inner is node for inner in ast.walk(parent)):
                continue
            caught = handler.type
            if caught is None:
                return True, "bare except"
            if isinstance(caught, ast.Name) and caught.id == "Exception":
                return True, "except Exception"
        # a miss that logs and returns is as silent as a swallowed raise
        if isinstance(parent, ast.If) and any(
            inner is node for inner in ast.walk(parent)
        ):
            body = parent.body + parent.orelse
            logs = any(
                isinstance(s, ast.Expr)
                and isinstance(s.value, ast.Call)
                and isinstance(s.value.func, ast.Attribute)
                and s.value.func.attr in {"warning", "debug", "info"}
                for s in body
            )
            if logs:
                return True, "miss logs and continues"
    return False, ""


def _scan(path: Path, swallowed: set[str]) -> list[Finding]:
    """Every fragile reference in one module.

    Args:
        path: The module to scan.
        swallowed: Functions whose callers discard exceptions.

    Returns:
        Its findings.
    """
    source = path.read_text()
    tree = ast.parse(source)
    lines = source.splitlines()
    found: list[Finding] = []

    def record(node: ast.AST, kind: Fragility) -> None:
        line = getattr(node, "lineno", 0)
        is_swallowed, reason = _swallowing_frame(node, tree)
        if not is_swallowed:
            owner = _enclosing_function(node, tree)
            if owner and owner in swallowed:
                is_swallowed, reason = True, f"caller of {owner}() swallows"
        found.append(
            Finding(
                path=path,
                line=line,
                kind=kind,
                detail=lines[line - 1].strip() if 0 < line <= len(lines) else "",
                swallowed=is_swallowed,
                swallow_reason=reason,
            )
        )

    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id == "__file__":
            record(node, Fragility.FILE_RELATIVE)
        elif isinstance(node, ast.Subscript) and isinstance(node.value, ast.Attribute):
            if node.value.attr == "parents":
                record(node, Fragility.PARENTS_INDEX)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr in {"model_rebuild", "update_forward_refs"}:
                record(node, Fragility.FORWARD_REF_REBUILD)
            elif node.func.attr == "patch" or (
                isinstance(node.func.value, ast.Name) and node.func.value.id == "mock"
            ):
                for arg in node.args[:1]:
                    if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                        if arg.value.startswith("miri_py."):
                            record(node, Fragility.MODULE_NAME_STRING)

    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        for inner in ast.walk(node):
            if isinstance(inner, ast.ImportFrom) and inner.level:
                record(inner, Fragility.LOCAL_RELATIVE_IMPORT)

    return found


def main() -> int:
    """Scan the tree and print findings, silent ones first.

    Returns:
        Process exit code; 0 always — this reports, it does not gate.
    """
    report = Report()
    roots = [SRC] if "--src-only" in sys.argv else [SRC, TESTS]
    swallowed = _swallowed_callees([SRC, TESTS])
    for root in roots:
        for path in sorted(root.rglob("*.py")):
            report.findings.extend(_scan(path, swallowed))

    silent, loud = report.silent(), report.loud()

    print(f"SILENT — fragile and the failure is discarded  ({len(silent)})")
    print("=" * 78)
    for finding in silent:
        print(finding.rendered())

    print(f"\nLOUD — fragile but it would raise  ({len(loud)})")
    print("=" * 78)
    by_kind: dict[Fragility, int] = {}
    for finding in loud:
        by_kind[finding.kind] = by_kind.get(finding.kind, 0) + 1
    for kind, count in sorted(by_kind.items(), key=lambda kv: -kv[1]):
        print(f"  {count:>4}  {kind.value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
