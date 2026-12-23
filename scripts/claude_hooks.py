"""Claude Code hooks that hold the type rules while an agent edits this repo.

Wired in `.claude/settings.json`. Two modes:

`edit` runs after every Edit or Write to a `.py` file under the two source
trees. It counts three things in the file as it is now and as it is at
HEAD, and reports only an increase, so an edit to a file with old debt is
not blocked for debt it did not add:

- a container annotation with no parameters (`-> dict`, `x: list`), which
  means `Any` inside;
- an `isinstance(..., dict)` or `isinstance(..., list)` shape test, the
  sign of walking raw JSON instead of reading a model;
- `Any` in an annotation.

`stop` runs when the agent ends its turn, if any `.py` file differs from
HEAD: basedpyright's unnecessary-test rules, and the isinstance and
bare-container ceilings, at the numbers in `make audits`. It blocks once;
if the agent is already continuing because of this hook, it reports and
lets the turn end, so a ceiling it cannot meet never traps it in a loop.

Exit 2 hands the message on stderr back to the agent. Both modes exit 0
on anything they cannot judge: a hook that fails closed on its own bugs
blocks work for no reason.

See docs/project/type-sweep/plan.md.
"""

from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from bare_generic_audit import GENERATED, _annotations, _bare_names  # noqa: E402

SOURCE_TREES = ("src/miri_py/", "miri-framework/src/miri_framework/")
SHAPES = frozenset({"dict", "list"})
#: The modules where foreign JSON enters and is read into models: testing a
#: raw value's shape is their job, so the edit check lets them do it. The
#: isinstance audit still counts every test they make against its ceiling.
BOUNDARY = frozenset(
    {
        "miri-framework/src/miri_framework/foreign.py",
        "miri-framework/src/miri_framework/operators/expectations.py",
    }
)
#: Folders whose every module is such a boundary: the readers of the
#: agent-metadata documents a wheel ships.
BOUNDARY_FOLDERS = ("miri-framework/src/miri_framework/documents/",)
ANY = "Any"
BLOCK = 2
MAKE_AUDITS = ROOT / "make" / "test.mk"
CEILING_LINE = re.compile(r"scripts/(?P<script>\w+)\.py --ceiling (?P<ceiling>\d+)")
GATED = ("isinstance_audit", "bare_generic_audit")
BARE = "bare container annotation"
SHAPE = "isinstance shape test on dict/list"
ANY_ANNOTATION = "Any in an annotation"
ADVICE = (
    "Read the data into a model where it enters (model_validate; item by "
    "item for a foreign document) and give the container its parameters. "
    "CLAUDE.md: 'model_validate at the boundary'."
)


def _findings(source: str) -> Counter[str]:
    """Count the three problems in one module's source.

    Args:
        source: The module's text.

    Returns:
        How many of each problem it holds; empty when it doesn't parse.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return Counter()
    found: Counter[str] = Counter()
    for annotation in _annotations(tree):
        found[BARE] += len(_bare_names(annotation))
        names = {n.id for n in ast.walk(annotation) if isinstance(n, ast.Name)}
        if ANY in names:
            found[ANY_ANNOTATION] += 1
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
            continue
        if node.func.id != "isinstance" or len(node.args) != 2:
            continue
        tested = {n.id for n in ast.walk(node.args[1]) if isinstance(n, ast.Name)}
        if tested & SHAPES:
            found[SHAPE] += 1
    return found


def _at_head(relative: str) -> str:
    """The file as HEAD has it, or nothing for a new file.

    Args:
        relative: The path from the repository root.

    Returns:
        Its text at HEAD, or an empty string.
    """
    shown = subprocess.run(  # noqa: S603 - fixed git arguments
        ["git", "show", f"HEAD:{relative}"],
        capture_output=True,
        text=True,
        cwd=ROOT,
        check=False,
    )
    return shown.stdout if shown.returncode == 0 else ""


def edit(payload: dict[str, object]) -> int:
    """Report what one edit added.

    Args:
        payload: The hook's input.

    Returns:
        2 when the file holds more of a problem than at HEAD, else 0.
    """
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return 0
    path = Path(str(tool_input.get("file_path", ""))).resolve()
    if path.suffix != ".py" or path.name in GENERATED or not path.is_file():
        return 0
    try:
        relative = path.relative_to(ROOT).as_posix()
    except ValueError:
        return 0
    if not relative.startswith(SOURCE_TREES):
        return 0
    now = _findings(path.read_text(encoding="utf-8"))
    before = _findings(_at_head(relative))
    added = {kind: now[kind] - before[kind] for kind in now if now[kind] > before[kind]}
    if relative in BOUNDARY or relative.startswith(BOUNDARY_FOLDERS):
        added.pop(SHAPE, None)
    if not added:
        return 0
    lines = ", ".join(f"{count} more {kind}" for kind, count in added.items())
    print(
        f"{relative}: this file now has {lines} than at HEAD. {ADVICE}", file=sys.stderr
    )
    return BLOCK


def _ceilings() -> dict[str, str]:
    """The ceilings `make audits` holds the gated audits to.

    Returns:
        Each gated script's ceiling, read from make/test.mk.
    """
    text = MAKE_AUDITS.read_text(encoding="utf-8")
    return {
        match["script"]: match["ceiling"]
        for match in CEILING_LINE.finditer(text)
        if match["script"] in GATED
    }


def stop(payload: dict[str, object]) -> int:
    """Run the type gates at the end of a turn that changed Python.

    Args:
        payload: The hook's input.

    Returns:
        2 the first time a gate fails, else 0.
    """
    changed = subprocess.run(  # noqa: S603 - fixed git arguments
        ["git", "diff", "--name-only", "HEAD", "--", "*.py"],
        capture_output=True,
        text=True,
        cwd=ROOT,
        check=False,
    ).stdout.split()
    if not changed:
        return 0
    commands = [[sys.executable, "-m", "basedpyright"]]
    commands += [
        [sys.executable, f"scripts/{script}.py", "--ceiling", ceiling]
        for script, ceiling in _ceilings().items()
    ]
    failures = []
    for command in commands:
        ran = subprocess.run(  # noqa: S603 - our interpreter, fixed scripts
            command, capture_output=True, text=True, cwd=ROOT, check=False
        )
        if ran.returncode != 0:
            tail = (ran.stderr or ran.stdout).strip().splitlines()[-6:]
            failures.append(" ".join(command[1:]) + ":\n  " + "\n  ".join(tail))
    if not failures:
        return 0
    message = "Type gates failed:\n" + "\n".join(failures)
    if payload.get("stop_hook_active"):
        print(json.dumps({"systemMessage": message + "\n(Not blocking twice.)"}))
        return 0
    print(message + f"\n{ADVICE}", file=sys.stderr)
    return BLOCK


def main() -> None:
    """Dispatch on the mode named on the command line."""
    try:
        payload = json.loads(sys.stdin.read() or "{}")
    except ValueError:
        raise SystemExit(0) from None
    if not isinstance(payload, dict):
        raise SystemExit(0)
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    handlers = {"edit": edit, "stop": stop}
    handler = handlers.get(mode)
    raise SystemExit(handler(payload) if handler else 0)


if __name__ == "__main__":
    main()
