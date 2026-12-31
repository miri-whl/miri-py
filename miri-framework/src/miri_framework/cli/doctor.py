"""The doctor kit: what one diagnostics run finds, and how it renders.

`DiagnosticResult.checks` was a `dict[str, dict[str, DiagnosticCheck]]`
built by string key: the section name was written as a literal at each
of the seven recording sites, and the finding's own name was written
twice — once as the key and once inside the check. `Section` closes the
first vocabulary, and `DiagnosticCheck.name` carries the second,
excluded from the wire so the published document keeps its shape. The
PROBES — what a product actually checks — stay with the product; this
module owns the record, the payload, and the Rich rendering, so every
miri-* doctor publishes the same shape.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field
from rich.console import Console
from rich.panel import Panel
from rich.table import Table


class Section(StrEnum):
    """A diagnostic section, and the key it publishes under.

    Seven of them, each written as a string literal at its `record`
    call. `DiagnosticResult.checks` was `dict[str, Any]` holding a dict
    of dicts — two levels of string keys, the outer one exactly this set
    and the inner one the name of each check.
    """

    PYTHON_ENVIRONMENT = "python_environment"
    MIRI_INSTALLATION = "miri_installation"
    DEPENDENCIES = "dependencies"
    EXTERNAL_TOOLS = "external_tools"
    CONFIGURATION = "configuration"
    FILE_SYSTEM = "file_system"
    PERFORMANCE = "performance"


class CheckStatus(StrEnum):
    """How one diagnostic check came out.

    The four glyphs were written thirty-one times between them, once per
    dict literal, with the word beside the glyph each time.
    """

    PASS = "✅ PASS"  # noqa: S105 — a check verdict, not a credential
    FAIL = "❌ FAIL"
    WARN = "⚠️ WARN"
    INFO = "ℹ️ INFO"


class DiagnosticCheck(BaseModel):
    """One diagnostic finding (status glyph, observed value, guidance).

    Attributes:
        status: How the check came out.
        value: What was observed.
        message: What to do about it.
    """

    model_config = ConfigDict(frozen=True, extra="allow")

    # Excluded from serialisation: the published document keys each
    # finding by its name, so carrying it as a field as well would add a
    # `name` key to every check object on the wire.
    name: str = Field(default="", exclude=True)
    status: str = Field(default="")
    value: str = Field(default="")
    message: str = Field(default="")

    @classmethod
    def passing(cls, name: str, value: str, message: str) -> DiagnosticCheck:
        """A check that found what it wanted.

        Args:
            name: What the check is called.
            value: What was observed.
            message: What that means.

        Returns:
            The finding.
        """
        return cls(name=name, status=CheckStatus.PASS, value=value, message=message)

    @classmethod
    def failing(cls, name: str, value: str, message: str) -> DiagnosticCheck:
        """A check that found a problem.

        Args:
            name: What the check is called.
            value: What was observed.
            message: What is wrong and what to do.

        Returns:
            The finding.
        """
        return cls(name=name, status=CheckStatus.FAIL, value=value, message=message)

    @classmethod
    def warning(cls, name: str, value: str, message: str) -> DiagnosticCheck:
        """A check that found something short of a problem.

        Args:
            name: What the check is called.
            value: What was observed.
            message: What that means.

        Returns:
            The finding.
        """
        return cls(name=name, status=CheckStatus.WARN, value=value, message=message)

    @classmethod
    def informational(cls, name: str, value: str, message: str) -> DiagnosticCheck:
        """A check that reports rather than judges.

        Args:
            name: What the check is called.
            value: What was observed.
            message: What that means.

        Returns:
            The finding.
        """
        return cls(name=name, status=CheckStatus.INFO, value=value, message=message)


class DoctorPayload(BaseModel):
    """Machine payload for `miri doctor`.

    Checks are grouped by diagnostic section (python_environment,
    dependencies, …), each holding named findings.
    """

    model_config = ConfigDict(frozen=True)

    command: str = Field(default="doctor")
    is_healthy: bool = Field(default=False)
    checks: dict[str, dict[str, DiagnosticCheck]] = Field(default_factory=dict)
    issues: list[str] = Field(default_factory=list)
    fixes_applied: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)

    @classmethod
    def of(cls, result: DiagnosticResult) -> DoctorPayload:
        """The payload for one diagnostics run.

        Args:
            result: What the run found.

        Returns:
            The payload `miri doctor --json` publishes.
        """
        return cls(
            is_healthy=result.is_healthy,
            checks=result.as_document(),
            issues=list(result.issues),
            fixes_applied=list(result.fixes_applied),
            recommendations=list(result.recommendations),
        )


class DiagnosticResult:
    """Everything one `miri doctor` run found.

    `checks` was a `dict[str, Any]` holding a dict of dicts, and every
    section built its findings as `{"status": …, "value": …,
    "message": …}` literals — thirty-one of them, with the status glyph
    and its word retyped at each.

    Attributes:
        is_healthy: Whether anything failed.
        findings: The checks each section produced, in order. A
            check carries its own name, so nothing here is keyed by
            one — the published nesting is built by `as_document`.
        issues: What failed, in the order found.
        fixes_applied: What `--fix` repaired.
        recommendations: What to do next.
    """

    def __init__(self) -> None:
        """Initialize diagnostic result."""
        self.is_healthy = True
        self.findings: dict[Section, list[DiagnosticCheck]] = {}
        self.issues: list[str] = []
        self.fixes_applied: list[str] = []
        self.recommendations: list[str] = []

    def record(self, section: Section, findings: list[DiagnosticCheck]) -> None:
        """Record one section's findings.

        Args:
            section: Which diagnostic section.
            findings: Its checks, in the order they ran.
        """
        self.findings[section] = findings

    def total_checks(self) -> int:
        """How many checks ran across every section.

        Returns:
            The count.
        """
        return sum(len(checks) for checks in self.findings.values())

    def as_document(self) -> dict[str, dict[str, DiagnosticCheck]]:
        """The findings as the payload publishes them.

        The wire format nests by section and then by check name. Built
        here, at the boundary, rather than being the shape the
        diagnostics assemble into — which is what made every finding a
        `checks["some_name"] = ...` assignment.

        Returns:
            The published document.
        """
        return {
            section.value: {check.name: check for check in checks}
            for section, checks in self.findings.items()
        }

    def fail(self, issue: str) -> None:
        """Record a problem, which makes the run unhealthy.

        `is_healthy = False` and `issues.append(...)` were written as a
        pair at eight sites and came apart at two more — see
        `note_issue` and `mark_unhealthy`.

        Args:
            issue: What went wrong.
        """
        self.mark_unhealthy()
        self.note_issue(issue)

    def note_issue(self, issue: str) -> None:
        """List a problem without changing the verdict.

        `_check_performance` does this for a very slow import: the issue
        is listed and the run still reports healthy. Preserved because
        `is_healthy` is the command's exit code, and flipping it would
        start failing runs that pass today. Named so it reads as a
        decision rather than a forgotten half of `fail`.

        Args:
            issue: What went wrong.
        """
        self.issues.append(issue)

    def mark_unhealthy(self) -> None:
        """Fail the run without listing why.

        `_check_performance` does this when the import timing itself
        raises: the run reports unhealthy with nothing in `issues` to
        explain it. Preserved for the same reason as `note_issue`, and
        named for the same reason.
        """
        self.is_healthy = False

    def recommend(self, action: str) -> None:
        """Record something the user should consider doing.

        Args:
            action: What to do.
        """
        self.recommendations.append(action)


def display_results(console: Console, result: DiagnosticResult) -> None:
    """Print the diagnostic report.

    Args:
        console: The Rich console to print to.
        result: What the run found.
    """
    _display_summary(console, result)
    for section, checks in result.findings.items():
        if checks:
            _display_section(console, section, checks)
    _display_list(console, "[bold red]❌ Issues Found:[/bold red]", result.issues)
    _display_list(
        console,
        "[bold yellow]💡 Recommendations:[/bold yellow]",
        result.recommendations,
    )
    _display_list(
        console, "[bold green]🔧 Fixes Applied:[/bold green]", result.fixes_applied
    )


def _display_summary(console: Console, result: DiagnosticResult) -> None:
    """Print the verdict and the counts.

    Args:
        console: The Rich console to print to.
        result: What the run found.
    """
    if result.is_healthy:
        status_text = "[bold green]✅ HEALTHY[/bold green]"
        border_style = "green"
    else:
        status_text = "[bold red]❌ ISSUES FOUND[/bold red]"
        border_style = "red"

    console.print(
        Panel(
            f"System Status: {status_text}\n"
            f"Checks Run: {result.total_checks()}\n"
            f"Issues: {len(result.issues)}\n"
            f"Recommendations: {len(result.recommendations)}",
            title="🏥 Diagnostic Summary",
            border_style=border_style,
        )
    )


def _display_section(
    console: Console, section: Section, checks: list[DiagnosticCheck]
) -> None:
    """Print one section's checks as a table.

    Args:
        console: The Rich console to print to.
        section: The section.
        checks: Its checks, in the order they ran.
    """
    console.print(f"\n[bold cyan]{section.replace('_', ' ').title()}:[/bold cyan]")

    table = Table(show_header=True, header_style="bold magenta")
    table.add_column("Check", style="white", no_wrap=True)
    table.add_column("Status", style="white", no_wrap=True)
    table.add_column("Value", style="dim")
    table.add_column("Message", style="white")

    for check in checks:
        table.add_row(
            check.name.replace(f"{section}_", "").replace("_", " ").title(),
            check.status,
            check.value,
            check.message,
        )

    console.print(table)


def _display_list(console: Console, heading: str, items: list[str]) -> None:
    """Print a heading and its bullets, or nothing when there are none.

    Args:
        console: The Rich console to print to.
        heading: The heading, in Rich markup.
        items: One line each.
    """
    if not items:
        return
    console.print(f"\n{heading}")
    for item in items:
        console.print(f"  • {item}")
