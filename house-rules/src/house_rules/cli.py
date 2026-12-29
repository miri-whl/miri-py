"""The `house-rules` command.

- `check` scans, counts per rule, and fails above a ceiling, on a rule with
  no ceiling or a stale one, or on a bare ignore comment. `--base REF` lists
  and marks only the findings REF doesn't have, for CI on a pull request, and
  `--all` lists every finding that counts.
- `baseline [ID ...]` records today's count and revision as the ceiling.
- `rules` lists every rule: origin, on or off, ceiling, count, revision.
  `rules ID` prints one rule's page: why it exists, what it finds and how to
  fix a finding, from the guide the wheel ships, or a local rule's own file.
- `config` writes the merged sgconfig.yml into `.house-rules/build/` for the
  editor, and removes what 0.1.0's `config` left in `.house-rules/`.
- `hook edit` and `hook stop` are the Claude Code hooks (`house_rules.hooks`).
- `refactor` asks Pyrefly about the code and moves files, and `serena` sets
  Serena up. Each has a command line of its own, `cli` in its folder, because it
  needs an optional extra.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Final

from house_rules import package_version
from house_rules.catalog import load_rule_set, require_rule_id, rule_file, rule_page
from house_rules.check import (
    Report,
    RuleRow,
    evaluate,
    render_github,
    render_json,
    render_text,
    rule_rows,
    with_base,
)
from house_rules.config import (
    Ceiling,
    ConfigError,
    find_root,
    leftover_files,
    load_settings,
    update_ceilings,
)
from house_rules.constants import (
    AST_GREP,
    BUILD_DIR,
    BUILD_GITIGNORE,
    CONFIG_DIR,
    CONFIG_FILE,
    DIST_NAME,
    DRAWING_SUFFIX,
    EXIT_ERROR,
    EXIT_FAILED,
    EXIT_OK,
    GITIGNORE_FILE,
    NO_CEILING_TEXT,
    NOT_COUNTED_TEXT,
    REFACTOR_EXTRA,
    RULE_PAGE_COMMAND,
    SERENA_EXTRA,
    TEXT_ENCODING,
    Command,
    HookMode,
    OutputFormat,
)
from house_rules.history import GitError, new_since, require_commit
from house_rules.hooks import run_hook
from house_rules.scan import ScanError, scan_repo, write_sgconfig

#: Each format's printer, given the report and whether `--all` was passed.
#: The JSON holds every finding already, so it ignores `--all`.
_RENDERERS: Final[Mapping[OutputFormat, Callable[[Report, bool], str]]] = {
    OutputFormat.TEXT: lambda report, every: render_text(report, every=every),
    OutputFormat.GITHUB: lambda report, every: render_github(report, every=every),
    OutputFormat.JSON: lambda report, _every: render_json(report),
}
#: The commands with a command line of their own, and the extra each one needs.
_TOOLS: Final[Mapping[Command, str]] = {
    Command.REFACTOR: REFACTOR_EXTRA,
    Command.SERENA: SERENA_EXTRA,
}
#: What those extras install that the command lines import.
_EXTRA_MODULES: Final[frozenset[str]] = frozenset({"click", "yaml"})
_COLUMNS: Final[tuple[str, ...]] = (
    "RULE",
    "ORIGIN",
    "STATE",
    "CEILING",
    "COUNT",
    "REVISION",
)
_ON: Final[str] = "on"
_OFF: Final[str] = "off"
_COLUMN_GAP: Final[str] = "  "
_RULES_FOOTER: Final[str] = (
    f"For a rule's page, why it exists and how to fix a finding: "
    f"{RULE_PAGE_COMMAND} <id>"
)
_COMMENT_OPEN: Final[str] = "<!--"
_COMMENT_CLOSE: Final[str] = "-->"
_CONFIG_HEADER: Final[str] = (
    f"# Written by `{DIST_NAME} {Command.CONFIG}`; run it again instead of "
    "editing.\n# Point the editor's ast-grep extension, or `"
    f"{AST_GREP} run -c`, at this file.\n"
)


def _parser() -> argparse.ArgumentParser:
    """Build the command line.

    Returns:
        The parser.
    """
    parser = argparse.ArgumentParser(
        prog=DIST_NAME,
        description="Hold a repo's ast-grep house rules at per-rule ceilings.",
    )
    parser.add_argument("--version", action="version", version=package_version())
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser(Command.CHECK, help="scan and judge the ceilings")
    check.add_argument(
        "--format",
        choices=[str(choice) for choice in OutputFormat],
        default=str(OutputFormat.TEXT),
        help="text for people, github for CI annotations, json for scripts",
    )
    listing = check.add_mutually_exclusive_group()
    listing.add_argument(
        "--base",
        metavar="REF",
        help="list and mark only the findings REF's copy of their file lacks; "
        "the verdict stays the same (for CI on a pull request)",
    )
    listing.add_argument(
        "--all",
        action="store_true",
        dest="every",
        help="list every finding that counts, by file and line, not only those "
        "of the rules above their ceilings; the verdict stays the same",
    )
    baseline = commands.add_parser(
        Command.BASELINE, help=f"record today's counts as ceilings in {CONFIG_FILE}"
    )
    baseline.add_argument(
        "ids", nargs="*", help="the rules to record (default: those with none)"
    )
    rules = commands.add_parser(
        Command.RULES,
        help="list every rule and its standing, or print one rule's page",
    )
    rules.add_argument(
        "id",
        nargs="?",
        help="print this rule's page: why it exists, what it finds and how to "
        "fix a finding",
    )
    commands.add_parser(
        Command.CONFIG,
        help=f"write the merged sgconfig.yml into {CONFIG_DIR}/{BUILD_DIR}/",
    )
    hook = commands.add_parser(Command.HOOK, help="a Claude Code hook")
    hook.add_argument("mode", choices=[str(mode) for mode in HookMode])
    # Listed here for `--help`; `main` hands it over before this parser runs.
    commands.add_parser(
        Command.REFACTOR,
        help="rank where to refactor, find uses and unused names, or move a file "
        f"(needs the `{REFACTOR_EXTRA}` extra)",
    )
    commands.add_parser(
        Command.SERENA,
        help="set Serena up for a repo and a checkout "
        f"(needs the `{SERENA_EXTRA}` extra)",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line.

    Args:
        argv: The arguments; the process's own when None.

    Returns:
        0 when it passed, 1 when `check` failed, 2 on an error the runner
        could not get past. A hook returns 0 or 2 as Claude Code reads them.
    """
    given = list(sys.argv[1:] if argv is None else argv)
    tool = next((one for one in _TOOLS if given[:1] == [one]), None)
    if tool is not None:
        return _tool(tool, given[1:])
    arguments = _parser().parse_args(given)
    command = Command(arguments.command)
    if command is Command.HOOK:
        return _hook(HookMode(arguments.mode))
    try:
        if command is Command.CHECK:
            return _check(
                OutputFormat(arguments.format), arguments.base, bool(arguments.every)
            )
        if command is Command.BASELINE:
            return _baseline([str(rule_id) for rule_id in arguments.ids])
        if command is Command.RULES:
            if arguments.id is not None:
                return _rule_page(require_rule_id(str(arguments.id)))
            return _rules()
        return _config()
    except (ConfigError, GitError, ScanError) as error:
        print(f"{DIST_NAME}: {error}", file=sys.stderr)
        return EXIT_ERROR


def _tool(command: Command, arguments: list[str]) -> int:
    """Hand over to a tool's own command line, if its extra is installed.

    Args:
        command: The tool.
        arguments: What follows its name.

    Returns:
        Its exit code, or 2 when its extra is missing.
    """
    try:
        if command is Command.SERENA:
            from house_rules.serena.cli import run
        else:
            from house_rules.refactor.cli import run
    except ModuleNotFoundError as error:
        if error.name not in _EXTRA_MODULES:
            raise
        print(
            f"{DIST_NAME}: `{command}` needs an extra; install "
            f"{DIST_NAME}[{_TOOLS[command]}]",
            file=sys.stderr,
        )
        return EXIT_ERROR
    return run(arguments)


def _check(output: OutputFormat, base: str | None, every: bool) -> int:
    """Scan the repo and judge it against its ceilings.

    Args:
        output: How to print the report.
        base: A ref to compare the failing rules' findings with, so the
            report shows only the new ones; None to show them all.
        every: List every finding that counts, not only those of the rules
            above their ceilings.

    Returns:
        0 when the check passed, 1 when it failed.

    Raises:
        GitError: git can't find the base.
    """
    settings = load_settings(find_root(Path.cwd()))
    commit = None if base is None else require_commit(settings.root, base)
    rule_set = load_rule_set(settings)
    report = evaluate(settings, rule_set, scan_repo(settings, rule_set))
    if base is not None and commit is not None:
        new = new_since(settings, rule_set, commit, report.failing_findings())
        report = with_base(report, base, new)
    print(_RENDERERS[output](report, every))
    return EXIT_OK if report.ok else EXIT_FAILED


def _baseline(ids: Sequence[str]) -> int:
    """Record today's count and revision as the named rules' ceilings.

    Args:
        ids: The rules to record; every rule that is on and has no ceiling
            when empty.

    Returns:
        0.

    Raises:
        ConfigError: An id names no rule that is on.
    """
    settings = load_settings(find_root(Path.cwd()))
    rule_set = load_rule_set(settings)
    active = {rule.id: rule for rule in rule_set.active}
    unknown = [rule_id for rule_id in ids if rule_id not in active]
    if unknown:
        raise ConfigError(f"no rule that is on has the id {', '.join(unknown)}")
    targets = list(ids) or [i for i in active if settings.ceiling(i) is None]
    if not targets:
        print(f"{DIST_NAME}: every rule that is on has a ceiling")
        return EXIT_OK
    counts = scan_repo(settings, rule_set).counts()
    updates = {
        i: Ceiling(count=counts[i], revision=active[i].revision) for i in targets
    }
    update_ceilings(settings.file, updates)
    for rule_id, ceiling in updates.items():
        print(f"{DIST_NAME}: {rule_id} = {ceiling.toml()}")
    print(f"Commit {CONFIG_FILE} in its own PR.")
    return EXIT_OK


def _rules() -> int:
    """List every rule with its origin, state, ceiling, count and revision.

    Returns:
        0.
    """
    settings = load_settings(find_root(Path.cwd()))
    rule_set = load_rule_set(settings)
    counts = scan_repo(settings, rule_set).counts() if rule_set.active else Counter()
    rows = rule_rows(settings, rule_set, counts)
    if not rows:
        print(f"{DIST_NAME} {package_version()}: no rules")
        return EXIT_OK
    table = [list(_COLUMNS), *(_row_cells(row) for row in rows)]
    widths = [max(len(line[index]) for line in table) for index in range(len(_COLUMNS))]
    for line in table:
        cells = (cell.ljust(width) for cell, width in zip(line, widths, strict=True))
        print(_COLUMN_GAP.join(cells).rstrip())
    print(f"\n{_RULES_FOOTER}")
    return EXIT_OK


def _rule_page(rule_id: str) -> int:
    """Print one rule's page.

    A shipped rule's page comes from the guide in the installed wheel, so it
    needs no repo. A rule without one, such as a local rule, is printed as its
    own YAML file, which holds its message and its note on how to fix a
    finding.

    Args:
        rule_id: The rule's id.

    Returns:
        0.

    Raises:
        ConfigError: No rule has the id.
    """
    page = rule_page(rule_id)
    if page is not None:
        print(_without_comment(page.read_text(encoding=TEXT_ENCODING)))
        drawing = page.with_suffix(DRAWING_SUFFIX)
        print(f"\nThis page: {page}")
        if drawing.is_file():
            print(f"Its drawing: {drawing}")
        return EXIT_OK
    settings = load_settings(find_root(Path.cwd()))
    rule_set = load_rule_set(settings)
    path = rule_file(rule_set, rule_id) if rule_set.get(rule_id) else None
    if path is None:
        raise ConfigError(
            f"no rule has the id {rule_id}; `{DIST_NAME} {Command.RULES}` lists them"
        )
    print(f"{rule_id} has no page in the guide. Its rule file, {path}:\n")
    print(path.read_text(encoding=TEXT_ENCODING).rstrip())
    return EXIT_OK


def _without_comment(text: str) -> str:
    """A page without its first HTML comment, which a terminal shows as noise.

    The generated pages open with a comment that says how they are made.

    Args:
        text: The page.

    Returns:
        The page from its title on, with the comment's lines gone.
    """
    lines = text.splitlines()
    start = next(
        (i for i, line in enumerate(lines) if line.lstrip().startswith(_COMMENT_OPEN)),
        None,
    )
    if start is None:
        return text
    end = next(
        (i for i in range(start, len(lines)) if _COMMENT_CLOSE in lines[i]), start
    )
    kept = lines[:start] + lines[end + 1 :]
    while start < len(kept) and start > 0 and not kept[start] and not kept[start - 1]:
        del kept[start]
    return "\n".join(kept)


def _row_cells(row: RuleRow) -> list[str]:
    """One rule's cells in the `rules` table.

    Args:
        row: The rule's standing.

    Returns:
        Its cells, in the columns' order.
    """
    return [
        row.rule.id,
        str(row.rule.origin),
        _ON if row.on else _OFF,
        str(row.ceiling.count) if row.ceiling else NO_CEILING_TEXT,
        NOT_COUNTED_TEXT if row.count is None else str(row.count),
        str(row.rule.revision),
    ]


def _config() -> int:
    """Write the merged sgconfig.yml for the editor and one-off runs.

    It goes into `.house-rules/build/`, which ignores itself, so the
    consumer's `.gitignore` needs no line and the rest of `.house-rules/`
    stays committed. What 0.1.0 left in `.house-rules/` itself is removed.

    Returns:
        0.
    """
    settings = load_settings(find_root(Path.cwd()))
    rule_set = load_rule_set(settings)
    for leftover in leftover_files(settings.root):
        leftover.unlink()
        print(f"{DIST_NAME}: removed {leftover}, left by house-rules 0.1.0")
    folder = settings.root / CONFIG_DIR / BUILD_DIR
    folder.mkdir(parents=True, exist_ok=True)
    (folder / GITIGNORE_FILE).write_text(BUILD_GITIGNORE, encoding=TEXT_ENCODING)
    written = write_sgconfig(folder, rule_set.rule_dirs, header=_CONFIG_HEADER)
    print(f"{DIST_NAME}: wrote {written}")
    if rule_set.off:
        print(f"It lists every rule; off here: {', '.join(sorted(rule_set.off))}.")
    return EXIT_OK


def _hook(mode: HookMode) -> int:
    """Run a Claude Code hook on the JSON on stdin.

    Args:
        mode: Which hook.

    Returns:
        0 to let the agent go on, 2 to hand the message back to it.
    """
    outcome = run_hook(mode, sys.stdin.read(), Path.cwd())
    if outcome.stdout:
        print(outcome.stdout)
    if outcome.stderr:
        print(outcome.stderr, file=sys.stderr)
    return outcome.code
