"""The names, keys and fixed values the runner shares.

Every literal the runner compares or writes lives here, so a key in the
consumer's file or in ast-grep's JSON is spelled once.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Final

#: The distribution and import names.
DIST_NAME: Final[str] = "house-rules"
PACKAGE_NAME: Final[str] = "house_rules"
UNKNOWN_VERSION: Final[str] = "unknown"
#: The extra that installs what `refactor` needs: click and Pyrefly.
REFACTOR_EXTRA: Final[str] = "refactor"
#: The extra that installs what `serena` needs: click and PyYAML.
SERENA_EXTRA: Final[str] = "serena"

#: Files and folders.
CONFIG_FILE: Final[str] = "house-rules.toml"
#: The repo's house-rules folder. A repo with rules of its own commits them
#: here, in `rules/` beside their tests in `rule-tests/`; `config` writes its
#: output into `build/`, which ignores itself.
CONFIG_DIR: Final[str] = ".house-rules"
BUILD_DIR: Final[str] = "build"
SGCONFIG_FILE: Final[str] = "sgconfig.yml"
MANIFEST_FILE: Final[str] = "manifest.json"
RULES_DIR: Final[str] = "rules"
#: Holds the rule that finds functions for the runner to measure, and its id. It
#: is no part of the manifest, because a repo without a `[complexity]` table
#: doesn't have it.
MEASURED_DIR: Final[str] = "measured"
COMPLEX_FUNCTION: Final[str] = "complex-function"
#: The guide the wheel ships, and in it each shipped rule's page and drawing:
#: `docs/rules/<id>.md` and `docs/rules/<id>.svg`.
DOCS_DIR: Final[str] = "docs"
PAGE_SUFFIX: Final[str] = ".md"
PYTHON_SUFFIX: Final[str] = ".py"
DRAWING_SUFFIX: Final[str] = ".svg"
#: What a rule id may hold, so an id can't name a path outside the folders.
RULE_ID_PATTERN: Final[str] = r"[A-Za-z0-9][A-Za-z0-9_-]*"
GIT_DIR: Final[str] = ".git"
GITIGNORE_FILE: Final[str] = ".gitignore"
#: The `.gitignore` that keeps `build/` out of git, named so a later version
#: can tell it wrote the file.
BUILD_GITIGNORE: Final[str] = (
    "# Written by house-rules config. This folder ignores itself.\n*\n"
)
#: What house-rules 0.1.0's `config` left in `.house-rules/` itself: a bare
#: `*` that hides the whole folder from git, and a merged config that opens
#: with this line. 0.1.1 writes into `build/`, and `config` removes these.
LEGACY_GITIGNORE: Final[str] = "*\n"
LEGACY_SGCONFIG_HEADER: Final[str] = "# Written by `house-rules config`;"
RULE_SUFFIXES: Final[frozenset[str]] = frozenset({".yml", ".yaml"})
TEXT_ENCODING: Final[str] = "utf-8"
JSON_INDENT: Final[int] = 2

#: The ast-grep command, called by this name only: the wheel also installs
#: `sg`, which on Linux is shadow-utils' command.
AST_GREP: Final[str] = "ast-grep"
#: ast-grep's suppression comment, and a word of the same length that
#: replaces it when the runner needs the findings a comment hides. Equal
#: lengths keep every line and column where it was.
IGNORE_TOKEN: Final[str] = "ast-grep-ignore"
IGNORE_NEUTRAL: Final[str] = "house-rules-off"
#: The scan exit codes that mean ast-grep ran: 0 with no error-level
#: finding, 1 with one. Any other code is ast-grep's own failure.
SCAN_EXIT_CODES: Final[frozenset[int]] = frozenset({0, 1})
#: The line `--inspect entity` writes for each file it scanned.
INSPECT_FILE_PREFIX: Final[str] = "sg: entity|file|"
INSPECT_FILE_SUFFIX: Final[str] = ": language="

#: The paths a repo with no `paths` key is scanned at.
DEFAULT_PATHS: Final[tuple[str, ...]] = (".",)
CURRENT_DIR: Final[str] = "."
PATH_SEPARATOR: Final[str] = "/"
#: A rule whose YAML names no revision starts at this one.
FIRST_REVISION: Final[int] = 1
#: ast-grep's severity for a rule that names none.
DEFAULT_SEVERITY: Final[str] = "hint"

#: Exit codes.
EXIT_OK: Final[int] = 0
EXIT_FAILED: Final[int] = 1
EXIT_ERROR: Final[int] = 2
#: Claude Code reads exit 2 from a hook as "hand stderr back to the agent".
HOOK_BLOCK: Final[int] = 2

#: How many lines of a failing stop-also command's output the stop hook
#: repeats.
STOP_TAIL_LINES: Final[int] = 6

#: The command a missing or stale ceiling names.
BASELINE_COMMAND: Final[str] = "house-rules baseline"
#: The command that prints a rule's page, which a failing check names.
RULE_PAGE_COMMAND: Final[str] = "house-rules rules"
#: How a report writes a rule with no ceiling, and the count of one that is
#: off.
NO_CEILING_TEXT: Final[str] = "none"
NOT_COUNTED_TEXT: Final[str] = "-"
#: The title of every GitHub annotation the runner writes.
ANNOTATION_TITLE: Final[str] = "house-rules"


class Origin(StrEnum):
    """Where a rule comes from."""

    SHIPPED = "shipped"
    LOCAL = "local"


class OutputFormat(StrEnum):
    """How `check` prints its report."""

    TEXT = "text"
    GITHUB = "github"
    JSON = "json"


class Command(StrEnum):
    """The runner's commands."""

    CHECK = "check"
    BASELINE = "baseline"
    RULES = "rules"
    CONFIG = "config"
    HOOK = "hook"
    REFACTOR = "refactor"
    SERENA = "serena"


class HookMode(StrEnum):
    """The two Claude Code hooks."""

    EDIT = "edit"
    STOP = "stop"


class ConfigKey(StrEnum):
    """The keys of the consumer's `house-rules.toml`."""

    PATHS = "paths"
    EXCLUDE = "exclude"
    LOCAL_RULES = "local-rules"
    OFF = "off"
    CEILINGS = "ceilings"
    COMPLEXITY = "complexity"
    EXEMPT = "exempt"
    HOOKS = "hooks"
    SERENA = "serena"


class CeilingKey(StrEnum):
    """The keys of one entry in the `[ceilings]` table."""

    COUNT = "count"
    REVISION = "revision"


class ComplexityKey(StrEnum):
    """The keys of the `[complexity]` table."""

    THRESHOLD = "threshold"


class HooksKey(StrEnum):
    """The keys of the `[hooks]` table."""

    STOP_ALSO = "stop-also"


class SerenaKey(StrEnum):
    """The keys of the `[serena]` table."""

    METHOD = "method"
    FILE = "file"
    CALLER = "caller"


class ManifestKey(StrEnum):
    """The keys of `manifest.json`."""

    RULES = "rules"
    ID = "id"
    REVISION = "revision"
    SEVERITY = "severity"
    REPLACES = "replaces"


class MatchKey(StrEnum):
    """The keys the runner reads from one match in ast-grep's JSON."""

    RULE_ID = "ruleId"
    FILE = "file"
    RANGE = "range"
    START = "start"
    END = "end"
    LINE = "line"
    COLUMN = "column"
    MESSAGE = "message"
    SEVERITY = "severity"
    TEXT = "text"


#: How recently a file was written to count as edited by a tool call that
#: names no file. Longer than one edit takes, short enough to leave out
#: earlier work in the same tree.
JUST_EDITED_SECONDS: Final[int] = 60


class PayloadKey(StrEnum):
    """The keys the hooks read from Claude Code's JSON on stdin."""

    CWD = "cwd"
    TOOL_INPUT = "tool_input"
    FILE_PATH = "file_path"
    STOP_HOOK_ACTIVE = "stop_hook_active"
    SYSTEM_MESSAGE = "systemMessage"


class Verdict(StrEnum):
    """What `check` concludes about one rule."""

    WITHIN = "within-ceiling"
    OVER = "over-ceiling"
    NO_CEILING = "no-ceiling"
    STALE = "stale-revision"
    OFF = "off"

    @property
    def fails(self) -> bool:
        """Whether it fails the check.

        Returns:
            True for a count over its ceiling, and for a ceiling that is missing
            or was counted at another revision.
        """
        return self in (Verdict.OVER, Verdict.NO_CEILING, Verdict.STALE)


class AnnotationLevel(StrEnum):
    """The GitHub Actions annotation levels the runner writes."""

    ERROR = "error"
    NOTICE = "notice"


class AnnotationKey(StrEnum):
    """The properties of a GitHub Actions annotation."""

    FILE = "file"
    LINE = "line"
    COLUMN = "col"
    END_LINE = "endLine"
    TITLE = "title"
