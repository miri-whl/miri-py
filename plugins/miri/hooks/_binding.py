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
from collections.abc import Iterator
from itertools import product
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

#: A PEP 508 requirement string: the name, then everything that
#: constrains it. Extras and markers ride along in the spec, so a change
#: to either is a change worth noticing.
_REQUIREMENT: Final[re.Pattern[str]] = re.compile(
    r"^(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)\s*(?P<spec>.*)$"
)
#: name = "spec" lines, for the fallback reader only.
_TABLE_LINE: Final[re.Pattern[str]] = re.compile(
    r"^(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)\s*=\s*(?P<spec>.+)$"
)
#: A `<name> = [` array assignment, for the fallback reader.
_ARRAY_ASSIGN: Final[re.Pattern[str]] = re.compile(
    r"^(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)\s*=\s*\["
)

#: Dependency groups a binding stays out of. A dev-only tool moving is
#: not the supply-chain moment this exists to catch, and saying so on
#: every lockfile bump is how the binding earns being switched off.
_SKIP_GROUPS: Final[frozenset[str]] = frozenset({"dev", "test", "tests", "lint"})
_PYTHON: Final[str] = "python"

#: A dependency as every reader here reports it: name, then the text
#: that constrains it.
_Entry = tuple[str, str]

#: Where the line reader stands relative to an array it has opened.
#: Tracked even for an array it does not want, so the array's lines are
#: never mistaken for table entries.
_ARRAY_CLOSED: Final[str] = ""
_ARRAY_TAKING: Final[str] = "taking"
_ARRAY_SKIPPING: Final[str] = "skipping"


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
    layouts = product(_VENV_DIRECTORIES, _BIN_DIRECTORIES, _CONSOLE_SCRIPT_NAMES)
    for venv, bindir, name in layouts:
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


def _load_toml(text: str) -> dict[str, object] | None:
    """Parse a manifest with a real TOML reader, if one is available.

    Args:
        text: The pyproject.toml contents.

    Returns:
        The parsed document, or None when no reader exists or it does
        not parse.
    """
    try:
        import tomllib as toml_reader
    except ModuleNotFoundError:
        try:
            import tomli as toml_reader  # type: ignore[no-redef]
        except ModuleNotFoundError:
            return None
    try:
        return toml_reader.loads(text)
    except ValueError:
        return None


def _as_table(value: object) -> dict[str, object]:
    """A TOML table, or an empty one.

    `tomllib` hands back `Any`, so every read needs narrowing. Doing it
    here keeps it out of the readers, which otherwise grow an
    `isinstance` arm around each of their four sources.

    Args:
        value: Whatever the document held at that key.

    Returns:
        The table, or {} when it was absent or another type.
    """
    return value if isinstance(value, dict) else {}


def _as_array(value: object) -> list[object]:
    """A TOML array, or an empty one.

    Args:
        value: Whatever the document held at that key.

    Returns:
        The array, or [] when it was absent or another type.
    """
    return value if isinstance(value, list) else []


def _watched(group: object) -> bool:
    """Whether a dependency group is one this binding reports on.

    Args:
        group: The group name as the manifest spells it.

    Returns:
        False for dev-only groups.
    """
    return str(group).lower() not in _SKIP_GROUPS


def _requirement(entry: str) -> _Entry | None:
    """Split a PEP 508 requirement into its name and its constraint.

    Args:
        entry: A requirement string such as `click>=8.0.0,<9`.

    Returns:
        The name and the rest, or None when it does not parse.
    """
    match = _REQUIREMENT.match(entry.strip())
    if match is None:
        return None
    return match.group("name"), match.group("spec").strip()


def _array_entries(value: object) -> Iterator[_Entry]:
    """Name and constraint for each requirement in a PEP 621 array.

    Args:
        value: The array, as read from the document.

    Yields:
        One (name, constraint) per requirement that parses.
    """
    for entry in _as_array(value):
        if not isinstance(entry, str):
            continue
        parts = _requirement(entry)
        if parts is None:
            continue
        yield parts


def _table_entries(value: object) -> Iterator[_Entry]:
    """Name and constraint for each pair in a Poetry table.

    Args:
        value: The table, as read from the document.

    Yields:
        One (name, constraint) per dependency; the interpreter
        constraint is not one.
    """
    for name, spec in _as_table(value).items():
        if name == _PYTHON:
            continue
        yield str(name), _spec_text(spec)


def _from_document(document: dict[str, object]) -> dict[str, str]:
    """Every declared dependency in a parsed manifest.

    Four sources, read in the order they outrank each other. A project
    declares directly in two places — the PEP 621 `[project]
    dependencies` array and Poetry's table — and may use both for one
    dependency, a version in the array and a source in the table, so
    those merge. Group declarations only fill gaps, because a direct
    pin is the stronger statement about the same package.

    The PEP 621 array is the shape the previous reader missed entirely,
    which left this binding watching a project's docs extras and none
    of its runtime dependencies.

    Args:
        document: The parsed pyproject.

    Returns:
        Dependency name to constraint text.
    """
    project = _as_table(document.get("project"))
    poetry = _as_table(_as_table(document.get("tool")).get("poetry"))
    found: dict[str, str] = {}

    for name, spec in _array_entries(project.get("dependencies")):
        _merge(found, name, spec)
    for name, spec in _table_entries(poetry.get("dependencies")):
        _merge(found, name, spec)

    for group, entries in _as_table(project.get("optional-dependencies")).items():
        if not _watched(group):
            continue
        for name, spec in _array_entries(entries):
            found.setdefault(name, spec)

    for group, body in _as_table(poetry.get("group")).items():
        if not _watched(group):
            continue
        for name, spec in _table_entries(_as_table(body).get("dependencies")):
            found.setdefault(name, spec)
    return found


def _merge(found: dict[str, str], name: str, spec: str) -> None:
    """Add a constraint without discarding one already seen.

    A project can declare the same dependency twice — a version in the
    PEP 621 array and a source in `[tool.poetry.dependencies]`. Letting
    the second overwrite the first meant a bump to the version went
    unnoticed, because the recorded text never changed.

    Args:
        found: The dependencies gathered so far.
        name: The dependency's name.
        spec: The constraint to fold in.
    """
    existing = found.get(name)
    if existing is None:
        found[name] = spec
        return
    if spec and spec not in existing:
        found[name] = f"{existing} {spec}"


def _spec_text(spec: object) -> str:
    """One dependency's constraint, as comparable text.

    Args:
        spec: A version string, or a table such as {source = "..."}.

    Returns:
        A stable rendering, so an unchanged declaration compares equal.
    """
    if isinstance(spec, str):
        return spec
    if isinstance(spec, dict):
        return json.dumps(spec, sort_keys=True)
    return str(spec)


def _entries_in(fragment: str) -> Iterator[_Entry]:
    """Requirements in one comma-separated slice of an array.

    Args:
        fragment: Array text, with the brackets already removed.

    Yields:
        One (name, constraint) per requirement that parses.
    """
    for piece in fragment.split(","):
        parts = _requirement(piece.strip().strip('"').strip("'"))
        if parts is None or not parts[0]:
            continue
        yield parts


def _is_watched_table(section: str) -> bool:
    """Whether a table header names dependencies this binding reports.

    Args:
        section: The header text, lowercased, without brackets.

    Returns:
        True for a dependency table outside a skipped group.
    """
    if "dependencies" not in section:
        return False
    return not any(f".{group}." in f".{section}." for group in _SKIP_GROUPS)


def _is_watched_array(section: str, name: str) -> bool:
    """Whether a `name = [` assignment is one to read.

    Under `[project]` only `dependencies` counts. Under
    `[project.optional-dependencies]` every group does, since there the
    key is the group's name.

    Args:
        section: The enclosing table header, lowercased.
        name: The assigned key, lowercased.

    Returns:
        True when the array holds dependencies worth reading.
    """
    if section.endswith("optional-dependencies"):
        return name not in _SKIP_GROUPS
    return name == "dependencies"


def _continue_array(state: str, line: str) -> tuple[str, tuple[_Entry, ...]]:
    """Advance an already-open array by one line.

    Args:
        state: Whether the open array is one to read.
        line: The stripped line.

    Returns:
        The state after this line, and anything it contributed.
    """
    if line.startswith("]"):
        return _ARRAY_CLOSED, ()
    if state == _ARRAY_TAKING:
        return state, tuple(_entries_in(line))
    return state, ()


def _open_array(section: str, name: str, line: str) -> tuple[str, tuple[_Entry, ...]]:
    """Read a `name = [` assignment, which may close on the same line.

    Args:
        section: The enclosing table header, lowercased.
        name: The assigned key, lowercased.
        line: The stripped line, from the key through to its bracket.

    Returns:
        The state after this line, and anything it contributed.
    """
    wanted = _is_watched_array(section, name)
    rest = line.split("[", 1)[1]
    closed = rest.rstrip().endswith("]")
    body = rest.rsplit("]", 1)[0] if closed else rest
    entries = tuple(_entries_in(body)) if wanted else ()
    if closed:
        return _ARRAY_CLOSED, entries
    return (_ARRAY_TAKING if wanted else _ARRAY_SKIPPING), entries


def _fallback_entries(text: str) -> Iterator[_Entry]:
    """Read a manifest line by line, for hosts without a TOML reader.

    An array this binding does not want is still tracked while it is
    open, rather than skipped outright: a multi-line `dev = [` whose
    lines then fell through would have its entries read by the table
    branch below.

    Args:
        text: The pyproject.toml contents.

    Yields:
        One (name, constraint) per dependency found.
    """
    section = ""
    in_table = False
    array = _ARRAY_CLOSED

    for raw in text.splitlines():
        line = raw.strip()

        if array != _ARRAY_CLOSED:
            array, entries = _continue_array(array, line)
            yield from entries
            continue

        if line.startswith("["):
            section = line.strip("[]").lower()
            in_table = _is_watched_table(section)
            continue

        if not line or line.startswith("#"):
            continue

        opener = _ARRAY_ASSIGN.match(line)
        if opener is not None:
            array, entries = _open_array(section, opener.group("name").lower(), line)
            yield from entries
            continue

        if not in_table:
            continue
        match = _TABLE_LINE.match(line)
        if match is None or match.group("name") == _PYTHON:
            continue
        yield match.group("name"), match.group("spec")


def _fallback_dependencies(text: str) -> dict[str, str]:
    """A line reader, for hosts whose python3 predates tomllib.

    Less exact than the TOML reader and deliberately covers the same
    three shapes — the PEP 621 array, its optional-dependency groups,
    and Poetry's tables — so an old host degrades rather than going
    blind.

    Args:
        text: The pyproject.toml contents.

    Returns:
        Dependency name to constraint text.
    """
    found: dict[str, str] = {}
    for name, spec in _fallback_entries(text):
        found.setdefault(name, spec)
    return found


def declared_dependencies(text: str) -> dict[str, str]:
    """The dependencies a pyproject declares, name -> constraint text.

    Args:
        text: The pyproject.toml contents.

    Returns:
        Declared dependencies, empty when none parse.
    """
    document = _load_toml(text)
    if document is None:
        return _fallback_dependencies(text)
    return _from_document(document)


def manifest_key(root: Path, manifest: Path) -> str | None:
    """How a manifest is identified in the snapshot.

    A repository holds more than one pyproject — this one holds nine —
    and they all used to write to a single snapshot. Editing a second
    manifest overwrote the first, and the next edit of the first then
    reported every one of its dependencies as newly added. Keying by
    path keeps them apart, and a manifest outside the project is not
    this project's business.

    Args:
        root: The project directory.
        manifest: The manifest that was edited.

    Returns:
        The key, or None when the manifest is outside the project.
    """
    try:
        return manifest.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return None


def snapshot_for(root: Path, key: str) -> dict[str, str] | None:
    """The last recorded state of one manifest.

    Args:
        root: The project directory.
        key: The manifest's key.

    Returns:
        Its dependencies as last recorded, or None when unrecorded.
    """
    document = read_json(root / SNAPSHOT_FILE)
    if not isinstance(document, dict):
        return None
    recorded = document.get(key)
    if not isinstance(recorded, dict):
        return None
    return {str(name): str(spec) for name, spec in recorded.items()}


def record_snapshot(root: Path, key: str, dependencies: dict[str, str]) -> None:
    """Record one manifest's state, leaving the others alone.

    Args:
        root: The project directory.
        key: The manifest's key.
        dependencies: Its dependencies as they now stand.
    """
    document = read_json(root / SNAPSHOT_FILE)
    # A flat {name: spec} document is the old single-manifest format.
    # It is dropped rather than migrated: which manifest it described
    # was never written down, so guessing would resurrect the very bug
    # this replaces.
    if not isinstance(document, dict) or not all(
        isinstance(value, dict) for value in document.values()
    ):
        document = {}
    document[key] = dependencies
    write_json(root / SNAPSHOT_FILE, document)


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
