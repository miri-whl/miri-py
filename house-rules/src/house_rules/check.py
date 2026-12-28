"""Judging a scan against the ceilings, and printing the verdict.

`check` fails on a count above its ceiling, on a rule with no ceiling, on a
rule whose revision differs from the one its ceiling was counted at, and on
an ignore comment that names no rule. A count under its ceiling passes with
a note to lower it.

With `--base REF`, the report lists and marks only the findings of a failing
rule that REF's copy of their file doesn't have (`with_base`). The verdict
stays the same: the base narrows what is shown, not what is judged. With
`--all`, the text lists every finding that counts instead (`every=True`).
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Final

from house_rules import package_version
from house_rules.catalog import Rule, RuleSet
from house_rules.config import Ceiling, Settings, leftover_files
from house_rules.constants import (
    ANNOTATION_TITLE,
    BASELINE_COMMAND,
    COMPLEX_FUNCTION,
    DIST_NAME,
    IGNORE_TOKEN,
    JSON_INDENT,
    NO_CEILING_TEXT,
    NOT_COUNTED_TEXT,
    RULE_PAGE_COMMAND,
    AnnotationKey,
    AnnotationLevel,
    Command,
    ConfigKey,
    Origin,
    Verdict,
)
from house_rules.scan import BareIgnore, Finding, ScanResult

_GITHUB_DATA_ESCAPES: Final[tuple[tuple[str, str], ...]] = (
    ("%", "%25"),
    ("\r", "%0D"),
    ("\n", "%0A"),
)
_GITHUB_PROPERTY_ESCAPES: Final[tuple[tuple[str, str], ...]] = (
    *_GITHUB_DATA_ESCAPES,
    (":", "%3A"),
    (",", "%2C"),
)
_FAILING: Final[frozenset[Verdict]] = frozenset(
    {Verdict.OVER, Verdict.NO_CEILING, Verdict.STALE}
)


@dataclass(frozen=True)
class RuleRow:
    """One rule's standing in a repo.

    Attributes:
        rule: The rule.
        on: False when the repo turned it off.
        count: Its findings that count; None when it is off.
        ceiling: Its recorded ceiling, if any.
        verdict: What `check` concludes about it.
    """

    rule: Rule
    on: bool
    count: int | None
    ceiling: Ceiling | None
    verdict: Verdict


@dataclass(frozen=True)
class Report:
    """The verdict of one `check`.

    Attributes:
        version: The house-rules version that judged.
        ok: True when nothing failed.
        rules: Each rule's standing.
        findings: The findings that count.
        suppressed: Findings an ignore comment hides: listed, not counted.
        bare_ignores: Ignore comments that name no rule; each fails the check.
        problems: Why a rule failed the check, one message each.
        notes: Advice that doesn't fail the check.
        base: The ref `--base` named, or None when the report compared with
            nothing.
        new_findings: With a base, the findings of the rules above their
            ceilings that the base doesn't have; empty without one.
    """

    version: str
    ok: bool
    rules: tuple[RuleRow, ...]
    findings: tuple[Finding, ...]
    suppressed: tuple[Finding, ...]
    bare_ignores: tuple[BareIgnore, ...]
    problems: tuple[str, ...]
    notes: tuple[str, ...]
    base: str | None = None
    new_findings: tuple[Finding, ...] = ()

    def failing_findings(self) -> list[Finding]:
        """The findings of the rules above their ceilings.

        Returns:
            Those findings, in scan order.
        """
        over = {row.rule.id for row in self.rules if row.verdict is Verdict.OVER}
        return [finding for finding in self.findings if finding.rule_id in over]

    def shown_findings(self) -> list[Finding]:
        """The findings the report lists and marks.

        Returns:
            Every finding of the rules above their ceilings, or with a base
            only the new ones, in scan order.
        """
        if self.base is None:
            return self.failing_findings()
        return list(self.new_findings)


def with_base(report: Report, base: str, new: Iterable[Finding]) -> Report:
    """Narrow what a report shows to the findings a base doesn't have.

    Args:
        report: The report.
        base: The ref the findings were compared with, as the user named it.
        new: The findings of the failing rules that the base doesn't have.

    Returns:
        The same verdict, showing only the new findings.
    """
    return replace(report, base=base, new_findings=tuple(new))


def rule_rows(
    settings: Settings, rule_set: RuleSet, counts: Counter[str]
) -> list[RuleRow]:
    """Give every rule its count, ceiling and verdict.

    Args:
        settings: The repo's settings.
        rule_set: The rules.
        counts: The findings that count, by rule.

    Returns:
        One row per rule, in the rule set's order.
    """
    rows: list[RuleRow] = []
    for rule in rule_set.rules:
        ceiling = settings.ceiling(rule.id)
        if rule.id in rule_set.off:
            rows.append(RuleRow(rule, False, None, ceiling, Verdict.OFF))
            continue
        count = counts[rule.id]
        rows.append(RuleRow(rule, True, count, ceiling, _verdict(rule, count, ceiling)))
    return rows


def _verdict(rule: Rule, count: int, ceiling: Ceiling | None) -> Verdict:
    """Judge one rule that is on.

    Args:
        rule: The rule.
        count: Its findings that count.
        ceiling: Its recorded ceiling, if any.

    Returns:
        The verdict.
    """
    if ceiling is None:
        return Verdict.NO_CEILING
    if ceiling.revision != rule.revision:
        return Verdict.STALE
    if count > ceiling.count:
        return Verdict.OVER
    return Verdict.WITHIN


def evaluate(settings: Settings, rule_set: RuleSet, result: ScanResult) -> Report:
    """Judge a scan against the repo's ceilings.

    Args:
        settings: The repo's settings.
        rule_set: The rules.
        result: The scan.

    Returns:
        The report.
    """
    version = package_version()
    rows = rule_rows(settings, rule_set, result.counts())
    problems = [_problem(row, version) for row in rows if row.verdict in _FAILING]
    notes = [_lower_note(row) for row in rows if _is_under(row)]
    known = {rule.id for rule in rule_set.rules}
    notes += _stale_keys(ConfigKey.CEILINGS, settings.ceilings, known)
    notes += _stale_keys(ConfigKey.EXEMPT, settings.exempt, known)
    notes += [
        _leftover_note(settings.root, path) for path in leftover_files(settings.root)
    ]
    return Report(
        version=version,
        ok=not problems and not result.bare_ignores,
        rules=tuple(rows),
        findings=result.findings,
        suppressed=result.suppressed,
        bare_ignores=result.bare_ignores,
        problems=tuple(problems),
        notes=tuple(notes),
    )


def _is_under(row: RuleRow) -> bool:
    """Whether a passing rule's count is below its ceiling.

    Args:
        row: The rule's standing.

    Returns:
        True when the ceiling can be lowered.
    """
    return (
        row.verdict is Verdict.WITHIN
        and row.ceiling is not None
        and row.count is not None
        and row.count < row.ceiling.count
    )


def _problem(row: RuleRow, version: str) -> str:
    """Say why a rule fails the check.

    Args:
        row: The failing rule's standing.
        version: The house-rules version.

    Returns:
        The message, naming the command that fixes it.
    """
    rule_id = row.rule.id
    fix = f"Run `{BASELINE_COMMAND} {rule_id}` and commit the change in its own PR."
    if row.verdict is Verdict.OVER and row.ceiling is not None:
        return (
            f"{rule_id}: {row.count} findings, above the ceiling of "
            f"{row.ceiling.count}. Fix the new ones; the list is above. "
            f"`{RULE_PAGE_COMMAND} {rule_id}` says why the rule exists and how "
            "to fix a finding."
        )
    if row.verdict is Verdict.STALE and row.ceiling is not None:
        where = (
            "here" if row.rule.origin is Origin.LOCAL else f"in house-rules {version}"
        )
        return (
            f"{rule_id} is at revision {row.rule.revision} {where}, and its "
            f"ceiling was counted at revision {row.ceiling.revision}.\n{fix}"
        )
    if row.rule.origin is Origin.LOCAL:
        return f"{rule_id} is a local rule with no ceiling here.\n{fix}"
    if rule_id == COMPLEX_FUNCTION:
        return f"{rule_id} is on, and has no ceiling here.\n{fix}"
    return f"{rule_id} is new in house-rules {version} and has no ceiling here.\n{fix}"


def bare_problem(ignore: BareIgnore) -> str:
    """Say why a bare ignore comment fails the check.

    Args:
        ignore: The comment.

    Returns:
        The message.
    """
    return (
        f"{ignore.path}:{ignore.line}: `# {IGNORE_TOKEN}` names no rule, so it "
        f"hides every rule on its line. Name one: `# {IGNORE_TOKEN}: <id>`."
    )


def _lower_note(row: RuleRow) -> str:
    """Advise lowering a ceiling the count is under.

    Args:
        row: The rule's standing.

    Returns:
        The note.
    """
    ceiling = row.ceiling.count if row.ceiling else 0
    return (
        f"{row.rule.id}: {row.count} findings, under the ceiling of {ceiling}. "
        f"Lower it: `{BASELINE_COMMAND} {row.rule.id}`."
    )


def _leftover_note(root: Path, path: Path) -> str:
    """Say that house-rules 0.1.0 left a file that 0.1.1 no longer writes.

    Args:
        root: The repo root.
        path: The leftover.

    Returns:
        The note, naming the command that removes it.
    """
    return (
        f"{path.relative_to(root).as_posix()} was left by house-rules 0.1.0's "
        f"`config`, and can hide this folder's rules from git. Run "
        f"`{DIST_NAME} {Command.CONFIG}` to remove it."
    )


def _stale_keys(table: str, keys: Iterable[str], known: set[str]) -> list[str]:
    """Note the entries of a table that name no rule.

    Args:
        table: The table's name.
        keys: Its rule ids.
        known: Every rule id.

    Returns:
        One note per unknown id.
    """
    return [
        f"[{table}] names {key}, which is not a rule here; remove the entry."
        for key in sorted(set(keys) - known)
    ]


def render_text(report: Report, *, every: bool = False) -> str:
    """Print a report for a person.

    Args:
        report: The report.
        every: List every finding that counts, sorted by file and line,
            instead of the findings of the rules above their ceilings.

    Returns:
        The text.
    """
    on = sum(1 for row in report.rules if row.on)
    total = len(report.rules)
    noun = "rule" if total == 1 else "rules"
    lines = [f"house-rules {report.version}: {total} {noun}, {on} on"]
    lines += [f"  {_row_text(row)}" for row in report.rules]
    lines += _every_text(report) if every else _shown_text(report)
    if report.suppressed:
        lines.append("Under an ignore comment (listed, not counted):")
        lines += [f"  {_finding_text(finding)}" for finding in report.suppressed]
    lines += report.problems
    lines += [bare_problem(ignore) for ignore in report.bare_ignores]
    lines += report.notes
    lines.append("house-rules: check " + ("passed" if report.ok else "failed"))
    return "\n".join(lines)


def _every_text(report: Report) -> list[str]:
    """The lines that list every finding that counts, for `check --all`.

    Args:
        report: The report.

    Returns:
        A heading and one line per finding, sorted by file, line and column;
        one line that says so when nothing counts.
    """
    if not report.findings:
        return ["No finding counts."]
    ordered = sorted(
        report.findings, key=lambda f: (f.path, f.line, f.column, f.rule_id)
    )
    return ["Every finding that counts:", *(f"  {_finding_text(f)}" for f in ordered)]


def _shown_text(report: Report) -> list[str]:
    """The lines that list the findings of the rules above their ceilings.

    Args:
        report: The report.

    Returns:
        A heading and one line per shown finding; with a base and nothing
        new, one line that says so; nothing when no rule is over.
    """
    shown = report.shown_findings()
    if shown:
        heading = "Findings of the rules above their ceilings"
        since = "" if report.base is None else f", new since {report.base}"
        return [f"{heading}{since}:", *(f"  {_finding_text(f)}" for f in shown)]
    if report.base is not None and report.failing_findings():
        return [
            f"No finding of the rules above their ceilings is new since {report.base}."
        ]
    return []


def _row_text(row: RuleRow) -> str:
    """One rule's line in a report.

    Args:
        row: The rule's standing.

    Returns:
        Its id, count against ceiling, and verdict.
    """
    ceiling = str(row.ceiling.count) if row.ceiling else NO_CEILING_TEXT
    count = NOT_COUNTED_TEXT if row.count is None else str(row.count)
    return f"{row.rule.id}: {count} of {ceiling} ({row.verdict})"


def _finding_text(finding: Finding) -> str:
    """One finding's line.

    Args:
        finding: The finding.

    Returns:
        `path:line:column: [rule] message`.
    """
    return (
        f"{finding.path}:{finding.line}:{finding.column}: "
        f"[{finding.rule_id}] {finding.message}"
    )


def render_github(report: Report, *, every: bool = False) -> str:
    """Print a report as GitHub Actions annotations, then as text.

    Args:
        report: The report.
        every: List every finding in the text that follows, as
            `render_text` does; the annotations stay the same.

    Returns:
        The annotations, each shown finding of a failing rule and each bare
        comment marked on its line, followed by the text report.
    """
    error, notice = AnnotationLevel.ERROR, AnnotationLevel.NOTICE
    lines = [
        _annotation(
            error,
            f"{ANNOTATION_TITLE} {finding.rule_id}",
            finding.message,
            _location(finding.path, finding.line, finding.column, finding.end_line),
        )
        for finding in report.shown_findings()
    ]
    lines += [
        _annotation(
            error,
            ANNOTATION_TITLE,
            bare_problem(ignore),
            _location(ignore.path, ignore.line),
        )
        for ignore in report.bare_ignores
    ]
    lines += [_annotation(error, ANNOTATION_TITLE, p, ()) for p in report.problems]
    lines += [_annotation(notice, ANNOTATION_TITLE, n, ()) for n in report.notes]
    lines.append(render_text(report, every=every))
    return "\n".join(lines)


def _location(
    path: str, line: int, column: int | None = None, end_line: int | None = None
) -> tuple[tuple[str, str], ...]:
    """The location properties of an annotation.

    Args:
        path: The file.
        line: The first line.
        column: The first column, if known.
        end_line: The last line, if known.

    Returns:
        The `file`, `line`, `col` and `endLine` properties that apply.
    """
    pairs = [(AnnotationKey.FILE, path), (AnnotationKey.LINE, str(line))]
    if column is not None:
        pairs.append((AnnotationKey.COLUMN, str(column)))
    if end_line is not None:
        pairs.append((AnnotationKey.END_LINE, str(end_line)))
    return tuple((str(key), value) for key, value in pairs)


def _annotation(
    level: AnnotationLevel,
    title: str,
    message: str,
    where: Sequence[tuple[str, str]],
) -> str:
    """Write one GitHub Actions workflow command.

    Args:
        level: The annotation's level.
        title: The annotation's title.
        message: Its text.
        where: Its location properties.

    Returns:
        The command line.
    """
    properties = [*where, (str(AnnotationKey.TITLE), title)]
    written = ",".join(
        f"{key}={_escape(value, _GITHUB_PROPERTY_ESCAPES)}" for key, value in properties
    )
    return f"::{level} {written}::{_escape(message, _GITHUB_DATA_ESCAPES)}"


def _escape(text: str, escapes: Sequence[tuple[str, str]]) -> str:
    """Escape text for a workflow command.

    Args:
        text: The text.
        escapes: The replacements, `%` first.

    Returns:
        The escaped text.
    """
    for raw, escaped in escapes:
        text = text.replace(raw, escaped)
    return text


def render_json(report: Report) -> str:
    """Print a report as JSON, for scripts such as a parity check.

    Args:
        report: The report.

    Returns:
        The report's fields as a JSON document.
    """
    return json.dumps(asdict(report), indent=JSON_INDENT)
