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

#: The host tools this binding observes.
_TOOL_WRITE: Final[str] = "Write"
_TOOL_EDIT: Final[str] = "Edit"
_TOOL_MULTI_EDIT: Final[str] = "MultiEdit"

#: What `str.replace` is asked for: every occurrence, or the first.
_ALL: Final[int] = -1
_ONCE: Final[int] = 1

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


def _apply(text: str, edit: dict[str, object]) -> str:
    """One replacement, as the host describes it.

    Edit and MultiEdit describe a replacement the same way, so both go
    through here rather than each spelling it out.

    Args:
        text: The content before this edit.
        edit: The block holding old_string, new_string and replace_all.

    Returns:
        The content after it, unchanged when the block does not describe
        a replacement.
    """
    old = edit.get("old_string", "")
    new = edit.get("new_string", "")
    if not isinstance(old, str) or not isinstance(new, str) or not old:
        return text
    return text.replace(old, new, _ALL if edit.get("replace_all") else _ONCE)


def _edits(tool: str, tool_input: dict[str, object]) -> list[dict[str, object]]:
    """The replacements a call proposes, as a flat list.

    Args:
        tool: The tool name from the payload.
        tool_input: Its input block.

    Returns:
        Zero or more edit blocks, in the order they apply.
    """
    if tool == _TOOL_EDIT:
        return [tool_input]
    if tool != _TOOL_MULTI_EDIT:
        return []
    edits = tool_input.get("edits")
    if not isinstance(edits, list):
        return []
    return [edit for edit in edits if isinstance(edit, dict)]


def _proposed_content(tool: str, tool_input: dict[str, object], path: Path) -> str:
    """What the file will contain if this call goes through.

    Args:
        tool: The tool name from the payload.
        tool_input: Its input block.
        path: The file being written.

    Returns:
        The proposed text, empty when it cannot be reconstructed.
    """
    if tool == _TOOL_WRITE:
        content = tool_input.get("content", "")
        return content if isinstance(content, str) else ""
    try:
        current = path.read_text(encoding="utf-8")
    except OSError:
        return ""
    for edit in _edits(tool, tool_input):
        current = _apply(current, edit)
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


def _report_version_changes(
    command: list[str], root: Path, path: Path, content: str
) -> None:
    """Report dependencies whose constraint this edit would move.

    Args:
        command: The resolved trigger argv prefix.
        root: The project directory.
        path: The manifest being edited.
        content: The manifest as it would stand.
    """
    key = _binding.manifest_key(root, path)
    if key is None:
        return
    before = _binding.snapshot_for(root, key)
    if before is None:
        return
    for name, spec in sorted(_binding.declared_dependencies(content).items()):
        if name not in before or before[name] == spec:
            continue
        _binding.emit(command, root, "dependency.version_change", name, detail=spec)


def _report_test_subjects(command: list[str], root: Path, content: str) -> None:
    """Report what the packages under test say about testing them.

    Args:
        command: The resolved trigger argv prefix.
        root: The project directory.
        content: The test file as it would stand.
    """
    for name in _imported_packages(content):
        _binding.emit(
            command,
            root,
            "test.author",
            name,
            detail=name,
            package_kind=_binding.KIND_IMPORT,
        )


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

    is_manifest = path.name == _binding.MANIFEST
    if not is_manifest and not _is_test_file(path):
        return 0
    command = _binding.trigger_command(root)
    if command is None:
        return 0

    tool = document.get("tool_name", "")
    content = _proposed_content(tool if isinstance(tool, str) else "", tool_input, path)
    if not content:
        return 0

    if is_manifest:
        _report_version_changes(command, root, path, content)
        return 0
    _report_test_subjects(command, root, content)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
