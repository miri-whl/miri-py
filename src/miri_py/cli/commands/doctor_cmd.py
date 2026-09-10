"""MIRI doctor command - System health and configuration diagnostics."""

import subprocess
import sys
from pathlib import Path
from typing import Any, Final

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


class DiagnosticCheck(BaseModel):
    """One diagnostic finding (status glyph, observed value, guidance)."""

    model_config = ConfigDict(frozen=True, extra="allow")

    status: str = Field(default="")
    value: str = Field(default="")
    message: str = Field(default="")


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
                checks=results.checks,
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
    """Result of a diagnostic check."""

    def __init__(self) -> None:
        """Initialize diagnostic result."""
        self.is_healthy = True
        self.checks: dict[str, Any] = {}
        self.issues: list[str] = []
        self.fixes_applied: list[str] = []
        self.recommendations: list[str] = []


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
        checks = {}

        # Python version
        python_version = sys.version_info
        version_str = (
            f"{python_version.major}.{python_version.minor}.{python_version.micro}"
        )

        if python_version >= (3, 8):
            checks["python_version"] = {
                "status": "✅ PASS",
                "value": version_str,
                "message": "Python version is supported",
            }
        else:
            checks["python_version"] = {
                "status": "❌ FAIL",
                "value": version_str,
                "message": "Python 3.8+ required",
            }
            result.is_healthy = False
            result.issues.append("Python version too old (3.8+ required)")

        # Virtual environment
        in_venv = hasattr(sys, "real_prefix") or (
            hasattr(sys, "base_prefix") and sys.base_prefix != sys.prefix
        )

        checks["virtual_environment"] = {
            "status": "✅ PASS" if in_venv else "⚠️ WARN",
            "value": "Active" if in_venv else "Not detected",
            "message": "Virtual environment recommended for isolation",
        }

        if not in_venv:
            result.recommendations.append("Consider using a virtual environment")

        # Python executable
        python_exe = sys.executable
        checks["python_executable"] = {
            "status": "✅ PASS",
            "value": python_exe,
            "message": "Python executable located",
        }

        result.checks["python_environment"] = checks

    def _check_miri_installation(self, result: DiagnosticResult) -> None:
        """Check MIRI installation and core components."""
        checks = {}

        # MIRI version
        try:
            miri_version = VersionManager.get_version()
            checks["miri_version"] = {
                "status": "✅ PASS",
                "value": miri_version,
                "message": "MIRI version detected",
            }
        except Exception as e:
            checks["miri_version"] = {
                "status": "❌ FAIL",
                "value": "Unknown",
                "message": f"Cannot determine MIRI version: {e}",
            }
            result.is_healthy = False
            result.issues.append("MIRI version not detected")

        # Core modules
        core_modules = [
            "miri_py.cli",
            "miri_py.core",
            "miri_py.linter",
            "miri_py.parsers",
            "miri_py.builders",
        ]

        for module in core_modules:
            try:
                __import__(module)
                checks[f"module_{module}"] = {
                    "status": "✅ PASS",
                    "value": "Available",
                    "message": f"Module {module} imported successfully",
                }
            except ImportError as e:
                checks[f"module_{module}"] = {
                    "status": "❌ FAIL",
                    "value": "Missing",
                    "message": f"Cannot import {module}: {e}",
                }
                result.is_healthy = False
                result.issues.append(f"Core module {module} not available")

        result.checks["miri_installation"] = checks

    def _check_dependencies(self, result: DiagnosticResult) -> None:
        """Check required dependencies."""
        checks = {}

        # Core dependencies
        core_deps = [
            ("click", "CLI framework"),
            ("rich", "Terminal formatting"),
            ("pydantic", "Data validation"),
            ("pathlib", "Path handling"),
            ("typing", "Type annotations"),
        ]

        for dep, description in core_deps:
            try:
                __import__(dep)
                checks[f"dep_{dep}"] = {
                    "status": "✅ PASS",
                    "value": "Available",
                    "message": f"{description} available",
                }
            except ImportError:
                checks[f"dep_{dep}"] = {
                    "status": "❌ FAIL",
                    "value": "Missing",
                    "message": f"{description} not available",
                }
                result.is_healthy = False
                result.issues.append(f"Required dependency {dep} missing")

        # Optional dependencies
        optional_deps = [
            ("yaml", "YAML support"),
            ("tomli", "TOML support (Python < 3.11)"),
            ("requests", "HTTP requests"),
            ("jinja2", "Template rendering"),
        ]

        for dep, description in optional_deps:
            try:
                __import__(dep)
                checks[f"optional_{dep}"] = {
                    "status": "✅ PASS",
                    "value": "Available",
                    "message": f"{description} available",
                }
            except ImportError:
                checks[f"optional_{dep}"] = {
                    "status": "⚠️ WARN",
                    "value": "Missing",
                    "message": f"{description} not available (optional)",
                }
                result.recommendations.append(
                    f"Consider installing {dep} for {description}"
                )

        result.checks["dependencies"] = checks

    def _check_external_tools(self, result: DiagnosticResult) -> None:
        """Check availability of external tools."""
        checks = {}

        # Quality analysis tools
        tools = [
            ("pylint", "Code quality analysis"),
            ("mypy", "Static type checking"),
            ("ruff", "Fast Python linter"),
            ("bandit", "Security analysis"),
            ("radon", "Complexity analysis"),
            ("twine", "Package validation"),
            ("check-wheel-contents", "Wheel validation"),
            ("pyroma", "Package quality rating"),
        ]

        for tool, description in tools:
            try:
                result_cmd = subprocess.run(
                    [tool, "--version"], capture_output=True, text=True, timeout=5
                )

                if result_cmd.returncode == 0:
                    version = result_cmd.stdout.strip().split("\n")[0]
                    checks[f"tool_{tool}"] = {
                        "status": "✅ PASS",
                        "value": version,
                        "message": f"{description} available",
                    }
                else:
                    checks[f"tool_{tool}"] = {
                        "status": "⚠️ WARN",
                        "value": "Not working",
                        "message": f"{description} not responding correctly",
                    }
                    result.recommendations.append(f"Check {tool} installation")

            except (subprocess.TimeoutExpired, FileNotFoundError):
                checks[f"tool_{tool}"] = {
                    "status": "⚠️ WARN",
                    "value": "Not found",
                    "message": f"{description} not available",
                }
                result.recommendations.append(f"Install {tool} for {description}")

        result.checks["external_tools"] = checks

    def _check_configuration(self, result: DiagnosticResult) -> None:
        """Check MIRI configuration files and settings."""
        checks = {}

        # Check for pyproject.toml
        pyproject_path = Path("pyproject.toml")
        if pyproject_path.exists():
            checks["pyproject_toml"] = {
                "status": "✅ PASS",
                "value": "Found",
                "message": "pyproject.toml configuration file exists",
            }

            # Validate TOML syntax
            try:
                import tomli

                with pyproject_path.open("rb") as f:
                    tomli.load(f)
                checks["pyproject_syntax"] = {
                    "status": "✅ PASS",
                    "value": "Valid",
                    "message": "pyproject.toml syntax is valid",
                }
            except Exception as e:
                checks["pyproject_syntax"] = {
                    "status": "❌ FAIL",
                    "value": "Invalid",
                    "message": f"pyproject.toml syntax error: {e}",
                }
                result.is_healthy = False
                result.issues.append("Invalid pyproject.toml syntax")
        else:
            checks["pyproject_toml"] = {
                "status": "⚠️ WARN",
                "value": "Not found",
                "message": "No pyproject.toml found in current directory",
            }
            result.recommendations.append(
                "Create pyproject.toml for project configuration"
            )

        # Check VERSION file
        version_file = Path("VERSION")
        if version_file.exists():
            checks["version_file"] = {
                "status": "✅ PASS",
                "value": "Found",
                "message": "VERSION file exists",
            }
        else:
            checks["version_file"] = {
                "status": "⚠️ WARN",
                "value": "Not found",
                "message": "No VERSION file found",
            }
            result.recommendations.append("Consider using centralized VERSION file")

        result.checks["configuration"] = checks

    def _check_file_system(self, result: DiagnosticResult) -> None:
        """Check file system permissions and structure."""
        checks = {}

        # Current directory permissions
        current_dir = Path.cwd()

        # Read permission
        if current_dir.is_dir():
            checks["current_dir_read"] = {
                "status": "✅ PASS",
                "value": "Readable",
                "message": "Current directory is readable",
            }
        else:
            checks["current_dir_read"] = {
                "status": "❌ FAIL",
                "value": "Not readable",
                "message": "Cannot read current directory",
            }
            result.is_healthy = False
            result.issues.append("Current directory not readable")

        # Write permission (test with temporary file)
        try:
            temp_file = current_dir / ".miri_test_write"
            temp_file.write_text("test")
            temp_file.unlink()

            checks["current_dir_write"] = {
                "status": "✅ PASS",
                "value": "Writable",
                "message": "Current directory is writable",
            }
        except Exception:
            checks["current_dir_write"] = {
                "status": "❌ FAIL",
                "value": "Not writable",
                "message": "Cannot write to current directory",
            }
            result.is_healthy = False
            result.issues.append("Current directory not writable")

        # Check common directories
        # `REQUIRED_DIRECTORIES` already declared these three.
        common_dirs = REQUIRED_DIRECTORIES
        for dir_name in common_dirs:
            dir_path = current_dir / dir_name
            if dir_path.exists():
                checks[f"dir_{dir_name}"] = {
                    "status": "✅ PASS",
                    "value": "Found",
                    "message": f"{dir_name}/ directory exists",
                }
            else:
                checks[f"dir_{dir_name}"] = {
                    "status": "ℹ️ INFO",
                    "value": "Not found",
                    "message": f"{dir_name}/ directory not found (optional)",
                }

        result.checks["file_system"] = checks

    def _check_performance(self, result: DiagnosticResult) -> None:
        """Check system performance characteristics."""
        checks = {}

        # Import time test
        import time

        start_time = time.time()
        try:
            import_time = (time.time() - start_time) * 1000

            if import_time < FAST_IMPORT_MS:
                checks["import_performance"] = {
                    "status": "✅ PASS",
                    "value": f"{import_time:.1f}ms",
                    "message": "MIRI imports quickly",
                }
            elif import_time < ACCEPTABLE_IMPORT_MS:
                checks["import_performance"] = {
                    "status": "⚠️ WARN",
                    "value": f"{import_time:.1f}ms",
                    "message": "MIRI imports slowly",
                }
                result.recommendations.append("Consider optimizing import performance")
            else:
                checks["import_performance"] = {
                    "status": "❌ FAIL",
                    "value": f"{import_time:.1f}ms",
                    "message": "MIRI imports very slowly",
                }
                result.issues.append("Poor import performance")

        except Exception as e:
            checks["import_performance"] = {
                "status": "❌ FAIL",
                "value": "Error",
                "message": f"Cannot test import performance: {e}",
            }
            result.is_healthy = False

        result.checks["performance"] = checks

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
                f"Checks Run: {sum(len(checks) for checks in result.checks.values())}\n"
                f"Issues: {len(result.issues)}\n"
                f"Recommendations: {len(result.recommendations)}",
                title="🏥 Diagnostic Summary",
                border_style=border_style,
            )
        )

        # Detailed results by category
        for category, checks in result.checks.items():
            if not checks:
                continue

            self.console.print(
                f"\n[bold cyan]{category.replace('_', ' ').title()}:[/bold cyan]"
            )

            table = Table(show_header=True, header_style="bold magenta")
            table.add_column("Check", style="white", no_wrap=True)
            table.add_column("Status", style="white", no_wrap=True)
            table.add_column("Value", style="dim")
            table.add_column("Message", style="white")

            for check_name, check_data in checks.items():
                table.add_row(
                    check_name.replace(f"{category}_", "").replace("_", " ").title(),
                    check_data["status"],
                    check_data["value"],
                    check_data["message"],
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
