#!/usr/bin/env python3
"""PostToolUse binding on Bash: the artifact-replaced event.

`package.replaced` fires when an installed artifact is replaced without
its version changing — the case a purl cannot distinguish, because a
purl identifies a name and a version and not a byte stream (Lifecycle
and Security Metadata §9.6). No file edit reveals it, which is why this
binding watches install commands rather than the manifest: a
`--force-reinstall`, a re-resolved lock, or a locally rebuilt wheel all
land the same version over different bytes.

Detection is a digest of each distribution's RECORD, which lists every
installed file with its own hash — so the digest moves when any shipped
byte moves, and stays put when nothing does.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Final

import _binding

#: Commands that can replace an installed artifact.
_INSTALL: Final[re.Pattern[str]] = re.compile(
    r"\b(?:pip3?|uv)\s+(?:pip\s+)?install\b"
    r"|\bpython3?\s+-m\s+pip\s+install\b"
    r"|\bpoetry\s+(?:add|install|update|lock|sync)\b"
    r"|\buv\s+(?:add|sync)\b"
    r"|\bmake\s+\S*install\b",
    re.IGNORECASE,
)

#: Dumps name -> {version, digest, miri} for everything installed. Run
#: with the project's interpreter, because that is the environment whose
#: contents the event is about.
#:
#: `miri` is the load-bearing field. A replaced artifact that ships no
#: agent-metadata has no author with anything to say about it, so asking
#: is a subprocess spent to be told nothing — and a `poetry install` can
#: replace a hundred of them at once. The probe answers it here, in one
#: pass, from the RECORD it is already reading.
_PROBE: Final[str] = (
    "import json,hashlib\n"
    "from importlib.metadata import distributions\n"
    "out={}\n"
    "for d in distributions():\n"
    "    n=(d.metadata['Name'] if d.metadata else None)\n"
    "    if not n: continue\n"
    "    try: rec=d.read_text('RECORD') or ''\n"
    "    except Exception: rec=''\n"
    "    out[n]={'version':d.version,"
    "'digest':hashlib.sha256(rec.encode()).hexdigest()[:16],"
    "'miri':'agent-metadata/' in rec}\n"
    "print(json.dumps(out))\n"
)

#: How much of the digest identifies an occurrence in the ledger.
_DETAIL_LENGTH: Final[int] = 16

#: A lockfile install replaces many artifacts at once, and the generic
#: `info` answer for a replaced artifact is true of every one of them.
#: Only a MUST or SHOULD earns a line here — the rest is exactly the
#: narration that gets a binding switched off.
_MIN_LEVEL: Final[str] = _binding.LEVEL_SHOULD

#: And even among MIRI-ready packages a bulk install is capped: past
#: this many the hook says how many more rather than asking about each.
_MAX_REPORTS: Final[int] = 5
_FIELD_VERSION: Final[str] = "version"
_FIELD_DIGEST: Final[str] = "digest"
_FIELD_MIRI: Final[str] = "miri"


def _installed_state(interpreter: Path, root: Path) -> dict[str, dict[str, str]]:
    """Every installed distribution's version and content digest.

    Args:
        interpreter: The Python of the environment being described.
        root: The project directory.

    Returns:
        Name to {version, digest}, empty when the probe cannot run.
    """
    try:
        completed = subprocess.run(
            [str(interpreter), "-c", _PROBE],
            capture_output=True,
            text=True,
            cwd=root,
            timeout=_binding.TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.SubprocessError):
        return {}
    try:
        state = json.loads(completed.stdout)
    except ValueError:
        return {}
    return state if isinstance(state, dict) else {}


def main() -> int:
    """Compare the environment before and after an install command.

    Returns:
        Always 0: a binding failure must never surface as a tool failure.
    """
    document = _binding.payload()
    tool_input = document.get("tool_input", {})
    if not isinstance(tool_input, dict):
        return 0
    command_text = tool_input.get("command", "")
    if not isinstance(command_text, str) or not _INSTALL.search(command_text):
        return 0

    root = _binding.project_root()
    trigger = _binding.trigger_command(root)
    if trigger is None:
        return 0
    # The probe must run in the environment the event is about, not in
    # whatever python3 the host launched this hook with.
    interpreter = _binding.probe_interpreter(root)
    if interpreter is None:
        return 0

    now = _installed_state(interpreter, root)
    if not now:
        return 0
    snapshot = root / _binding.INSTALL_FILE
    before = _binding.read_json(snapshot)
    _binding.write_json(snapshot, now)
    if not isinstance(before, dict):
        return 0

    replaced = [
        name
        for name, state in sorted(now.items())
        if state.get(_FIELD_MIRI)
        and isinstance(before.get(name), dict)
        and before[name].get(_FIELD_VERSION) == state.get(_FIELD_VERSION)
        and before[name].get(_FIELD_DIGEST) != state.get(_FIELD_DIGEST)
    ]
    withheld = max(0, len(replaced) - _MAX_REPORTS)
    for name in replaced[:_MAX_REPORTS]:
        digest = str(now[name].get(_FIELD_DIGEST, ""))[:_DETAIL_LENGTH]
        _binding.emit(
            trigger,
            root,
            "package.replaced",
            name,
            detail=digest,
            min_level=_MIN_LEVEL,
        )
    if withheld:
        print(f"miri: {withheld} further replaced package(s) not checked this run.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
