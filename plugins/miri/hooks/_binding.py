"""Shared machinery for the MIRI Claude Code bindings.

Three host entry points sit beside this module — a PreToolUse proposal
hook, a PostToolUse commit hook, and a PostToolUse install hook. Python
puts a script's own directory on `sys.path`, so they import this as
`_binding` with no path handling.

Two rules shape everything here.

**§3.2 closes the subject.** An event carries a package name and nothing
else: no file path, no diff, no buffer, no line of the user's source. A
binding that needs the user's code to decide what to say has left the
standard's scope. These hooks read the user's files to decide *whether*
an event happened; they never put what they read into one.

**Silence is the product.** Nothing is installed, the manifest is
unreadable, the subprocess times out, the answer is the absent shape —
every one of those prints nothing and exits 0. A binding that narrates
gets disabled, and a disabled binding protects nothing.

Standard library only: these run under whatever ``python3`` the host has.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Final

_PROJECT_ENV: Final[str] = "CLAUDE_PROJECT_DIR"
MANIFEST: Final[str] = "pyproject.toml"

#: Per-project state, beside the other generated artifacts.
_STATE_DIR: Final[Path] = Path(".generated")
SNAPSHOT_FILE: Final[Path] = _STATE_DIR / "dependency-snapshot.json"
INSTALL_FILE: Final[Path] = _STATE_DIR / "install-snapshot.json"
LEDGER_FILE: Final[Path] = _STATE_DIR / "binding-ledger.json"

#: Where a project keeps its virtualenv, and what the bin directory is
#: called on each platform.
_VENV_DIRECTORIES: Final[tuple[str, ...]] = (".venv", "venv")
_BIN_DIRECTORIES: Final[tuple[str, ...]] = ("bin", "Scripts")
_CONSOLE_SCRIPT: Final[str] = "miri"
_CONSOLE_SCRIPT_NAMES: Final[tuple[str, ...]] = ("miri", "miri.exe")
_INTERPRETER_NAMES: Final[tuple[str, ...]] = ("python", "python3", "python.exe")
_TRIGGER: Final[str] = "trigger"

#: A binding must not hang the edit it observes.
TIMEOUT_SECONDS: Final[int] = 120

#: Finding levels, weakest first. A binding that fires across a whole
#: environment needs a floor: the generic `info` answer is true of every
#: distribution and useful about almost none of them, and a hundred
#: copies of it is the context tax this whole design exists to avoid.
LEVEL_INFO: Final[str] = "info"
LEVEL_SHOULD: Final[str] = "should"
LEVEL_MUST: Final[str] = "must"
LEVEL_RANK: Final[dict[str, int]] = {LEVEL_INFO: 0, LEVEL_SHOULD: 1, LEVEL_MUST: 2}
#: The event schema this binding speaks.
SCHEMA_VERSION: Final[str] = "1"
#: Subject grammar. An import name can be passed to an operation as
#: observed; a distribution name cannot, and the consumer joins it when
#: it can — so a binding sends whichever it actually saw rather than
#: guessing a join the consumer is better placed to make.
KIND_IMPORT: Final[str] = "import"
KIND_DISTRIBUTION: Final[str] = "distribution"

#: Phase is fixed per event kind by Agent Integration Contract §3.1 — an
#: event sent in the wrong one is rejected as malformed, silently, which
#: is how an entire binding can look like it is working and deliver
#: nothing. Kept here so no caller has to remember which is which.
PHASE_BY_KIND: Final[dict[str, str]] = {
    "dependency.add": "after",
    "dependency.version_change": "before",
    "package.replaced": "after",
    "test.author": "before",
}

#: name = "spec" lines inside [tool.poetry.dependencies]-style tables.
_DEPENDENCY: Final[re.Pattern[str]] = re.compile(
    r"^(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)\s*=\s*(?P<spec>.+)$"
)


def project_root() -> Path:
    """The project the tool call happened in.

    Returns:
        The host-provided project directory, or the working directory.
    """
    declared = os.environ.get(_PROJECT_ENV, "")
    return Path(declared).resolve() if declared else Path.cwd()


def _venv_console(root: Path) -> Path | None:
    """The `miri` console script inside the project's virtualenv.

    Probing for the interpreter instead would find a virtualenv that has
    no miri in it, and every event would then die as "No module named
    miri_py" — silently, because this binding swallows its failures. The
    console script exists only when miri is actually installed, so its
    presence is the question being asked.

    Args:
        root: The project directory.

    Returns:
        The script path, or None.
    """
    for venv in _VENV_DIRECTORIES:
        for bindir in _BIN_DIRECTORIES:
            for name in _CONSOLE_SCRIPT_NAMES:
                candidate = root / venv / bindir / name
                if candidate.exists():
                    return candidate
    return None


def trigger_command(root: Path) -> list[str] | None:
    """How to invoke `miri trigger` for this project, if at all.

    The plugin installs once and runs against every project the user
    opens, most of which have no miri. Finding nothing is a normal
    outcome, not an error.

    Args:
        root: The project directory.

    Returns:
        The argv prefix, or None when this project has no miri.
    """
    console = _venv_console(root) or which_console()
    return [str(console), _TRIGGER] if console is not None else None


def which_console() -> Path | None:
    """The `miri` console script on PATH, if there is one.

    Returns:
        The script path, or None.
    """
    found = shutil.which(_CONSOLE_SCRIPT)
    return Path(found) if found is not None else None


def probe_interpreter(root: Path) -> Path | None:
    """The interpreter of the environment miri is installed in.

    An event about what is installed has to be answered by the
    environment that holds it, so this returns the Python beside the
    resolved console script rather than the one running this hook.

    Args:
        root: The project directory.

    Returns:
        The interpreter path, or None when it cannot be located.
    """
    console = _venv_console(root) or which_console()
    if console is None:
        return None
    for name in _INTERPRETER_NAMES:
        candidate = console.parent / name
        if candidate.exists():
            return candidate
    return None


def read_json(path: Path) -> object | None:
    """A JSON file, or None when it is missing or unparseable.

    Args:
        path: The file to read.

    Returns:
        The decoded document, or None.
    """
    try:
        document: object = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return document


def write_json(path: Path, document: object) -> None:
    """Write a JSON file, ignoring an unwritable location.

    Args:
        path: The file to write.
        document: The document to serialize.
    """
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
    except OSError:
        return


def declared_dependencies(text: str) -> dict[str, str]:
    """The dependency table a pyproject declares, name -> spec text.

    A deliberately shallow read: names and spec strings, no resolution.
    The binding needs "did the set change", not an installer's view.

    Args:
        text: The pyproject.toml contents.

    Returns:
        Declared dependencies, empty when none parse.
    """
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


def already_reported(root: Path, key: str) -> bool:
    """Whether this exact finding has been delivered in this project.

    The same edit is often saved many times, and a finding that is true
    on the first save is true on all of them. Repeating it is how a
    binding becomes the context tax that gets bindings switched off, so
    each distinct finding is said once and then remembered.

    Args:
        root: The project directory.
        key: The finding's identity — kind, package and discriminator.

    Returns:
        True when it has already been said.
    """
    ledger = read_json(root / LEDGER_FILE)
    return isinstance(ledger, list) and key in ledger


def mark_reported(root: Path, key: str) -> None:
    """Record that a finding has been delivered.

    Args:
        root: The project directory.
        key: The finding's identity.
    """
    ledger = read_json(root / LEDGER_FILE)
    entries = list(ledger) if isinstance(ledger, list) else []
    if key in entries:
        return
    entries.append(key)
    write_json(root / LEDGER_FILE, entries)


def emit(
    command: list[str],
    root: Path,
    kind: str,
    package: str,
    detail: str = "",
    package_kind: str = KIND_DISTRIBUTION,
    min_level: str = LEVEL_INFO,
) -> bool:
    """Send one event and print only a finding, once.

    Args:
        command: The resolved trigger argv prefix.
        root: The project directory, used as the working directory.
        kind: The agent-event-v1 kind; its phase is looked up, not passed.
        package: The distribution name the event is about.
        detail: What distinguishes this occurrence — a version or a spec —
            so the same package reported for a new reason is not
            suppressed as a repeat.
        package_kind: Which grammar `package` is in, as observed.
        min_level: The weakest level worth surfacing for this event.

    Returns:
        True when something was printed.
    """
    phase = PHASE_BY_KIND.get(kind)
    if phase is None:
        return False
    key = f"{kind}|{package}|{detail}"
    if already_reported(root, key):
        return False
    event = {
        "schema_version": SCHEMA_VERSION,
        "kind": kind,
        "phase": phase,
        "subject": {"package": package, "package_kind": package_kind},
    }
    try:
        completed = subprocess.run(
            command,
            input=json.dumps(event) + "\n",
            capture_output=True,
            text=True,
            cwd=root,
            timeout=TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    try:
        envelope = json.loads(completed.stdout)
    except ValueError:
        return False
    if not isinstance(envelope, dict) or not envelope.get("present"):
        return False

    floor = LEVEL_RANK.get(min_level, 0)
    findings = [
        finding
        for finding in envelope.get("findings", [])
        if isinstance(finding, dict)
        and LEVEL_RANK.get(str(finding.get("level", "")), 0) >= floor
    ]
    # The answer is marked delivered either way: a finding held back for
    # being below the floor is still an answer we have seen, and asking
    # again on the next save would only find it again.
    mark_reported(root, key)
    if not findings:
        return False
    print(f"miri: {package} —")
    for finding in findings:
        source = finding.get("source", "")
        quote = finding.get("quote", "")
        where = f" ({source}: {quote!r})" if source or quote else ""
        print(f"  [{finding.get('level', '?')}] {finding.get('summary', '')}{where}")
    return True


def payload() -> dict[str, object]:
    """The hook payload on stdin.

    Returns:
        The decoded payload, empty when it does not parse.
    """
    try:
        document = json.load(sys.stdin)
    except ValueError:
        return {}
    return document if isinstance(document, dict) else {}
