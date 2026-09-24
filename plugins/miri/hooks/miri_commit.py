#!/usr/bin/env python3
"""PostToolUse binding: the manifest event that reports a done thing.

`dependency.add` is an `after`-phase event — it reports something that
already happened, and the same event sent in the `before` phase is
rejected as malformed. So it belongs here rather than in the proposal
hook.

This hook also owns the dependency snapshot. The proposal hook reads it
to recognise a version change and deliberately does not write it: a
proposal may be declined, and a snapshot advanced on a proposal would
make the binding blind to the change when it actually lands.
"""

from __future__ import annotations

from pathlib import Path

import _binding


def main() -> int:
    """Record the manifest's new state and report what was added.

    Returns:
        Always 0: a binding failure must never surface as a tool failure.
    """
    document = _binding.payload()
    tool_input = document.get("tool_input", {})
    if not isinstance(tool_input, dict):
        return 0
    edited = tool_input.get("file_path", "")
    if not isinstance(edited, str) or Path(edited).name != _binding.MANIFEST:
        return 0

    root = _binding.project_root()
    manifest = Path(edited)
    if not manifest.is_absolute():
        manifest = root / manifest
    try:
        text = manifest.read_text(encoding="utf-8")
    except OSError:
        return 0

    key = _binding.manifest_key(root, manifest)
    if key is None:
        # A manifest outside the project is not this project's state.
        return 0
    now = _binding.declared_dependencies(text)
    if not now:
        return 0
    before = _binding.snapshot_for(root, key)
    _binding.record_snapshot(root, key, now)
    if before is None:
        # First sighting of this manifest seeds it and says nothing:
        # every dependency would otherwise read as newly added.
        return 0

    command = _binding.trigger_command(root)
    if command is None:
        return 0
    for name, spec in sorted(now.items()):
        if name not in before:
            _binding.emit(command, root, "dependency.add", name, detail=spec)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
