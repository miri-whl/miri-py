#!/usr/bin/env python3
"""PreToolUse binding: the two events that fire on a proposal.

`dependency.version_change` and `test.author` are `before`-phase events
— Agent Integration Contract §3.1 fixes that, and a version change sent
in the `after` phase is rejected as malformed. So they belong here,
where the edit has not landed yet, and not in the PostToolUse hook.

That makes this hook read the *proposed* content rather than the file:
for a Write it is the payload's content, and for an Edit it is the
current file with the replacement applied. The proposal is used to
decide whether an event happened and is then discarded — §3.2 closes
the subject to a package name, so no part of what is read here travels
into an event.

Never blocks. A binding that can veto an edit is a binding the user
turns off the first time it is wrong.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Final

import _binding

#: Test files, by the two conventions pytest collects.
_TEST_PATTERNS: Final[tuple[str, ...]] = ("test_*.py", "*_test.py")
_TEST_DIRECTORIES: Final[frozenset[str]] = frozenset({"tests", "test"})

#: Top-level imports in the proposed source.
_IMPORT: Final[re.Pattern[str]] = re.compile(
    r"^\s*(?:from\s+(?P<from>[A-Za-z_][A-Za-z0-9_]*)|"
    r"import\s+(?P<import>[A-Za-z_][A-Za-z0-9_]*))",
    re.MULTILINE,
)
#: Never worth an event: the standard library and the test tooling are
#: not packages whose author has anything to tell us.
_UNINTERESTING: Final[frozenset[str]] = frozenset(
    {
        "pytest",
        "unittest",
        "mock",
        "os",
        "sys",
        "re",
        "json",
        "pathlib",
        "typing",
        "collections",
        "itertools",
        "functools",
        "datetime",
        "math",
        "time",
        "subprocess",
        "tempfile",
        "shutil",
    }
)


def _proposed_content(tool: str, tool_input: dict[str, object], path: Path) -> str:
    """What the file will contain if this call goes through.

    Args:
        tool: The tool name from the payload.
        tool_input: Its input block.
        path: The file being written.

    Returns:
        The proposed text, empty when it cannot be reconstructed.
    """
    if tool == "Write":
        content = tool_input.get("content", "")
        return content if isinstance(content, str) else ""
    try:
        current = path.read_text(encoding="utf-8")
    except OSError:
        current = ""
    if tool == "Edit":
        old = tool_input.get("old_string", "")
        new = tool_input.get("new_string", "")
        if not isinstance(old, str) or not isinstance(new, str) or not old:
            return current
        count = -1 if tool_input.get("replace_all") else 1
        return current.replace(old, new, count)
    if tool == "MultiEdit":
        edits = tool_input.get("edits", [])
        if not isinstance(edits, list):
            return current
        for edit in edits:
            if not isinstance(edit, dict):
                continue
            old = edit.get("old_string", "")
            new = edit.get("new_string", "")
            if not isinstance(old, str) or not isinstance(new, str) or not old:
                continue
            count = -1 if edit.get("replace_all") else 1
            current = current.replace(old, new, count)
        return current
    return current


def _is_test_file(path: Path) -> bool:
    """Whether this path is a test module.

    Args:
        path: The file being written.

    Returns:
        True for a pytest-collected name or a file under a test tree.
    """
    if any(path.match(pattern) for pattern in _TEST_PATTERNS):
        return True
    return bool(_TEST_DIRECTORIES.intersection(path.parts))


def _imported_packages(content: str) -> list[str]:
    """The top-level packages the proposed test imports.

    Args:
        content: The proposed source.

    Returns:
        Import names worth asking about, in first-seen order.
    """
    seen: list[str] = []
    for match in _IMPORT.finditer(content):
        name = match.group("from") or match.group("import")
        if not name or name in _UNINTERESTING or name in seen:
            continue
        seen.append(name)
    return seen


def main() -> int:
    """Answer a proposed edit with the events it implies.

    Returns:
        Always 0: a binding must never block the edit it observes.
    """
    document = _binding.payload()
    tool_input = document.get("tool_input", {})
    if not isinstance(tool_input, dict):
        return 0
    edited = tool_input.get("file_path", "")
    if not isinstance(edited, str) or not edited:
        return 0

    root = _binding.project_root()
    path = Path(edited)
    if not path.is_absolute():
        path = root / path
    tool = document.get("tool_name", "")
    tool = tool if isinstance(tool, str) else ""

    is_manifest = path.name == _binding.MANIFEST
    is_test = _is_test_file(path)
    if not is_manifest and not is_test:
        return 0
    command = _binding.trigger_command(root)
    if command is None:
        return 0

    content = _proposed_content(tool, tool_input, path)
    if not content:
        return 0

    if is_manifest:
        proposed = _binding.declared_dependencies(content)
        before = _binding.read_json(root / _binding.SNAPSHOT_FILE)
        if isinstance(before, dict):
            for name, spec in sorted(proposed.items()):
                if name in before and before[name] != spec:
                    _binding.emit(
                        command, root, "dependency.version_change", name, detail=spec
                    )
        return 0

    for name in _imported_packages(content):
        _binding.emit(
            command,
            root,
            "test.author",
            name,
            detail=name,
            package_kind=_binding.KIND_IMPORT,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
