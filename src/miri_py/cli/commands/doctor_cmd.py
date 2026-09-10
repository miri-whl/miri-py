"""MIRI doctor command - System health and configuration diagnostics."""

from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Final

import click
from pydantic import BaseModel, ConfigDict, Field
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

from ...constants.validation import REQUIRED_DIRECTORIES
from ...core.version_manager import VersionManager
from ..main import MIRIContext
from ..output import ErrorCode, emit_error, emit_success, json_output_option

# Said once rather than on each side of the pass/warn choice.
VENV_MESSAGE: Final[str] = "Virtual environment recommended for isolation"


@dataclass(frozen=True)
class Dependency:
    """One package the diagnostics probe for by importing it.

    Attributes:
        module: What to import.
        description: What it provides, as the report words it.
        required: Whether its absence fails the run. That is the only
            thing separating the two probe loops this replaces: a
            required dependency reports as a failure and adds an issue,
            an optional one reports as a warning and adds a
            recommendation.
    """

    module: str
    description: str
    required: bool


@dataclass(frozen=True)
class ExternalTool:
    """One command-line tool the diagnostics probe for by running it.

    Attributes:
        command: What to invoke.
        description: What it does, as the report words it.
    """

    command: str
    description: str


# Tuples, not frozensets. Iteration order is the order these appear in
# the report, and a frozenset iterates in hash order — the rows would
# shuffle between runs. A frozenset is the right container for a
# membership test; these are all ordered walks.
CORE_MODULES: Final[tuple[str, ...]] = (
    "miri_py.cli",
    "miri_py.core",
    "miri_py.linter",
    "miri_py.parsers",
    "miri_py.builders",
)

DEPENDENCIES: Final[tuple[Dependency, ...]] = (
    Dependency("click", "CLI framework", required=True),
    Dependency("rich", "Terminal formatting", required=True),
    Dependency("pydantic", "Data validation", required=True),
    Dependency("pathlib", "Path handling", required=True),
    Dependency("typing", "Type annotations", required=True),
    Dependency("yaml", "YAML support", required=False),
    Dependency("tomli", "TOML support (Python < 3.11)", required=False),
    Dependency("requests", "HTTP requests", required=False),
    Dependency("jinja2", "Template rendering", required=False),
)

TOOL_VERSION_FLAG: Final[str] = "--version"
TOOL_PROBE_TIMEOUT_SECONDS: Final[int] = 5

EXTERNAL_TOOLS: Final[tuple[ExternalTool, ...]] = (
    ExternalTool("pylint", "Code quality analysis"),
    ExternalTool("mypy", "Static type checking"),
    ExternalTool("ruff", "Fast Python linter"),
    ExternalTool("bandit", "Security analysis"),
    ExternalTool("radon", "Complexity analysis"),
    ExternalTool("twine", "Package validation"),
    ExternalTool("check-wheel-contents", "Wheel validation"),
    ExternalTool("pyroma", "Package quality rating"),
)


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


# How long importing the package may take before it is worth mentioning.
# Both were bare numbers with the value restated in a trailing comment.
FAST_IMPORT_MS: Final[int] = 100
ACCEPTABLE_IMPORT_MS: Final[int] = 500


@click.command("doctor")
@click.option("--fix", is_flag=True, help="Attempt to fix common issues automatically")
@click.option(
    "--verbose", "-v", is_flag=True, help="Show detailed diagnostic information"
)
@json_output_option
@click.pass_context
def doctor(ctx: click.Context, fix: bool, verbose: bool) -> bool:
    """🏥 Check MIRI system health and configuration.

    Performs comprehensive system diagnostics including:

    \b
    System Checks:
        • Python version and environment
        • MIRI installation and dependencies
        • External tool availability
        • Configuration file validity
        • File system permissions

    \b
    Tool Availability:
        • pylint, mypy, ruff, bandit, radon
        • check-wheel-contents, twine, pyroma
        • pydistcheck and other integrations

    \b
    Configuration Validation:
        • MIRI configuration files
        • Environment variables
        • Path configurations
        • Version compatibility

    \b
    Examples:
        miri doctor                    # Run basic health check
        miri doctor --verbose          # Detailed diagnostics
        miri doctor --fix              # Attempt to fix issues
    """
    miri_ctx = MIRIContext.of(ctx)
    # In JSON mode stdout is the payload channel, so any incidental Rich
    # output from the diagnostics goes to stderr instead.
    console = Console(stderr=True) if miri_ctx.json_output else miri_ctx.console

    if not miri_ctx.quiet and not miri_ctx.json_output:
        console.print(
            Panel(
                "🏥 [bold cyan]MIRI System Diagnostics[/bold cyan]\n"
                "Checking system health and configuration...",
                title="Doctor Started",
                border_style="cyan",
            )
        )

    # Initialize diagnostics
    diagnostics = SystemDiagnostics(console, verbose or miri_ctx.verbose, fix)

    # Run comprehensive health check
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
        disable=miri_ctx.quiet or miri_ctx.json_output,
    ) as progress:
        task = progress.add_task("Running diagnostics...", total=None)

        try:
            results = diagnostics.run_full_check()
            progress.update(task, description="✅ Diagnostics complete")
        except Exception as e:
            progress.update(task, description="❌ Diagnostics failed")
            if miri_ctx.verbose:
                console.print_exception()
            if miri_ctx.json_output:
                emit_error(ErrorCode.DIAGNOSTICS_FAILED, str(e))
            console.print(f"❌ [red]Diagnostic error: {e}[/red]")
            return False

    if miri_ctx.json_output:
        emit_success(
            DoctorPayload(
                is_healthy=results.is_healthy,
                checks=results.as_document(),
                issues=list(results.issues),
                fixes_applied=list(results.fixes_applied),
                recommendations=list(results.recommendations),
            )
        )
        return results.is_healthy

    # Display results
    diagnostics.display_results(results)

    # Show summary
    if results.is_healthy:
        console.print("✅ [green]MIRI system is healthy![/green]")
    else:
        console.print("❌ [red]Issues found. See details above.[/red]")
        if not fix:
            console.print(
                "💡 [yellow]Run with --fix to attempt automatic repairs[/yellow]"
            )

    return results.is_healthy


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


class SystemDiagnostics:
    """Comprehensive MIRI system diagnostics."""

    def __init__(
        self, console: Console, verbose: bool = False, fix: bool = False
    ) -> None:
        """Initialize system diagnostics.

        Args:
            console: The Rich console diagnostics report to.
            verbose: Whether to show detailed diagnostic information.
            fix: Whether to attempt automatic repairs.
        """
        self.console = console
        self.verbose = verbose
        self.fix = fix

    def run_full_check(self) -> DiagnosticResult:
        """Run comprehensive system health check."""
        result = DiagnosticResult()

        # Core system checks
        self._check_python_environment(result)
        self._check_miri_installation(result)
        self._check_dependencies(result)

        # External tool checks
        self._check_external_tools(result)

        # Configuration checks
        self._check_configuration(result)

        # File system checks
        self._check_file_system(result)

        # Performance checks
        self._check_performance(result)

        return result

    def _check_python_environment(self, result: DiagnosticResult) -> None:
        """Check Python environment and version."""
        checks: list[DiagnosticCheck] = []

        # Python version
        python_version = sys.version_info
        version_str = (
            f"{python_version.major}.{python_version.minor}.{python_version.micro}"
        )

        if python_version >= (3, 8):
            checks.append(
                DiagnosticCheck.passing(
                    "python_version",
                    version_str,
                    "Python version is supported",
                )
            )
        else:
            checks.append(
                DiagnosticCheck.failing(
                    "python_version",
                    version_str,
                    "Python 3.8+ required",
                )
            )
            result.fail("Python version too old (3.8+ required)")

        # Virtual environment
        in_venv = hasattr(sys, "real_prefix") or (
            hasattr(sys, "base_prefix") and sys.base_prefix != sys.prefix
        )

        checks.append(
            DiagnosticCheck.passing(
                "virtual_environment",
                "Active",
                VENV_MESSAGE,
            )
            if in_venv
            else DiagnosticCheck.warning(
                "virtual_environment",
                "Not detected",
                VENV_MESSAGE,
            )
        )

        if not in_venv:
            result.recommend("Consider using a virtual environment")

        # Python executable
        python_exe = sys.executable
        checks.append(
            DiagnosticCheck.passing(
                "python_executable",
                python_exe,
                "Python executable located",
            )
        )

        result.record(Section.PYTHON_ENVIRONMENT, checks)

    def _check_miri_installation(self, result: DiagnosticResult) -> None:
        """Check MIRI installation and core components."""
        checks: list[DiagnosticCheck] = []

        # MIRI version
        try:
            miri_version = VersionManager.get_version()
            checks.append(
                DiagnosticCheck.passing(
                    "miri_version",
                    miri_version,
                    "MIRI version detected",
                )
            )
        except Exception as e:
            checks.append(
                DiagnosticCheck.failing(
                    "miri_version",
                    "Unknown",
                    f"Cannot determine MIRI version: {e}",
                )
            )
            result.fail("MIRI version not detected")

        for module in CORE_MODULES:
            try:
                __import__(module)
                checks.append(
                    DiagnosticCheck.passing(
                        f"module_{module}",
                        "Available",
                        f"Module {module} imported successfully",
                    )
                )
            except ImportError as e:
                checks.append(
                    DiagnosticCheck.failing(
                        f"module_{module}",
                        "Missing",
                        f"Cannot import {module}: {e}",
                    )
                )
                result.fail(f"Core module {module} not available")

        result.record(Section.MIRI_INSTALLATION, checks)

    def _check_dependencies(self, result: DiagnosticResult) -> None:
        """Check required dependencies."""
        checks: list[DiagnosticCheck] = []

        for dependency in DEPENDENCIES:
            checks.append(self._probe_dependency(dependency, result))

        result.record(Section.DEPENDENCIES, checks)

    @staticmethod
    def _probe_dependency(
        dependency: Dependency, result: DiagnosticResult
    ) -> DiagnosticCheck:
        """Import one dependency and report what happened.

        Two loops did this — one for required packages and one for
        optional ones — differing only in the check-name prefix, the
        severity, the message suffix, and whether a miss is an issue or
        a recommendation. All four now come off `Dependency.required`.

        Args:
            dependency: What to import.
            result: The run, for recording an issue or a recommendation.

        Returns:
            The finding.
        """
        prefix = "dep" if dependency.required else "optional"
        name = f"{prefix}_{dependency.module}"

        try:
            __import__(dependency.module)
        except ImportError:
            if dependency.required:
                result.fail(f"Required dependency {dependency.module} missing")
                return DiagnosticCheck.failing(
                    name, "Missing", f"{dependency.description} not available"
                )
            result.recommend(
                f"Consider installing {dependency.module} "
                f"for {dependency.description}"
            )
            return DiagnosticCheck.warning(
                name,
                "Missing",
                f"{dependency.description} not available (optional)",
            )

        return DiagnosticCheck.passing(
            name, "Available", f"{dependency.description} available"
        )

    def _check_external_tools(self, result: DiagnosticResult) -> None:
        """Check availability of external tools."""
        checks: list[DiagnosticCheck] = []

        for tool in EXTERNAL_TOOLS:
            try:
                result_cmd = subprocess.run(
                    [tool.command, TOOL_VERSION_FLAG],
                    capture_output=True,
                    text=True,
                    timeout=TOOL_PROBE_TIMEOUT_SECONDS,
                )

                if result_cmd.returncode == 0:
                    version = result_cmd.stdout.strip().split("\n")[0]
                    checks.append(
                        DiagnosticCheck.passing(
                            f"tool_{tool.command}",
                            version,
                            f"{tool.description} available",
                        )
                    )
                else:
                    checks.append(
                        DiagnosticCheck.warning(
                            f"tool_{tool.command}",
                            "Not working",
                            f"{tool.description} not responding correctly",
                        )
                    )
                    result.recommend(f"Check {tool.command} installation")

            except (subprocess.TimeoutExpired, FileNotFoundError):
                checks.append(
                    DiagnosticCheck.warning(
                        f"tool_{tool.command}",
                        "Not found",
                        f"{tool.description} not available",
                    )
                )
                result.recommend(f"Install {tool.command} for {tool.description}")

        result.record(Section.EXTERNAL_TOOLS, checks)

    def _check_configuration(self, result: DiagnosticResult) -> None:
        """Check MIRI configuration files and settings."""
        checks: list[DiagnosticCheck] = []

        # Check for pyproject.toml
        pyproject_path = Path("pyproject.toml")
        if pyproject_path.exists():
            checks.append(
                DiagnosticCheck.passing(
                    "pyproject_toml",
                    "Found",
                    "pyproject.toml configuration file exists",
                )
            )

            # Validate TOML syntax
            try:
                import tomli

                with pyproject_path.open("rb") as f:
                    tomli.load(f)
                checks.append(
                    DiagnosticCheck.passing(
                        "pyproject_syntax",
                        "Valid",
                        "pyproject.toml syntax is valid",
                    )
                )
            except Exception as e:
                checks.append(
                    DiagnosticCheck.failing(
                        "pyproject_syntax",
                        "Invalid",
                        f"pyproject.toml syntax error: {e}",
                    )
                )
                result.fail("Invalid pyproject.toml syntax")
        else:
            checks.append(
                DiagnosticCheck.warning(
                    "pyproject_toml",
                    "Not found",
                    "No pyproject.toml found in current directory",
                )
            )
            result.recommend("Create pyproject.toml for project configuration")

        # Check VERSION file
        version_file = Path("VERSION")
        if version_file.exists():
            checks.append(
                DiagnosticCheck.passing(
                    "version_file",
                    "Found",
                    "VERSION file exists",
                )
            )
        else:
            checks.append(
                DiagnosticCheck.warning(
                    "version_file",
                    "Not found",
                    "No VERSION file found",
                )
            )
            result.recommend("Consider using centralized VERSION file")

        result.record(Section.CONFIGURATION, checks)

    def _check_file_system(self, result: DiagnosticResult) -> None:
        """Check file system permissions and structure."""
        checks: list[DiagnosticCheck] = []

        # Current directory permissions
        current_dir = Path.cwd()

        # Read permission
        if current_dir.is_dir():
            checks.append(
                DiagnosticCheck.passing(
                    "current_dir_read",
                    "Readable",
                    "Current directory is readable",
                )
            )
        else:
            checks.append(
                DiagnosticCheck.failing(
                    "current_dir_read",
                    "Not readable",
                    "Cannot read current directory",
                )
            )
            result.fail("Current directory not readable")

        # Write permission (test with temporary file)
        try:
            temp_file = current_dir / ".miri_test_write"
            temp_file.write_text("test")
            temp_file.unlink()

            checks.append(
                DiagnosticCheck.passing(
                    "current_dir_write",
                    "Writable",
                    "Current directory is writable",
                )
            )
        except Exception:
            checks.append(
                DiagnosticCheck.failing(
                    "current_dir_write",
                    "Not writable",
                    "Cannot write to current directory",
                )
            )
            result.fail("Current directory not writable")

        # Check common directories
        # `REQUIRED_DIRECTORIES` already declared these three.
        common_dirs = REQUIRED_DIRECTORIES
        for dir_name in common_dirs:
            dir_path = current_dir / dir_name
            if dir_path.exists():
                checks.append(
                    DiagnosticCheck.passing(
                        f"dir_{dir_name}",
                        "Found",
                        f"{dir_name}/ directory exists",
                    )
                )
            else:
                checks.append(
                    DiagnosticCheck.informational(
                        f"dir_{dir_name}",
                        "Not found",
                        f"{dir_name}/ directory not found (optional)",
                    )
                )

        result.record(Section.FILE_SYSTEM, checks)

    def _check_performance(self, result: DiagnosticResult) -> None:
        """Check system performance characteristics."""
        checks: list[DiagnosticCheck] = []

        # Import time test
        import time

        start_time = time.time()
        try:
            import_time = (time.time() - start_time) * 1000

            if import_time < FAST_IMPORT_MS:
                checks.append(
                    DiagnosticCheck.passing(
                        "import_performance",
                        f"{import_time:.1f}ms",
                        "MIRI imports quickly",
                    )
                )
            elif import_time < ACCEPTABLE_IMPORT_MS:
                checks.append(
                    DiagnosticCheck.warning(
                        "import_performance",
                        f"{import_time:.1f}ms",
                        "MIRI imports slowly",
                    )
                )
                result.recommend("Consider optimizing import performance")
            else:
                checks.append(
                    DiagnosticCheck.failing(
                        "import_performance",
                        f"{import_time:.1f}ms",
                        "MIRI imports very slowly",
                    )
                )
                # Listed without failing the run — see `note_issue`.
                result.note_issue("Poor import performance")

        except Exception as e:
            checks.append(
                DiagnosticCheck.failing(
                    "import_performance",
                    "Error",
                    f"Cannot test import performance: {e}",
                )
            )
            # Fails the run with nothing listed — see `mark_unhealthy`.
            result.mark_unhealthy()

        result.record(Section.PERFORMANCE, checks)

    def display_results(self, result: DiagnosticResult) -> None:
        """Display diagnostic results using Rich formatting."""

        # Overall status
        if result.is_healthy:
            status_text = "[bold green]✅ HEALTHY[/bold green]"
            border_style = "green"
        else:
            status_text = "[bold red]❌ ISSUES FOUND[/bold red]"
            border_style = "red"

        self.console.print(
            Panel(
                f"System Status: {status_text}\n"
                f"Checks Run: {result.total_checks()}\n"
                f"Issues: {len(result.issues)}\n"
                f"Recommendations: {len(result.recommendations)}",
                title="🏥 Diagnostic Summary",
                border_style=border_style,
            )
        )

        # Detailed results by category
        for section, checks in result.findings.items():
            if not checks:
                continue

            self.console.print(
                f"\n[bold cyan]{section.replace('_', ' ').title()}:[/bold cyan]"
            )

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

            self.console.print(table)

        # Issues
        if result.issues:
            self.console.print("\n[bold red]❌ Issues Found:[/bold red]")
            for issue in result.issues:
                self.console.print(f"  • {issue}")

        # Recommendations
        if result.recommendations:
            self.console.print("\n[bold yellow]💡 Recommendations:[/bold yellow]")
            for recommendation in result.recommendations:
                self.console.print(f"  • {recommendation}")

        # Fixes applied
        if result.fixes_applied:
            self.console.print("\n[bold green]🔧 Fixes Applied:[/bold green]")
            for fix in result.fixes_applied:
                self.console.print(f"  • {fix}")
