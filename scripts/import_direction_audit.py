#!/usr/bin/env python3
"""The framework never imports the product. Ever.

`miri_framework` is the engine every Python miri-* tool shares; the day
it imports `miri_py` it stops being shareable and starts being
miri-py's private module with a misleading name. The allowed direction
is product -> framework, only. This audit walks every import statement
in the framework package — static, so a conditional or function-scoped
import cannot hide — and fails on any reference to a product package.

Run:
    poetry run python scripts/import_direction_audit.py
"""

from __future__ import annotations

import ast
import pathlib
import sys
from typing import Final

FRAMEWORK: Final[pathlib.Path] = pathlib.Path("miri-framework/src/miri_framework")
FORBIDDEN: Final[frozenset[str]] = frozenset({"miri_py"})


def main() -> int:
    """Fail on any framework import of a product package."""
    violations = []
    for path in sorted(FRAMEWORK.rglob("*.py")):
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            roots = []
            if isinstance(node, ast.Import):
                roots = [alias.name.split(".")[0] for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                roots = [node.module.split(".")[0]]
            for root in roots:
                if root in FORBIDDEN:
                    violations.append((path, node.lineno, root))
    print(
        f"  framework modules scanned: "
        f"{len(list(FRAMEWORK.rglob('*.py')))}; forbidden imports: "
        f"{len(violations)}"
    )
    if violations:
        for path, line, root in violations:
            print(f"    {path}:{line} imports {root}", file=sys.stderr)
        print(
            "\n  The framework imported the product. The allowed direction "
            "is product -> framework only; whatever the framework needed "
            "belongs in the framework, in configuration, or behind the "
            "ArtifactContext protocol.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
