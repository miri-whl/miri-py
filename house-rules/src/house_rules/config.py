"""The consumer's `house-rules.toml`: reading it, and rewriting its ceilings.

A repo keeps its settings in `house-rules.toml` at its root:

```toml
paths = ["src"]                      # what `check` scans
exclude = ["**/_generated.py"]       # passed to ast-grep as --globs '!<glob>'
local-rules = [".house-rules/rules"]  # this repo's own rule directories
off = []                             # shipped rules this repo turns off

[ceilings]                           # written by `house-rules baseline`
some-rule = { count = 3, revision = 1 }

[complexity]                         # turns on the rule complex-function
threshold = 10

[exempt]                             # findings dropped before counting
some-rule = ["src/boundary.py"]

[hooks]
stop-also = ["poetry run mypy src"]  # run by `hook stop` after `check`

[serena]                             # the answer `serena check` expects
method = "Report/render"
file = "src/app/report.py"
caller = "src/app/cli.py"
```

A repo with no file gets the defaults: the whole repo, no local rules and
no ceilings. The runner rewrites only the `[ceilings]` table, line by
line, so the rest of the file keeps its comments.
"""

from __future__ import annotations

import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Final

from house_rules.constants import (
    CONFIG_DIR,
    CONFIG_FILE,
    CURRENT_DIR,
    DEFAULT_PATHS,
    GIT_DIR,
    GITIGNORE_FILE,
    LEGACY_GITIGNORE,
    LEGACY_SGCONFIG_HEADER,
    PATH_SEPARATOR,
    SGCONFIG_FILE,
    TEXT_ENCODING,
    CeilingKey,
    ComplexityKey,
    ConfigKey,
    HooksKey,
    SerenaKey,
)
from house_rules.jsonio import Node

_KNOWN_KEYS: Final[frozenset[str]] = frozenset(ConfigKey)
#: How a glob's wildcards read as a regular expression. `**/` may also match
#: no folder at all, so `**/x.py` matches `x.py` at the root.
_ANY_FOLDERS: Final[str] = "**/"
_ANY_FOLDERS_PATTERN: Final[str] = "(?:.*/)?"
_ANYTHING: Final[str] = "**"
_ANYTHING_PATTERN: Final[str] = ".*"
_WILDCARDS: Final[Mapping[str, str]] = {"*": "[^/]*", "?": "[^/]"}
_TABLE_HEADER: Final[re.Pattern[str]] = re.compile(r"^\s*\[")
_CEILINGS_HEADER: Final[re.Pattern[str]] = re.compile(
    rf"^\s*\[\s*{ConfigKey.CEILINGS}\s*\]\s*(#.*)?$"
)
_CEILING_ENTRY: Final[re.Pattern[str]] = re.compile(
    r"^(?P<id>[A-Za-z0-9_-]+)\s*=\s*\{[^}]*\}(?P<rest>\s*(#.*)?)$"
)


class ConfigError(Exception):
    """`house-rules.toml` can't be read, or can't be rewritten safely."""


@dataclass(frozen=True)
class Ceiling:
    """The most findings a rule may have, and the revision they were counted at.

    Attributes:
        count: The ceiling.
        revision: The rule's revision when the count was taken.
    """

    count: int
    revision: int

    def toml(self) -> str:
        """Write the entry's value as the inline table the file holds.

        Returns:
            The value, such as `{ count = 3, revision = 1 }`.
        """
        return (
            f"{{ {CeilingKey.COUNT} = {self.count}, "
            f"{CeilingKey.REVISION} = {self.revision} }}"
        )


@dataclass(frozen=True)
class KnownCall:
    """A call the repo knows of, which a working Serena must find.

    Attributes:
        method: The method, as `Class/method`.
        file: The file that defines it, relative to the root.
        caller: Another file that calls it, relative to the root.
    """

    method: str
    file: str
    caller: str


@dataclass(frozen=True)
class Settings:
    """What one repo's `house-rules.toml` says, or the defaults without one.

    Attributes:
        root: The repo root: the folder that holds the file, or would.
        paths: What `check` scans, relative to the root.
        exclude: Globs whose files no scan reads.
        local_rules: The repo's own rule directories, relative to the root.
        off: Shipped rule ids the repo turns off.
        ceilings: Each rule's ceiling, by id.
        exempt: Paths or globs whose findings each rule leaves out, by id.
        stop_also: Commands `hook stop` runs after `check`.
        known_call: The call `serena check` asks about, or None.
        complexity: The complexity above which a function counts, or None when
            the repo doesn't count them.
    """

    root: Path
    paths: tuple[str, ...] = DEFAULT_PATHS
    exclude: tuple[str, ...] = ()
    local_rules: tuple[str, ...] = ()
    off: frozenset[str] = frozenset()
    ceilings: Mapping[str, Ceiling] = field(default_factory=dict)
    exempt: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    stop_also: tuple[str, ...] = ()
    known_call: KnownCall | None = None
    complexity: int | None = None

    @property
    def file(self) -> Path:
        """The settings file's path, whether it exists or not.

        Returns:
            `<root>/house-rules.toml`.
        """
        return self.root / CONFIG_FILE

    def ceiling(self, rule_id: str) -> Ceiling | None:
        """The recorded ceiling for one rule.

        Args:
            rule_id: The rule's id.

        Returns:
            Its ceiling, or None when the file records none.
        """
        return self.ceilings.get(rule_id)

    def is_exempt(self, rule_id: str, path: str) -> bool:
        """Whether a finding at this path is left out of the rule's count.

        Args:
            rule_id: The rule's id.
            path: The finding's path, relative to the root.

        Returns:
            True when an `[exempt]` entry for the rule matches the path.
        """
        patterns = self.exempt.get(rule_id, ())
        return any(matches(path, pattern) for pattern in patterns)

    def is_excluded(self, path: str) -> bool:
        """Whether an `exclude` glob drops this path from every scan.

        Args:
            path: A path relative to the root.

        Returns:
            True when an `exclude` glob matches it.
        """
        return any(matches(path, pattern) for pattern in self.exclude)

    def is_scanned(self, path: str) -> bool:
        """Whether a path lies under the configured paths and is not excluded.

        Args:
            path: A path relative to the root.

        Returns:
            True when `check` would read the file.
        """
        return not self.is_excluded(path) and any(
            is_under(path, scanned) for scanned in self.paths
        )


def is_under(path: str, folder: str) -> bool:
    """Whether a relative path is the folder or lies inside it.

    Args:
        path: A path relative to the root, with forward slashes.
        folder: A configured path relative to the root.

    Returns:
        True when the path is inside the folder; `.` holds everything.
    """
    folder = folder.strip(PATH_SEPARATOR)
    if folder in ("", CURRENT_DIR):
        return True
    return path == folder or path.startswith(folder + PATH_SEPARATOR)


def matches(path: str, pattern: str) -> bool:
    """Match a relative path against a gitignore-style glob.

    `**` crosses folders and `*` does not. A pattern with no slash matches a
    name at any depth. A pattern that matches a folder matches every path
    inside it.

    Args:
        path: A path relative to the root, with forward slashes.
        pattern: The glob.

    Returns:
        True when the pattern matches the path or one of its folders.
    """
    compiled = _glob_regex(pattern)
    parts = path.split(PATH_SEPARATOR)
    prefixes = (PATH_SEPARATOR.join(parts[: end + 1]) for end in range(len(parts)))
    return any(compiled.fullmatch(prefix) for prefix in prefixes)


@lru_cache(maxsize=256)
def _glob_regex(pattern: str) -> re.Pattern[str]:
    """Translate a gitignore-style glob into a regular expression.

    Args:
        pattern: The glob.

    Returns:
        A pattern for `fullmatch` against a relative path.
    """
    floating = PATH_SEPARATOR not in pattern.strip(PATH_SEPARATOR)
    body = pattern.strip(PATH_SEPARATOR)
    out: list[str] = [_ANY_FOLDERS_PATTERN] if floating else []
    index = 0
    while index < len(body):
        if body.startswith(_ANY_FOLDERS, index):
            out.append(_ANY_FOLDERS_PATTERN)
            index += len(_ANY_FOLDERS)
            continue
        if body.startswith(_ANYTHING, index):
            out.append(_ANYTHING_PATTERN)
            index += len(_ANYTHING)
            continue
        char = body[index]
        out.append(_WILDCARDS.get(char, re.escape(char)))
        index += 1
    return re.compile("".join(out))


def find_root(start: Path) -> Path:
    """Find the repo root above a folder.

    Args:
        start: Where to look from, usually the working directory.

    Returns:
        The nearest folder holding `house-rules.toml`; failing that, the
        nearest holding `.git`; failing that, `start` itself.
    """
    start = start.resolve()
    chain = (start, *start.parents)
    for marker in (CONFIG_FILE, GIT_DIR):
        found = next((folder for folder in chain if (folder / marker).exists()), None)
        if found is not None:
            return found
    return start


def load_settings(root: Path) -> Settings:
    """Read `house-rules.toml` at a repo root.

    Args:
        root: The repo root.

    Returns:
        Its settings, or the defaults when the file doesn't exist.

    Raises:
        ConfigError: The file isn't valid TOML, holds an unknown key, or
            holds a value of the wrong shape.
    """
    path = root / CONFIG_FILE
    if not path.is_file():
        return Settings(root=root)
    try:
        table = Node(tomllib.loads(path.read_text(encoding=TEXT_ENCODING)))
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"{CONFIG_FILE}: {error}") from error
    unknown = sorted(set(table.named()) - _KNOWN_KEYS)
    if unknown:
        raise ConfigError(f"{CONFIG_FILE}: unknown key(s) {', '.join(unknown)}")
    hooks = _table(table, ConfigKey.HOOKS)
    paths = _strings(table, ConfigKey.PATHS, DEFAULT_PATHS)
    for scanned in paths:
        if not (root / scanned).exists():
            raise ConfigError(
                f"{CONFIG_FILE}: {ConfigKey.PATHS} names {scanned}, "
                "which does not exist"
            )
    return Settings(
        root=root,
        paths=paths,
        exclude=_strings(table, ConfigKey.EXCLUDE),
        local_rules=_strings(table, ConfigKey.LOCAL_RULES),
        off=frozenset(_strings(table, ConfigKey.OFF)),
        ceilings=_ceilings(_table(table, ConfigKey.CEILINGS)),
        exempt={
            rule_id: _texts(value, f"{ConfigKey.EXEMPT}.{rule_id}")
            for rule_id, value in _table(table, ConfigKey.EXEMPT).named().items()
        },
        stop_also=_strings(hooks, HooksKey.STOP_ALSO),
        known_call=_known_call(root, _table(table, ConfigKey.SERENA)),
        complexity=_threshold(table),
    )


def _threshold(table: Node) -> int | None:
    """Read the `[complexity]` table.

    Args:
        table: The parsed file.

    Returns:
        The threshold, or None without the table.

    Raises:
        ConfigError: The table holds anything but a whole number of 1 or more.
    """
    if table.at(ConfigKey.COMPLEXITY).is_empty:
        return None
    given = _table(table, ConfigKey.COMPLEXITY)
    threshold = given.at(ComplexityKey.THRESHOLD)
    if set(given.named()) == set(ComplexityKey) and threshold.is_count:
        limit = threshold.number()
        if limit > 0:
            return limit
    raise ConfigError(
        f"{CONFIG_FILE}: [{ConfigKey.COMPLEXITY}] needs "
        f"{ComplexityKey.THRESHOLD} = <a whole number, 1 or more>, and nothing else"
    )


def _known_call(root: Path, table: Node) -> KnownCall | None:
    """Read the `[serena]` table.

    Args:
        root: The repo root.
        table: The parsed table, empty when the file has none.

    Returns:
        The call it names, or None without a table.

    Raises:
        ConfigError: A key is missing, unknown or not text, or a file it names
            doesn't exist.
    """
    given = table.named()
    if not given:
        return None
    if set(given) != set(SerenaKey):
        raise ConfigError(
            f"{CONFIG_FILE}: [{ConfigKey.SERENA}] needs {', '.join(SerenaKey)}, "
            "and nothing else"
        )
    if not all(value.is_text for value in given.values()):
        raise ConfigError(
            f"{CONFIG_FILE}: {ConfigKey.SERENA} must be a list of strings"
        )
    known = KnownCall(
        method=given[SerenaKey.METHOD].text(),
        file=given[SerenaKey.FILE].text(),
        caller=given[SerenaKey.CALLER].text(),
    )
    missing = [
        path for path in (known.file, known.caller) if not (root / path).is_file()
    ]
    if missing:
        raise ConfigError(
            f"{CONFIG_FILE}: [{ConfigKey.SERENA}] names {missing[0]}, "
            "which does not exist"
        )
    return known


def _table(table: Node, key: str) -> Node:
    """Read a sub-table, empty when it's missing.

    Args:
        table: The parsed file.
        key: The sub-table's key.

    Returns:
        The sub-table.

    Raises:
        ConfigError: The key holds something other than a table.
    """
    found = table.at(key)
    if found.is_empty or found.is_object:
        return found
    raise ConfigError(f"{CONFIG_FILE}: [{key}] must be a table")


def _strings(table: Node, key: str, default: tuple[str, ...] = ()) -> tuple[str, ...]:
    """Read a key that holds a list of strings.

    Args:
        table: The table it is in.
        key: The key.
        default: What a table without the key means.

    Returns:
        The strings, in order.

    Raises:
        ConfigError: The value isn't a list of strings.
    """
    value = table.at(key)
    return default if value.is_empty else _texts(value, key)


def _texts(value: Node, key: str) -> tuple[str, ...]:
    """Read a list of strings.

    Args:
        value: The parsed value.
        key: Its key, for the message.

    Returns:
        The strings, in order.

    Raises:
        ConfigError: The value isn't a list of strings.
    """
    items = value.each()
    if not value.is_list or not all(item.is_text for item in items):
        raise ConfigError(f"{CONFIG_FILE}: {key} must be a list of strings")
    return tuple(item.text() for item in items)


def _ceilings(table: Node) -> dict[str, Ceiling]:
    """Read the `[ceilings]` table.

    Args:
        table: The parsed table.

    Returns:
        Each rule's ceiling, by id.

    Raises:
        ConfigError: An entry isn't `{ count = <int>, revision = <int> }`.
    """
    ceilings: dict[str, Ceiling] = {}
    for rule_id, entry in table.named().items():
        if set(entry.named()) != set(CeilingKey):
            raise ConfigError(
                f"{CONFIG_FILE}: ceilings.{rule_id} must be "
                f"{{ {CeilingKey.COUNT} = <n>, {CeilingKey.REVISION} = <n> }}"
            )
        count, revision = entry.at(CeilingKey.COUNT), entry.at(CeilingKey.REVISION)
        if not count.is_count or not revision.is_count:
            raise ConfigError(
                f"{CONFIG_FILE}: ceilings.{rule_id} needs whole numbers, 0 or more"
            )
        ceilings[rule_id] = Ceiling(count=count.number(), revision=revision.number())
    return ceilings


def update_ceilings(path: Path, updates: Mapping[str, Ceiling]) -> None:
    """Write new ceilings into the file, leaving every other line as it was.

    An entry already in `[ceilings]` is rewritten in place and keeps its
    trailing comment. A new entry goes after the table's last entry. A file
    with no `[ceilings]` table gets one at its end, and a missing file is
    created.

    Args:
        path: The settings file.
        updates: The ceilings to write, by rule id.

    Raises:
        ConfigError: The rewritten file doesn't read back as written, for
            example because the table was written in a form this rewrite
            doesn't edit.
    """
    text = path.read_text(encoding=TEXT_ENCODING) if path.is_file() else ""
    lines = text.splitlines()
    header = next(
        (index for index, line in enumerate(lines) if _CEILINGS_HEADER.match(line)),
        None,
    )
    if header is None:
        if lines and lines[-1].strip():
            lines.append("")
        lines.append(f"[{ConfigKey.CEILINGS}]")
        header = len(lines) - 1
    lines = _rewrite_table(lines, header, updates)
    rewritten = "\n".join(lines) + "\n"
    try:
        readback = _ceilings(Node(tomllib.loads(rewritten)).at(ConfigKey.CEILINGS))
    except (tomllib.TOMLDecodeError, ConfigError) as error:
        raise ConfigError(
            f"{CONFIG_FILE}: rewriting [{ConfigKey.CEILINGS}] failed: {error}"
        ) from error
    wrong = sorted(key for key, value in updates.items() if readback.get(key) != value)
    if wrong:
        raise ConfigError(
            f"{CONFIG_FILE}: could not rewrite {', '.join(wrong)}; keep "
            f"[{ConfigKey.CEILINGS}] as one `id = {{ ... }}` line per rule"
        )
    path.write_text(rewritten, encoding=TEXT_ENCODING)


def _rewrite_table(
    lines: list[str], header: int, updates: Mapping[str, Ceiling]
) -> list[str]:
    """Rewrite the entries of the `[ceilings]` table that starts at `header`.

    Args:
        lines: The file's lines.
        header: The index of the `[ceilings]` line.
        updates: The ceilings to write, by rule id.

    Returns:
        The file's lines with the table rewritten.
    """
    end = next(
        (
            index
            for index in range(header + 1, len(lines))
            if _TABLE_HEADER.match(lines[index])
        ),
        len(lines),
    )
    body = list(lines[header + 1 : end])
    pending = dict(updates)
    last_entry = -1
    for index, line in enumerate(body):
        entry = _CEILING_ENTRY.match(line)
        if entry is None:
            continue
        last_entry = index
        rule_id = entry["id"]
        if rule_id not in pending:
            continue
        body[index] = f"{rule_id} = {pending.pop(rule_id).toml()}{entry['rest']}"
    added = [f"{rule_id} = {pending[rule_id].toml()}" for rule_id in sorted(pending)]
    body[last_entry + 1 : last_entry + 1] = added
    return [*lines[: header + 1], *body, *lines[end:]]


def leftover_files(root: Path) -> tuple[Path, ...]:
    """The files house-rules 0.1.0's `config` left in `.house-rules/`.

    0.1.0 wrote a `.gitignore` holding only `*`, which hides the whole folder
    from git, including rules a repo commits there, and a merged
    `sgconfig.yml` where a repo now keeps its own. A file is a leftover only
    when its text is exactly what 0.1.0 wrote, so one a person wrote stays.

    Args:
        root: The repo root.

    Returns:
        The leftovers that exist, the `.gitignore` first.
    """
    folder = root / CONFIG_DIR
    ignore, sgconfig = folder / GITIGNORE_FILE, folder / SGCONFIG_FILE
    found: list[Path] = []
    if ignore.is_file() and ignore.read_text(TEXT_ENCODING) == LEGACY_GITIGNORE:
        found.append(ignore)
    if sgconfig.is_file() and sgconfig.read_text(TEXT_ENCODING).startswith(
        LEGACY_SGCONFIG_HEADER
    ):
        found.append(sgconfig)
    return tuple(found)
