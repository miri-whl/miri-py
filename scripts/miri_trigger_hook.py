#!/usr/bin/env python3
"""Claude Code hook: fire `miri trigger` on real dependency events.

The Agent Integration Contract binding, round 1: a PostToolUse hook on
edits to ``pyproject.toml``. The hook diffs the declared dependencies
against a cached snapshot (first run seeds it silently), emits one
``agent-event-v1`` per added or version-changed distribution — with
``package_kind: distribution``, the exact join the 0.5.0 schema exists
for — and pipes each to ``miri trigger``.

The E1 discipline is the whole point: a trigger with nothing to report
answers the absent shape, and this hook then prints NOTHING. It speaks
only when a finding exists, so it can never become the context tax that
gets bindings disabled.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Final

REPO_ROOT: Final[Path] = Path(__file__).resolve().parent.parent
SNAPSHOT: Final[Path] = REPO_ROOT / ".generated" / "dependency-snapshot.json"
MANIFEST: Final[str] = "pyproject.toml"

#: name = "spec" lines inside [tool.poetry.dependencies]-style tables.
_DEPENDENCY: Final[re.Pattern[str]] = re.compile(
    r'^(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)\s*=\s*(?P<spec>.+)$'
)


def _declared_dependencies(manifest: Path) -> dict[str, str]:
    """The dependency table a pyproject declares, name -> spec text.

    A deliberately shallow read: names and spec strings, no resolution.
    The hook needs "did the set change", not an installer's view.

    Args:
        manifest: The pyproject.toml path.

    Returns:
        Declared dependencies, empty when unreadable.
    """
    try:
        text = manifest.read_text(encoding="utf-8")
    except OSError:
        return {}
    dependencies: dict[str, str] = {}
    in_table = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("["):
            in_table = "dependencies" in stripped and "dev" not in stripped
            continue
        if not in_table or not stripped or stripped.startswith("#"):
            continue
        match = _DEPENDENCY.match(stripped)
        if match and match.group("name") != "python":
            dependencies[match.group("name")] = match.group("spec")
    return dependencies


def _emit_event(kind: str, package: str) -> None:
    """One event to `miri trigger`; print only a non-absent answer.

    Args:
        kind: The agent-event-v1 kind.
        package: The distribution name the manifest declares.
    """
    event = {
        "schema_version": "1",
        "kind": kind,
        "phase": "after",
        "subject": {"package": package, "package_kind": "distribution"},
    }
    completed = subprocess.run(
        [sys.executable, "-m", "miri_py", "trigger"],
        input=json.dumps(event) + "\n",
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
        timeout=120,
    )
    try:
        envelope = json.loads(completed.stdout)
    except ValueError:
        return
    if envelope.get("present"):
        print(f"miri: {package} —")
        for finding in envelope.get("findings", []):
            print(
                f"  [{finding.get('level', '?')}] {finding.get('summary', '')} "
                f"({finding.get('source', '')}: {finding.get('quote', '')!r})"
            )


def main() -> int:
    """Read the hook payload, diff the manifest, fire events.

    Returns:
        Always 0: a binding failure must never block the edit.
    """
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return 0
    edited = payload.get("tool_input", {}).get("file_path", "")
    if Path(edited).name != MANIFEST:
        return 0
    manifest = Path(edited)
    if not manifest.is_absolute():
        manifest = REPO_ROOT / manifest

    now = _declared_dependencies(manifest)
    if not now:
        return 0
    try:
        before = json.loads(SNAPSHOT.read_text())
    except (OSError, ValueError):
        before = None
    SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
    SNAPSHOT.write_text(json.dumps(now, indent=2, sort_keys=True) + "\n")
    if before is None:
        return 0

    for name, spec in sorted(now.items()):
        if name not in before:
            _emit_event("dependency.add", name)
        elif before[name] != spec:
            _emit_event("dependency.version_change", name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
