"""Count the isinstance calls that test a value with no real type.

An `isinstance` on a value declared `Any` or `JsonValue` is a parse that
nobody wrote down: raw JSON travels as dicts, and each reader re-checks
the shape with `.get()` and `isinstance` instead of reading a model.
mypy accepts it, the `any-in-annotation` house rule skips `JsonValue` and
can't see an inferred `Any`, so it grew to 338 calls without a gate noticing
(docs/project/type-sweep/plan.md).

This asks basedpyright for the declared type of every tested value. It
copies the sources to a temporary folder, wraps each first argument in
`reveal_type(...)`, type-checks the copy, and sorts the calls:

- loose: the value is `Any`, `object` or `JsonValue`, or a union with one;
- ast: every class tested is an `ast` node, which is how a tree is read;
- union: a union of real types, where a method would usually serve;
- single: one real type, narrowed to a subclass.

`--ceiling N` fails when loose calls exceed N, and says to lower the
ceiling when they drop under it. The calls basedpyright finds
unnecessary are gated separately, by `basedpyright` itself at 0.

Run:
    poetry run python scripts/isinstance_audit.py            # report
    poetry run python scripts/isinstance_audit.py --detail   # every call
    poetry run python scripts/isinstance_audit.py --ceiling N
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TREES = (
    Path("src") / "miri_py",
    Path("miri-framework") / "src" / "miri_framework",
)
WRAP_OPEN = b"reveal_type("
WRAP_CLOSE = b")"
AST_PREFIX = "ast."
REVEALED = re.compile(r'^Type of "(?P<expression>.*)" is "(?P<type>.*)"$', re.S)
LOOSE_WORDS = re.compile(r"\b(Any|JsonValue|object)\b")
UNION = "|"
LOOSE = "loose"
AST_NODE = "ast"
OWN_UNION = "union"
SINGLE = "single"
TOP_FILES = 15


@dataclass(frozen=True)
class Call:
    """One isinstance call and the declared type of what it tests.

    Attributes:
        path: The file, relative to the repository.
        line: The line the tested value starts on.
        tested: The class or classes it is tested against, as written.
        expression: The tested value, as basedpyright prints it.
        declared: Its declared type.
    """

    path: str
    line: int
    tested: str
    expression: str
    declared: str

    @property
    def kind(self) -> str:
        """Which of the four groups the call falls in.

        Returns:
            `loose`, `ast`, `union` or `single`.
        """
        if LOOSE_WORDS.search(self.declared):
            return LOOSE
        classes = [part.strip() for part in self.tested.strip("()").split(UNION)]
        if all(part.startswith(AST_PREFIX) for part in classes):
            return AST_NODE
        if UNION in self.declared:
            return OWN_UNION
        return SINGLE


@dataclass(frozen=True)
class Wrapped:
    """An isinstance call whose first argument was wrapped in the copy.

    Attributes:
        path: The file, relative to the repository.
        line: The line the argument starts on.
        column: Its byte offset on that line, to order calls on one line.
        tested: The second argument, as written.
    """

    path: str
    line: int
    column: int
    tested: str


def _wrap(copy: Path, relative: Path) -> list[Wrapped]:
    """Wrap every isinstance's first argument in one copied file.

    Args:
        copy: The root of the temporary copy.
        relative: The file, relative to the repository.

    Returns:
        The calls wrapped, in source order.
    """
    target = copy / relative
    source = target.read_bytes()
    tree = ast.parse(source)
    calls: list[Wrapped] = []
    inserts: list[tuple[int, int, bytes]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
            continue
        if node.func.id != "isinstance" or len(node.args) != 2:
            continue
        value, tested = node.args
        if value.end_lineno is None or value.end_col_offset is None:
            continue
        calls.append(
            Wrapped(str(relative), value.lineno, value.col_offset, ast.unparse(tested))
        )
        inserts.append((value.lineno, value.col_offset, WRAP_OPEN))
        inserts.append((value.end_lineno, value.end_col_offset, WRAP_CLOSE))
    if not inserts:
        return []
    lines = source.splitlines(keepends=True)
    for line, column, text in sorted(inserts, reverse=True):
        row = lines[line - 1]
        lines[line - 1] = row[:column] + text + row[column:]
    target.write_bytes(b"".join(lines))
    return sorted(calls, key=lambda call: (call.line, call.column))


def _reveal(copy: Path) -> dict[tuple[str, int], list[tuple[int, str, str]]]:
    """Type-check the copy and collect what each reveal_type printed.

    Args:
        copy: The root of the temporary copy.

    Returns:
        By file and line, each revealed column, expression and type.
    """
    config = {
        "include": [str(tree) for tree in TREES],
        "extraPaths": ["src", str(Path("miri-framework") / "src")],
        "pythonVersion": "3.11",
        "typeCheckingMode": "off",
    }
    (copy / "pyrightconfig.json").write_text(json.dumps(config))
    ran = subprocess.run(  # noqa: S603 - our own interpreter, fixed arguments
        [
            sys.executable,
            "-m",
            "basedpyright",
            "--project",
            str(copy),
            "--pythonpath",
            sys.executable,
            "--outputjson",
        ],
        capture_output=True,
        text=True,
        cwd=copy,
        check=False,
    )
    report = json.loads(ran.stdout)
    found: dict[tuple[str, int], list[tuple[int, str, str]]] = {}
    for diagnostic in report["generalDiagnostics"]:
        match = REVEALED.match(diagnostic["message"])
        if match is None:
            continue
        start = diagnostic["range"]["start"]
        relative = str(Path(diagnostic["file"]).resolve().relative_to(copy.resolve()))
        key = (relative, start["line"] + 1)
        found.setdefault(key, []).append(
            (start["character"], match["expression"], match["type"])
        )
    return found


def collect() -> list[Call]:
    """Every isinstance call in the two source trees, with its declared type.

    Returns:
        The calls, by file and line.

    Raises:
        SystemExit: When basedpyright revealed a different number of types
            than there are calls, so the pairing can't be trusted.
    """
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder)
        for tree in TREES:
            shutil.copytree(ROOT / tree, copy / tree)
        wrapped = [
            call
            for tree in TREES
            for path in sorted((copy / tree).rglob("*.py"))
            for call in _wrap(copy, path.relative_to(copy))
        ]
        revealed = _reveal(copy)
    calls: list[Call] = []
    by_line: dict[tuple[str, int], list[Wrapped]] = {}
    for call in wrapped:
        by_line.setdefault((call.path, call.line), []).append(call)
    for key, group in by_line.items():
        types = sorted(revealed.get(key, []))
        if len(types) != len(group):
            raise SystemExit(
                f"{key[0]}:{key[1]}: {len(group)} isinstance calls but "
                f"{len(types)} revealed types"
            )
        for call, (_column, expression, declared) in zip(group, types, strict=True):
            calls.append(Call(call.path, call.line, call.tested, expression, declared))
    return sorted(calls, key=lambda call: (call.path, call.line))


def main() -> None:
    """Report the isinstance calls by group, and gate the loose ones."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--ceiling",
        type=int,
        default=None,
        help="fail when loose calls exceed this",
    )
    parser.add_argument("--detail", action="store_true", help="list every loose call")
    args = parser.parse_args()

    calls = collect()
    loose = [call for call in calls if call.kind == LOOSE]
    print(f"  ISINSTANCE CALLS: {len(calls)}\n")
    for kind, n in Counter(call.kind for call in calls).most_common():
        print(f"    {n:4}  {kind}")
    print(f"\n  loose calls by file (top {TOP_FILES})")
    for path, n in Counter(call.path for call in loose).most_common(TOP_FILES):
        print(f"    {n:4}  {path}")
    if args.detail:
        print()
        for call in loose:
            print(
                f"    {call.path}:{call.line:<5} {call.expression:<30} "
                f"{call.declared[:60]}"
            )

    if args.ceiling is None:
        return
    if len(loose) > args.ceiling:
        print(
            f"\n  Above the ceiling ({len(loose)} > {args.ceiling}). Read the "
            "document into a model where it enters (model_validate, item by "
            "item for a foreign document) instead of testing its shape where "
            "it is used.",
            file=sys.stderr,
        )
        raise SystemExit(1)
    if len(loose) < args.ceiling:
        print(f"\n  Under the ceiling ({len(loose)} < {args.ceiling}) - lower it.")
        return
    print(f"\n  Holds at {args.ceiling}.")


if __name__ == "__main__":
    main()
