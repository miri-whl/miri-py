"""The rules a repo sees: the shipped ones, and the repo's own.

The shipped rules are listed in `manifest.json`, so the runner reads their
ids, revisions and severities without a YAML library. A repo's local rules
are read line by line for the same few keys, and keep the shipped layout:
one rule per file, the file named for its id.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Final

from house_rules.config import ConfigError, Settings
from house_rules.constants import (
    DEFAULT_SEVERITY,
    DOCS_DIR,
    FIRST_REVISION,
    MANIFEST_FILE,
    MEASURED_DIR,
    PAGE_SUFFIX,
    RULE_ID_PATTERN,
    RULE_SUFFIXES,
    RULES_DIR,
    TEXT_ENCODING,
    ManifestKey,
    Origin,
)
from house_rules.jsonio import Node, ToolError, decode

_DOCUMENT_SEPARATOR: Final[str] = "---"
_RULE_ID: Final[re.Pattern[str]] = re.compile(
    r"^id:\s*['\"]?(?P<value>[\w.-]+)['\"]?\s*(#.*)?$", re.MULTILINE
)
_RULE_SEVERITY: Final[re.Pattern[str]] = re.compile(
    r"^severity:\s*['\"]?(?P<value>\w+)", re.MULTILINE
)
_RULE_REVISION: Final[re.Pattern[str]] = re.compile(r"\brevision:\s*(?P<value>\d+)")


@dataclass(frozen=True)
class Rule:
    """One rule the runner knows.

    Attributes:
        id: The rule's id, equal to its file name.
        origin: Shipped in the wheel, or the repo's own.
        revision: Raised when the rule starts finding more.
        severity: The severity its YAML gives.
        replaces: What the rule took over, from the manifest.
    """

    id: str
    origin: Origin
    revision: int
    severity: str
    replaces: str = ""


@dataclass(frozen=True)
class RuleSet:
    """Every rule a repo sees, and which of them are off.

    Attributes:
        rules: Shipped rules first, then local ones, each sorted by id.
        rule_dirs: The folders ast-grep reads them from.
        off: The ids the repo turned off.
        complexity: The complexity above which the rule `complex-function`
            counts a function; None when the repo doesn't have that rule.
    """

    rules: tuple[Rule, ...]
    rule_dirs: tuple[Path, ...]
    off: frozenset[str]
    complexity: int | None = None

    @property
    def scan_dirs(self) -> tuple[Path, ...]:
        """The folders a scan reads.

        `rule_dirs` is what an editor can use. It leaves out the rule that finds
        functions to measure, which ast-grep alone would report on every one.

        Returns:
            The rule folders, with that rule's own when the repo has it.
        """
        if self.complexity is None:
            return self.rule_dirs
        return (*self.rule_dirs, Path(__file__).resolve().parent / MEASURED_DIR)

    @property
    def active(self) -> tuple[Rule, ...]:
        """The rules that are on.

        Returns:
            Every rule not named in `off`.
        """
        return tuple(rule for rule in self.rules if rule.id not in self.off)

    def get(self, rule_id: str) -> Rule | None:
        """Look a rule up by id.

        Args:
            rule_id: The id.

        Returns:
            The rule, or None when no rule has the id.
        """
        return next((rule for rule in self.rules if rule.id == rule_id), None)


def shipped_dir() -> Path:
    """The folder the wheel installed the runner and its rules into.

    Returns:
        The `house_rules` package folder.
    """
    return Path(__file__).resolve().parent


def rule_page(rule_id: str) -> Path | None:
    """The guide page the wheel ships for a rule.

    Args:
        rule_id: The rule's id, as `require_rule_id` accepts it.

    Returns:
        `docs/rules/<id>.md` in the installed package, or None when the rule
        has no page there, as a local rule hasn't. An id the manifest doesn't
        list gets None, so the folder's README is never taken for a rule.

    Raises:
        ConfigError: The shipped manifest can't be read.
    """
    shipped = {rule.id for rule in read_manifest(shipped_dir() / MANIFEST_FILE)}
    if rule_id not in shipped:
        return None
    page = shipped_dir() / DOCS_DIR / RULES_DIR / f"{rule_id}{PAGE_SUFFIX}"
    return page if page.is_file() else None


def rule_file(rule_set: RuleSet, rule_id: str) -> Path | None:
    """The YAML file a rule is read from.

    Args:
        rule_set: The rules the repo sees.
        rule_id: The rule's id, as `require_rule_id` accepts it.

    Returns:
        The first `<id>.yml` or `<id>.yaml` in the rule folders, shipped first;
        None when no folder holds one.
    """
    for folder in rule_set.scan_dirs:
        for suffix in sorted(RULE_SUFFIXES):
            path = folder / f"{rule_id}{suffix}"
            if path.is_file():
                return path
    return None


def require_rule_id(rule_id: str) -> str:
    """Accept a rule id only if it can't name a path of its own.

    Args:
        rule_id: The id a person typed.

    Returns:
        The id.

    Raises:
        ConfigError: The id holds a character no rule id has, such as `/`.
    """
    if re.fullmatch(RULE_ID_PATTERN, rule_id) is None:
        raise ConfigError(f"{rule_id!r} isn't a rule id")
    return rule_id


def load_rule_set(settings: Settings) -> RuleSet:
    """Gather the shipped rules and the repo's local ones.

    Args:
        settings: The repo's settings.

    Returns:
        Every rule, with the folders that hold them.

    Raises:
        ConfigError: A local folder is missing, a local rule breaks the
            one-rule-per-file layout, two rules share an id, or `off` names a
            rule that doesn't exist.
    """
    package = shipped_dir()
    shipped = read_manifest(package / MANIFEST_FILE)
    if settings.complexity is not None:
        measured = read_local_rules(Path(__file__).resolve().parent / MEASURED_DIR)
        shipped = (*shipped, *(replace(one, origin=Origin.SHIPPED) for one in measured))
    rule_dirs = [package / RULES_DIR] if (package / RULES_DIR).is_dir() else []
    local: list[Rule] = []
    for name in settings.local_rules:
        folder = (settings.root / name).resolve()
        if not folder.is_dir():
            raise ConfigError(f"local-rules names {name}, which is not a folder")
        rule_dirs.append(folder)
        local.extend(read_local_rules(folder))
    shipped_ids = {rule.id for rule in shipped}
    seen: set[str] = set()
    for rule in local:
        if rule.id in shipped_ids:
            raise ConfigError(
                f"local rule {rule.id} has a shipped rule's id; turn the shipped "
                "one off and give yours a new id"
            )
        if rule.id in seen:
            raise ConfigError(f"two local rules have the id {rule.id}")
        seen.add(rule.id)
    rules = (*shipped, *sorted(local, key=lambda rule: rule.id))
    unknown = sorted(settings.off - {rule.id for rule in rules})
    if unknown:
        raise ConfigError(f"off names no rule: {', '.join(unknown)}")
    return RuleSet(
        rules=rules,
        rule_dirs=tuple(rule_dirs),
        off=settings.off,
        complexity=settings.complexity,
    )


def read_manifest(path: Path) -> tuple[Rule, ...]:
    """Read the shipped rules from `manifest.json`.

    Args:
        path: The manifest.

    Returns:
        The shipped rules, sorted by id.

    Raises:
        ConfigError: The manifest is missing or malformed.
    """
    try:
        document = decode(path.read_text(encoding=TEXT_ENCODING))
    except (OSError, ValueError, ToolError) as error:
        raise ConfigError(f"{MANIFEST_FILE} can't be read: {error}") from error
    entries = document.at(ManifestKey.RULES)
    if not entries.is_list:
        raise ConfigError(f"{MANIFEST_FILE} needs a `{ManifestKey.RULES}` list")
    rules = [_manifest_rule(entry) for entry in entries.each()]
    return tuple(sorted(rules, key=lambda rule: rule.id))


def _manifest_rule(entry: Node) -> Rule:
    """Read one manifest entry.

    Args:
        entry: The parsed entry.

    Returns:
        The rule it describes.

    Raises:
        ConfigError: The entry lacks a field or has one of the wrong type.
    """
    if not entry.is_object:
        raise ConfigError(f"{MANIFEST_FILE}: each rule must be an object")
    rule_id, revision = entry.at(ManifestKey.ID), entry.at(ManifestKey.REVISION)
    severity, replaces = entry.at(ManifestKey.SEVERITY), entry.at(ManifestKey.REPLACES)
    if not rule_id.is_text or not revision.is_count:
        raise ConfigError(f"{MANIFEST_FILE}: a rule needs a string id and int revision")
    if not severity.is_text or not (replaces.is_empty or replaces.is_text):
        raise ConfigError(
            f"{MANIFEST_FILE}: {rule_id.text()} needs string severity, replaces"
        )
    return Rule(
        id=rule_id.text(),
        origin=Origin.SHIPPED,
        revision=revision.number(),
        severity=severity.text(),
        replaces=replaces.text(default=""),
    )


def read_local_rules(folder: Path) -> list[Rule]:
    """Read the repo's own rules from one folder.

    The runner depends on nothing but ast-grep, so it reads the few top-level
    keys it needs line by line instead of parsing the YAML. A local rule
    keeps the shipped layout: one rule per file, the file named for its id.
    `metadata: {revision: N}` gives its revision, and 1 is the default.

    Args:
        folder: The folder.

    Returns:
        Its rules.

    Raises:
        ConfigError: A file holds several rules, names no id, or is named for
            another id.
    """
    rules: list[Rule] = []
    for path in sorted(folder.iterdir()):
        if path.suffix not in RULE_SUFFIXES:
            continue
        text = path.read_text(encoding=TEXT_ENCODING)
        if any(line.strip() == _DOCUMENT_SEPARATOR for line in text.splitlines()):
            raise ConfigError(f"{path}: keep one rule per file")
        found = _RULE_ID.search(text)
        if found is None:
            raise ConfigError(f"{path}: no top-level `id:`")
        if found["value"] != path.stem:
            raise ConfigError(f"{path}: name the file {found['value']}{path.suffix}")
        severity = _RULE_SEVERITY.search(text)
        revision = _RULE_REVISION.search(text)
        rules.append(
            Rule(
                id=found["value"],
                origin=Origin.LOCAL,
                revision=int(revision["value"]) if revision else FIRST_REVISION,
                severity=severity["value"] if severity else DEFAULT_SEVERITY,
            )
        )
    return rules
