"""Hallucinated-symbol checker (pre-registration §4, secondary metric).

Every attribute path the agent's code reaches through the target package
is AST-collected and resolved against the real importable surface. A path
that does not resolve is a hallucinated symbol — the metric the invalid
pilot never measured.
"""

from __future__ import annotations

import ast
import importlib

from pydantic import BaseModel, ConfigDict, Field


class SymbolReport(BaseModel):
    """The checker's verdict for one piece of agent code."""

    model_config = ConfigDict(frozen=True)

    referenced: tuple[str, ...] = Field(default=())
    hallucinated: tuple[str, ...] = Field(default=())

    @property
    def hallucination_rate(self) -> float:
        """Share of referenced symbols that do not exist.

        Returns:
            0.0 when nothing was referenced.
        """
        if not self.referenced:
            return 0.0
        return len(self.hallucinated) / len(self.referenced)


class _AttributePathCollector(ast.NodeVisitor):
    """Collect dotted attribute paths rooted at given names."""

    def __init__(self, roots: set[str]) -> None:
        """Track paths that start at any of the root names.

        Args:
            roots: Local names bound to the target package (import names
                and aliases).
        """
        self.roots = roots
        self.paths: set[str] = set()

    def _path_of(self, node: ast.AST) -> list[str] | None:
        """The dotted path of an attribute chain, when rooted in a Name.

        Args:
            node: The (possibly nested) attribute expression.

        Returns:
            Path segments outermost-first, or None for non-name roots.
        """
        parts: list[str] = []
        current = node
        while isinstance(current, ast.Attribute):
            parts.append(current.attr)
            current = current.value
        if isinstance(current, ast.Name):
            parts.append(current.id)
            return list(reversed(parts))
        return None

    def visit_Attribute(self, node: ast.Attribute) -> None:
        """Record the longest chain once; skip its sub-chains.

        Args:
            node: The attribute expression being visited.
        """
        path = self._path_of(node)
        if path and path[0] in self.roots and len(path) > 1:
            self.paths.add(".".join(path))
            return  # do not descend: sub-chains are prefixes of this one
        self.generic_visit(node)


def _import_roots(tree: ast.AST, package: str) -> dict[str, str]:
    """Local names the code binds to the package or its members.

    Args:
        tree: Parsed agent code.
        package: Target top-level package name.

    Returns:
        {local name: dotted origin} — module aliases (``import json as j``
        maps ``j`` to ``json``) and from-import members (``from json
        import dumps`` maps ``dumps`` to ``json.dumps``).
    """
    origins: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for item in node.names:
                if item.name == package or item.name.startswith(f"{package}."):
                    if item.asname:
                        origins[item.asname] = item.name
                    else:
                        # `import json.decoder` binds only `json` locally.
                        origins[item.name.split(".")[0]] = package
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module == package or module.startswith(f"{package}."):
                for item in node.names:
                    if item.name == "*":
                        continue
                    origins[item.asname or item.name] = f"{module}.{item.name}"
    return origins


def _resolves(dotted: str) -> bool:
    """Whether a dotted path resolves against the installed environment.

    The longest importable module prefix is imported, then attributes are
    walked — the same resolution discipline as MIRI-PY-035's probe.

    Args:
        dotted: The full dotted path, package-rooted.

    Returns:
        True when every segment resolves.
    """
    parts = dotted.split(".")
    module = None
    remainder: list[str] = []
    for cut in range(len(parts), 0, -1):
        try:
            module = importlib.import_module(".".join(parts[:cut]))
            remainder = parts[cut:]
            break
        except Exception:
            continue
    if module is None:
        return False
    target = module
    for attribute in remainder:
        try:
            target = getattr(target, attribute)
        except AttributeError:
            return False
    return True


def check_symbols(code: str, package: str) -> SymbolReport:
    """Check the agent's code for hallucinated symbols on one package.

    Args:
        code: The agent-produced Python source.
        package: The target package's top-level import name.

    Returns:
        The referenced and hallucinated dotted paths. Unparsable code
        reports every symbol as unverifiable-free (empty report) — the
        grading suite fails it on execution instead.
    """
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return SymbolReport()
    origins = _import_roots(tree, package)
    collector = _AttributePathCollector(set(origins))
    collector.visit(tree)

    referenced: set[str] = set()
    for path in collector.paths:
        root, _, rest = path.partition(".")
        referenced.add(f"{origins[root]}.{rest}")
    referenced |= set(origins.values()) - {package}

    hallucinated = tuple(sorted(path for path in referenced if not _resolves(path)))
    return SymbolReport(referenced=tuple(sorted(referenced)), hallucinated=hallucinated)
