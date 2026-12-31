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
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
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

#: How a workflow command writes the characters that would end it.
_ESCAPES: Final[Mapping[str, str]] = {"%": "%25", "\r": "%0D", "\n": "%0A"}
_MESSAGE_ESCAPES: Final[dict[int, str]] = str.maketrans(dict(_ESCAPES))
_PROPERTY_ESCAPES: Final[dict[int, str]] = str.maketrans(
    {**_ESCAPES, ":": "%3A", ",": "%2C"}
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

    @classmethod
    def judged(cls, rule: Rule, count: int, ceiling: Ceiling | None) -> RuleRow:
        """Judge one rule that is on.

        Args:
            rule: The rule.
            count: Its findings that count.
            ceiling: Its recorded ceiling, if any.

        Returns:
            Its standing.
        """
        if ceiling is None:
            verdict = Verdict.NO_CEILING
        elif ceiling.revision != rule.revision:
            verdict = Verdict.STALE
        else:
            verdict = Verdict.OVER if count > ceiling.count else Verdict.WITHIN
        return cls(rule, True, count, ceiling, verdict)

    @property
    def is_over(self) -> bool:
        """Whether it found more than its ceiling allows.

        Returns:
            True when it did.
        """
        return self.verdict is Verdict.OVER

    @property
    def is_under(self) -> bool:
        """Whether its count is below its ceiling, which can then be lowered.

        Returns:
            True when it is, and the rule passes.
        """
        if self.ceiling is None or self.count is None:
            return False
        return self.verdict is Verdict.WITHIN and self.count < self.ceiling.count

    @property
    def count_text(self) -> str:
        """Its count, for a person.

        Returns:
            The number, or a word for a rule that is off.
        """
        return NOT_COUNTED_TEXT if self.count is None else str(self.count)

    @property
    def ceiling_text(self) -> str:
        """Its ceiling, for a person.

        Returns:
            The number, or a word for a rule without one.
        """
        return str(self.ceiling.count) if self.ceiling else NO_CEILING_TEXT

    def problem(self, version: str) -> str:
        """Say why the rule fails the check.

        Args:
            version: The house-rules version.

        Returns:
            The message, naming the command that fixes it.
        """
        name = self.rule.id
        fix = f"Run `{BASELINE_COMMAND} {name}` and commit the change in its own PR."
        is_local = self.rule.origin is Origin.LOCAL
        if self.is_over:
            return (
                f"{name}: {self.count_text} findings, above the ceiling of "
                f"{self.ceiling_text}. Fix the new ones; the list is above. "
                f"`{RULE_PAGE_COMMAND} {name}` says why the rule exists and how "
                "to fix a finding."
            )
        if self.verdict is Verdict.STALE and self.ceiling is not None:
            where = "here" if is_local else f"in house-rules {version}"
            return (
                f"{name} is at revision {self.rule.revision} {where}, and its "
                f"ceiling was counted at revision {self.ceiling.revision}.\n{fix}"
            )
        if is_local:
            return f"{name} is a local rule with no ceiling here.\n{fix}"
        if name == COMPLEX_FUNCTION:
            return f"{name} is on, and has no ceiling here.\n{fix}"
        return f"{name} is new in house-rules {version} and has no ceiling here.\n{fix}"

    def lower_note(self) -> str:
        """Advise lowering a ceiling the count is under.

        Returns:
            The note.
        """
        return (
            f"{self.rule.id}: {self.count_text} findings, under the ceiling of "
            f"{self.ceiling_text}. Lower it: `{BASELINE_COMMAND} {self.rule.id}`."
        )

    def text(self) -> str:
        """The rule's line in a report.

        Returns:
            Its id, count against ceiling, and verdict.
        """
        return (
            f"{self.rule.id}: {self.count_text} of {self.ceiling_text} ({self.verdict})"
        )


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

    @classmethod
    def from_scan(
        cls, result: ScanResult, rows: Sequence[RuleRow], notes: Iterable[str]
    ) -> Report:
        """Conclude from a scan and each rule's standing.

        Args:
            result: The scan.
            rows: Each rule's standing.
            notes: Advice that doesn't fail the check.

        Returns:
            The report.
        """
        version = package_version()
        problems = tuple(row.problem(version) for row in rows if row.verdict.fails)
        return cls(
            version=version,
            ok=not problems and not result.bare_ignores,
            rules=tuple(rows),
            findings=result.findings,
            suppressed=result.suppressed,
            bare_ignores=result.bare_ignores,
            problems=problems,
            notes=tuple(notes),
        )

    def failing_findings(self) -> list[Finding]:
        """The findings of the rules above their ceilings.

        Returns:
            Those findings, in scan order.
        """
        over = {row.rule.id for row in self.rules if row.is_over}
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
        rows.append(RuleRow.judged(rule, counts[rule.id], ceiling))
    return rows


def evaluate(settings: Settings, rule_set: RuleSet, result: ScanResult) -> Report:
    """Judge a scan against the repo's ceilings.

    Args:
        settings: The repo's settings.
        rule_set: The rules.
        result: The scan.

    Returns:
        The report.
    """
    rows = rule_rows(settings, rule_set, result.counts())
    notes = [row.lower_note() for row in rows if row.is_under]
    known = {rule.id for rule in rule_set.rules}
    notes += _stale_keys(ConfigKey.CEILINGS, settings.ceilings, known)
    notes += _stale_keys(ConfigKey.EXEMPT, settings.exempt, known)
    notes += [
        _leftover_note(settings.root, path) for path in leftover_files(settings.root)
    ]
    return Report.from_scan(result, rows, notes)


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
    lines += [f"  {row.text()}" for row in report.rules]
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
    marks = [_Annotation.from_finding(finding) for finding in report.shown_findings()]
    marks += [_Annotation.from_ignore(ignore) for ignore in report.bare_ignores]
    marks += [_Annotation(problem) for problem in report.problems]
    marks += [_Annotation(note, AnnotationLevel.NOTICE) for note in report.notes]
    lines = [mark.command() for mark in marks]
    lines.append(render_text(report, every=every))
    return "\n".join(lines)


@dataclass(frozen=True)
class _Annotation:
    """A message GitHub Actions shows on a pull request.

    Attributes:
        message: The text.
        level: How serious it is.
        title: What stands above the text.
        where: The place it marks, by property; empty for the whole check.
    """

    message: str
    level: AnnotationLevel = AnnotationLevel.ERROR
    title: str = ANNOTATION_TITLE
    where: Mapping[AnnotationKey, str] = field(default_factory=dict)

    @classmethod
    def from_finding(cls, finding: Finding) -> _Annotation:
        """Mark a finding on its lines.

        Args:
            finding: The finding.

        Returns:
            Its annotation.
        """
        return cls(
            finding.message,
            title=f"{ANNOTATION_TITLE} {finding.rule_id}",
            where={
                AnnotationKey.FILE: finding.path,
                AnnotationKey.LINE: str(finding.line),
                AnnotationKey.COLUMN: str(finding.column),
                AnnotationKey.END_LINE: str(finding.end_line),
            },
        )

    @classmethod
    def from_ignore(cls, ignore: BareIgnore) -> _Annotation:
        """Mark an ignore comment that names no rule.

        Args:
            ignore: The comment.

        Returns:
            Its annotation.
        """
        return cls(
            bare_problem(ignore),
            where={
                AnnotationKey.FILE: ignore.path,
                AnnotationKey.LINE: str(ignore.line),
            },
        )

    def command(self) -> str:
        """The workflow command that shows it.

        Returns:
            One line, with the characters that would end it escaped.
        """
        properties = {**self.where, AnnotationKey.TITLE: self.title}
        written = ",".join(
            f"{key}={value.translate(_PROPERTY_ESCAPES)}"
            for key, value in properties.items()
        )
        text = self.message.translate(_MESSAGE_ESCAPES)
        return f"::{self.level} {written}::{text}"


def render_json(report: Report) -> str:
    """Print a report as JSON, for scripts such as a parity check.

    Args:
        report: The report.

    Returns:
        The report's fields as a JSON document.
    """
    return json.dumps(asdict(report), indent=JSON_INDENT)
