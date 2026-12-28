#!/usr/bin/env python3
"""Quality Dashboard Script for MIRI-py

This script generates a comprehensive quality dashboard showing all code quality issues
that need to be addressed, with separate sections for production code (src/miri_py/)
and test code (tests/), with beautiful Rich formatting.
"""

import argparse
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

try:
    from rich import box
    from rich.columns import Columns
    from rich.console import Console
    from rich.panel import Panel
    from rich.table import Table
    from rich.text import Text
except ImportError:
    print("❌ Rich library not found. Please install it with: poetry install")
    sys.exit(1)

console = Console()


#: What the table prints in the status cell.
STATUS_PASS: Final[str] = "✅ PASS"
STATUS_FAIL: Final[str] = "❌ FAIL"

#: The coverage floor this dashboard reports against.
TARGET_COVERAGE: Final[int] = 80

#: How many type errors the summary lists, and how wide each may print
#: before it is elided.
MAX_REPORTED_ERRORS: Final[int] = 10
MAX_ERROR_WIDTH: Final[int] = 80
ELLIPSIS: Final[str] = "..."


@dataclass(frozen=True)
class CheckResult:
    """One row of the dashboard.

    These were bare dicts with a `status` string the renderer tested by
    searching for an emoji, and an `error_list` key that existed on one
    check and was probed for with `in` on every other. A frozen record
    makes the shape the same for all seven checks and lets the status
    cell be derived rather than stored, so a row cannot say PASS while
    carrying a non-zero issue count.

    Attributes:
        passed: Whether the check is satisfied.
        issues: How many problems it counted.
        details: The sentence shown in the Details column.
        errors: Individual findings worth listing under the summary.
            Empty for every check that reports only a count.
    """

    passed: bool
    issues: int
    details: str
    errors: tuple[str, ...] = field(default_factory=tuple)

    @property
    def status(self) -> str:
        """The status cell.

        Returns:
            The pass or fail marker the table prints.
        """
        return STATUS_PASS if self.passed else STATUS_FAIL


def run_cmd(cmd: str, capture_output: bool = True) -> subprocess.CompletedProcess:
    """Run a shell command and return the result."""
    try:
        result = subprocess.run(
            cmd, shell=True, capture_output=capture_output, text=True, cwd=Path.cwd()
        )
        return result
    except Exception as e:
        console.print(f"[red]Error running command '{cmd}': {e}[/red]")
        return subprocess.CompletedProcess(cmd, 1, "", str(e))


def check_poetry_config() -> CheckResult:
    """Check Poetry configuration."""
    result = run_cmd("poetry check")
    ok = result.returncode == 0
    return CheckResult(
        passed=ok,
        issues=0 if ok else 1,
        details="Configuration valid" if ok else result.stderr,
    )


def check_formatting(target_dir: str) -> CheckResult:
    """Check code formatting with the formatter this project uses.

    This asked `black` and `isort`, which are neither installed nor
    declared as dependencies here — the project formats and sorts with
    ruff, and CI runs `ruff format --check`. A missing tool exits
    non-zero, so the dashboard reported two red rows on a tree that was
    correctly formatted, and `make qa-quick` had shown four standing
    failures that were nothing but this.

    Args:
        target_dir: The tree to check.

    Returns:
        The row: status, issue count, and what was found.
    """
    result = run_cmd(f"poetry run ruff format --check --quiet {target_dir}")
    ok = result.returncode == 0
    return CheckResult(
        passed=ok,
        issues=0 if ok else 1,
        details="All files properly formatted"
        if ok
        else "Formatting issues found — run `make ruff-fix`",
    )


def check_import_sorting(target_dir: str) -> CheckResult:
    """Check import order, which ruff enforces under rule set I.

    Args:
        target_dir: The tree to check.

    Returns:
        The row: status, issue count, and what was found.
    """
    result = run_cmd(f"poetry run ruff check --select I --quiet {target_dir}")
    ok = result.returncode == 0
    return CheckResult(
        passed=ok,
        issues=0 if ok else 1,
        details="All imports properly sorted"
        if ok
        else "Import sorting issues found — run `make ruff-fix`",
    )


def check_ruff_linting(target_dir: str) -> CheckResult:
    """Check Ruff linting."""
    # Get statistics
    stats_result = run_cmd(f"poetry run ruff check {target_dir} --statistics")

    # Count issues
    issues_count = 0
    if stats_result.stdout:
        for line in stats_result.stdout.strip().split("\n"):
            if line and line[0].isdigit():
                issues_count += int(line.split()[0])

    return CheckResult(
        passed=issues_count == 0,
        issues=issues_count,
        details=(
            f"{issues_count} linting issues found"
            if issues_count
            else "No linting issues"
        ),
    )


def check_mypy_typing(target_dir: str) -> CheckResult:
    """Check MyPy type checking."""
    result = run_cmd(f"poetry run mypy {target_dir}")

    # Count errors and collect error details
    error_count = 0
    error_lines = []
    if result.stdout:
        lines = result.stdout.strip().split("\n")
        for line in lines:
            if "error:" in line.lower():
                error_count += 1
                # Clean up the error line for display
                clean_line = line.strip()
                if len(clean_line) > MAX_ERROR_WIDTH:
                    keep = MAX_ERROR_WIDTH - len(ELLIPSIS)
                    clean_line = clean_line[:keep] + ELLIPSIS
                error_lines.append(clean_line)

    return CheckResult(
        passed=error_count == 0,
        issues=error_count,
        details=(
            f"{error_count} type errors found" if error_count else "No type errors"
        ),
        errors=tuple(error_lines[:MAX_REPORTED_ERRORS]),
    )


def check_bandit_security(target_dir: str) -> CheckResult:
    """Check Bandit security analysis."""
    result = run_cmd(
        f"poetry run bandit -r {target_dir} --severity-level medium --quiet"
    )

    # Count issues from output
    issue_count = 0
    if result.stdout:
        lines = result.stdout.strip().split("\n")
        for line in lines:
            if "Issue:" in line:
                issue_count += 1

    return CheckResult(
        passed=issue_count == 0,
        issues=issue_count,
        details=(
            f"{issue_count} security issues found"
            if issue_count
            else "No security issues"
        ),
    )


def check_test_coverage() -> CheckResult:
    """Run every test on every core, and check that they pass and cover enough.

    Returns:
        The row. A failing test fails it whatever the coverage says.
    """
    result = run_cmd(
        "poetry run pytest -n auto --cov=src/miri_py --cov-report=term-missing --quiet"
    )

    # Extract coverage percentage
    coverage_pct = 0
    if result.stdout:
        lines = result.stdout.strip().split("\n")
        for line in lines:
            if "TOTAL" in line and "%" in line:
                # Extract percentage from line like "TOTAL    100    50    50%"
                parts = line.split()
                for part in parts:
                    if "%" in part:
                        coverage_pct = int(part.replace("%", ""))
                        break

    ran_clean = result.returncode == 0
    met = ran_clean and coverage_pct >= TARGET_COVERAGE
    coverage = f"Coverage: {coverage_pct}% (target: {TARGET_COVERAGE}%)"
    return CheckResult(
        passed=met,
        issues=0 if met else 1,
        details=coverage
        if ran_clean
        else f"Tests failed; run `make test-ci` to see which. {coverage}",
    )


def create_quality_table(section_name: str, checks: dict[str, CheckResult]) -> Table:
    """Create a quality table for a specific section."""
    table = Table(title=f"{section_name} Quality Report", box=box.ROUNDED)

    table.add_column("Check", style="cyan", no_wrap=True)
    table.add_column("Status", justify="center")
    table.add_column("Issues", justify="center")
    table.add_column("Details", style="dim")

    for check_name, result in checks.items():
        # The row asked whether an emoji appeared in a string to learn
        # whether the check passed; the record says so directly.
        status_style = "green" if result.passed else "red"
        issues_style = "green" if result.issues == 0 else "red"

        table.add_row(
            check_name,
            f"[{status_style}]{result.status}[/{status_style}]",
            f"[{issues_style}]{result.issues}[/{issues_style}]",
            result.details,
        )

    return table


def create_summary_panel(all_checks: dict[str, dict[str, CheckResult]]) -> Panel:
    """Create a summary panel with overall statistics."""
    total_issues = 0
    total_checks = 0
    passed_checks = 0
    mypy_errors = []

    for section_checks in all_checks.values():
        for check_result in section_checks.values():
            total_checks += 1
            total_issues += check_result.issues
            if check_result.passed:
                passed_checks += 1

            # Findings are a field every result has, so this no longer
            # needs to know which check name carries them.
            if check_result.errors:
                mypy_errors = list(check_result.errors)

    pass_rate = (passed_checks / total_checks * 100) if total_checks > 0 else 0

    summary_text = Text()
    summary_text.append("📊 Quality Summary\n\n", style="bold blue")
    summary_text.append(f"Total Checks: {total_checks}\n")
    summary_text.append(f"Passed: {passed_checks}\n", style="green")
    summary_text.append(
        f"Failed: {total_checks - passed_checks}\n",
        style="red" if total_checks - passed_checks > 0 else "green",
    )
    summary_text.append(
        f"Pass Rate: {pass_rate:.1f}%\n",
        style="green" if pass_rate >= 90 else "yellow" if pass_rate >= 70 else "red",
    )
    summary_text.append(
        f"Total Issues: {total_issues}\n", style="red" if total_issues > 0 else "green"
    )

    if total_issues == 0:
        summary_text.append("\n🎉 All quality checks passed!", style="bold green")
    else:
        summary_text.append(
            f"\n⚠️  {total_issues} issues need attention", style="bold yellow"
        )

    # Add top MyPy errors if present
    if mypy_errors:
        summary_text.append(
            f"\n\n🔍 Top {len(mypy_errors)} MyPy Type Errors:\n", style="bold red"
        )
        for i, error in enumerate(mypy_errors, 1):
            summary_text.append(f"{i:2d}. ", style="dim")
            summary_text.append(f"{error}\n", style="red")

    return Panel(summary_text, title="Quality Dashboard Summary", border_style="blue")


def print_miri_logo() -> None:
    """Print clean MIRI-PY logo."""
    logo = """
    ███╗   ███╗██╗██████╗ ██╗      ██████╗ ██╗   ██╗
    ████╗ ████║██║██╔══██╗██║      ██╔══██╗╚██╗ ██╔╝
    ██╔████╔██║██║██████╔╝██║█████╗██████╔╝ ╚████╔╝
    ██║╚██╔╝██║██║██╔══██╗██║╚════╝██╔═══╝   ╚██╔╝
    ██║ ╚═╝ ██║██║██║  ██║██║      ██║        ██║
    ╚═╝     ╚═╝╚═╝╚═╝  ╚═╝╚═╝      ╚═╝        ╚═╝
    """
    console.print(logo, style="bold green")
    console.print(
        "MIRI-PY - Python Implementation Tools - Quality Dashboard",
        style="bold blue",
        justify="center",
    )


def main() -> None:
    """Main function to run the quality dashboard."""
    parser = argparse.ArgumentParser(description="MIRI-py Quality Dashboard")
    parser.add_argument(
        "--section",
        choices=["overall", "src", "tests"],
        help="Show specific section only",
    )
    parser.add_argument("--table", action="store_true", help="Show table format")
    parser.add_argument("--summary", action="store_true", help="Show summary only")

    args = parser.parse_args()

    if not args.summary:
        print_miri_logo()
        console.print()

    # Run all quality checks
    all_checks = {}

    # Overall project checks
    if not args.section or args.section == "overall":
        overall_checks = {
            "Poetry Config": check_poetry_config(),
            "Test Coverage": check_test_coverage(),
        }
        all_checks["Overall"] = overall_checks

    # Source code checks
    if not args.section or args.section == "src":
        src_checks = {
            "Formatting (ruff)": check_formatting("src/miri_py"),
            "Import Sorting (ruff)": check_import_sorting("src/miri_py"),
            "Ruff Linting": check_ruff_linting("src/miri_py"),
            "MyPy Typing": check_mypy_typing("src/miri_py"),
            "Bandit Security": check_bandit_security("src/miri_py"),
        }
        all_checks["Source Code (src/miri_py)"] = src_checks

    # Test code checks
    if not args.section or args.section == "tests":
        test_checks = {
            "Formatting (ruff)": check_formatting("tests"),
            "Import Sorting (ruff)": check_import_sorting("tests"),
            "Ruff Linting": check_ruff_linting("tests"),
        }
        all_checks["Test Code (tests/)"] = test_checks

    # Display results
    if args.summary:
        summary_panel = create_summary_panel(all_checks)
        console.print(summary_panel)
    elif args.table:
        for section_name, checks in all_checks.items():
            table = create_quality_table(section_name, checks)
            console.print(table)
            console.print()
    else:
        # Full dashboard
        for section_name, checks in all_checks.items():
            table = create_quality_table(section_name, checks)
            console.print(table)
            console.print()

        # Show summary
        summary_panel = create_summary_panel(all_checks)
        console.print(summary_panel)

        # Show recommendations
        console.print()
        console.print("🔧 [bold]Quick Fixes:[/bold]")
        console.print("  make qa-fix          # Auto-fix formatting and simple issues")
        console.print("  make ruff-fix        # Fix formatting and import order")
        console.print("  make lint            # Run linting checks")
        console.print("  make type-check      # Run type checking")
        console.print()


if __name__ == "__main__":
    main()
