"""Count annotations that say nothing.

`Any` and `object` in an annotation are not type errors — mypy accepts
both without complaint — so driving the mypy count down never touches
them. They need their own measurement, and their own ceiling, or they
accumulate silently while the type checker reports success.

`JsonValue` is not counted. It is a real recursive union of JSON
primitives, so it says what a subprocess result or a written document
actually is; `dict[str, Any]` says only that nobody decided.

Run:
    poetry run python scripts/untyped_audit.py           # report
    poetry run python scripts/untyped_audit.py --ceiling N   # gate
"""

from __future__ import annotations

import argparse
import ast
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRCS = (
    ROOT / "src" / "miri_py",
    ROOT / "miri-framework" / "src" / "miri_framework",
)

# The names that carry no information about a value.
UNTYPED_NAMES = frozenset({"Any", "object"})
# `_miri.py` is the discovery module generate writes into every producer's
# package, from `templates/discovery_module.py.tmpl`; these two copies are
# its output. Its `get_agent_metadata() -> dict[str, Any]` returns JSON
# documents read from disk, the boundary where `Any` is allowed, and a
# finding in a copy is a finding in the template, which has a test of its
# own (tests/unit/core/generation/test_templates.py). So the copies are not
# counted here, as in `bare_generic_audit.py`, `raw_json_dict_audit.py`
# and `house-rules.toml`.
GENERATED = frozenset({"_miri.py"})


@dataclass(frozen=True)
class Site:
    """One annotation that says nothing.

    Attributes:
        path: File it appears in, relative to the source root.
        line: Line number.
        text: The annotation as written.
    """

    path: str
    line: int
    text: str

    def rendered(self) -> str:
        """This site as one line.

        Returns:
            Path, line and the annotation.
        """
        return f"  {self.path}:{self.line}  {self.text}"


@dataclass
class Report:
    """Every site found.

    Attributes:
        sites: The annotations, in discovery order.
    """

    sites: list[Site] = field(default_factory=list)

    def total(self) -> int:
        """How many sites were found.

        Returns:
            The count.
        """
        return len(self.sites)

    def by_file(self) -> Counter[str]:
        """Sites per file.

        Returns:
            A counter keyed by path, most first.
        """
        return Counter(site.path for site in self.sites)


def _annotations(tree: ast.AST) -> list[tuple[int, ast.expr]]:
    """Every annotation in a module, with its line.

    Args:
        tree: The parsed module.

    Returns:
        Line number and annotation expression for each.
    """
    found: list[tuple[int, ast.expr]] = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.AnnAssign)
            or isinstance(node, ast.arg)
            and node.annotation is not None
        ):
            found.append((node.lineno, node.annotation))
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            if node.returns is not None:
                found.append((node.lineno, node.returns))
    return found


def scan(root: Path) -> Report:
    """Find every uninformative annotation under a directory.

    Generated discovery modules are left out (`GENERATED`).

    Args:
        root: Directory to walk.

    Returns:
        The report.
    """
    report = Report()
    for path in sorted(root.rglob("*.py")):
        if path.name in GENERATED:
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (OSError, SyntaxError):
            continue
        for line, annotation in _annotations(tree):
            names = {n.id for n in ast.walk(annotation) if isinstance(n, ast.Name)}
            if names & UNTYPED_NAMES:
                report.sites.append(
                    Site(
                        path=str(path.relative_to(root.parent)),
                        line=line,
                        text=ast.unparse(annotation),
                    )
                )
    return report


def main() -> int:
    """Report the count, or gate on a ceiling.

    Returns:
        Process exit code; non-zero only when a ceiling is exceeded.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--ceiling",
        type=int,
        default=None,
        help="fail when the count exceeds this",
    )
    parser.add_argument("--show", type=int, default=0, help="list this many sites")
    args = parser.parse_args()

    report = Report()
    for src in SRCS:
        partial = scan(src)
        report.sites.extend(partial.sites)
    total = report.total()

    print(f"Any/object in annotations: {total}")
    for path, count in report.by_file().most_common(12):
        print(f"  {count:>3}  {path}")

    if args.show:
        print()
        for site in report.sites[: args.show]:
            print(site.rendered())

    if args.ceiling is None:
        return 0

    if total > args.ceiling:
        print(
            f"\nFAIL: {total} exceeds the ceiling of {args.ceiling}. "
            f"Give the value a real type, or JsonValue where it is genuinely "
            f"a JSON document.",
            file=sys.stderr,
        )
        return 1

    if total < args.ceiling:
        print(f"\nUnder the ceiling ({total} < {args.ceiling}) — lower it.")
    else:
        print(f"\nHolds at {total}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
