#!/usr/bin/env python3
"""Quality Dashboard Script for MIRI-py

This script generates a comprehensive quality dashboard showing all code quality issues
that need to be addressed, with separate sections for production code (src/miri_py/)
and test code (tests/), with beautiful Rich formatting.
"""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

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


def run_cmd(cmd: str, capture_output: bool = True) -> subprocess.CompletedProcess:
    """Run a shell command and return the result."""
    try:
        result = subprocess.run(
            cmd,
            shell=True,
            capture_output=capture_output,
            text=True,
            cwd=Path.cwd()
        )
        return result
    except Exception as e:
        console.print(f"[red]Error running command '{cmd}': {e}[/red]")
        return subprocess.CompletedProcess(cmd, 1, "", str(e))


def check_poetry_config() -> Dict[str, any]:
    """Check Poetry configuration."""
    result = run_cmd("poetry check")
    return {
        "status": "✅ PASS" if result.returncode == 0 else "❌ FAIL",
        "issues": 0 if result.returncode == 0 else 1,
        "details": result.stderr if result.returncode != 0 else "Configuration valid"
    }


def check_black_formatting(target_dir: str) -> Dict[str, any]:
    """Check Black code formatting."""
    result = run_cmd(f"poetry run black --check --quiet {target_dir}")
    return {
        "status": "✅ PASS" if result.returncode == 0 else "❌ FAIL",
        "issues": 0 if result.returncode == 0 else 1,
        "details": "All files properly formatted" if result.returncode == 0 else "Formatting issues found"
    }


def check_isort_imports(target_dir: str) -> Dict[str, any]:
    """Check import sorting with isort."""
    result = run_cmd(f"poetry run isort --check-only --quiet {target_dir}")
    return {
        "status": "✅ PASS" if result.returncode == 0 else "❌ FAIL", 
        "issues": 0 if result.returncode == 0 else 1,
        "details": "All imports properly sorted" if result.returncode == 0 else "Import sorting issues found"
    }


def check_ruff_linting(target_dir: str) -> Dict[str, any]:
    """Check Ruff linting."""
    # Get statistics
    stats_result = run_cmd(f"poetry run ruff check {target_dir} --statistics")
    
    # Count issues
    issues_count = 0
    if stats_result.stdout:
        for line in stats_result.stdout.strip().split('\n'):
            if line and line[0].isdigit():
                issues_count += int(line.split()[0])
    
    return {
        "status": "✅ PASS" if issues_count == 0 else "❌ FAIL",
        "issues": issues_count,
        "details": f"{issues_count} linting issues found" if issues_count > 0 else "No linting issues"
    }


def check_mypy_typing(target_dir: str) -> Dict[str, any]:
    """Check MyPy type checking."""
    result = run_cmd(f"poetry run mypy {target_dir}")
    
    # Count errors from output
    error_count = 0
    if result.stdout:
        lines = result.stdout.strip().split('\n')
        for line in lines:
            if 'error:' in line.lower():
                error_count += 1
    
    return {
        "status": "✅ PASS" if error_count == 0 else "❌ FAIL",
        "issues": error_count,
        "details": f"{error_count} type errors found" if error_count > 0 else "No type errors"
    }


def check_bandit_security(target_dir: str) -> Dict[str, any]:
    """Check Bandit security analysis."""
    result = run_cmd(f"poetry run bandit -r {target_dir} --severity-level medium --quiet")
    
    # Count issues from output
    issue_count = 0
    if result.stdout:
        lines = result.stdout.strip().split('\n')
        for line in lines:
            if 'Issue:' in line:
                issue_count += 1
    
    return {
        "status": "✅ PASS" if issue_count == 0 else "❌ FAIL",
        "issues": issue_count,
        "details": f"{issue_count} security issues found" if issue_count > 0 else "No security issues"
    }


def check_test_coverage() -> Dict[str, any]:
    """Check test coverage."""
    result = run_cmd("poetry run pytest --cov=src/miri_py --cov-report=term-missing --quiet")
    
    # Extract coverage percentage
    coverage_pct = 0
    if result.stdout:
        lines = result.stdout.strip().split('\n')
        for line in lines:
            if 'TOTAL' in line and '%' in line:
                # Extract percentage from line like "TOTAL    100    50    50%"
                parts = line.split()
                for part in parts:
                    if '%' in part:
                        coverage_pct = int(part.replace('%', ''))
                        break
    
    target_coverage = 80
    return {
        "status": "✅ PASS" if coverage_pct >= target_coverage else "❌ FAIL",
        "issues": 0 if coverage_pct >= target_coverage else 1,
        "details": f"Coverage: {coverage_pct}% (target: {target_coverage}%)"
    }


def create_quality_table(section_name: str, checks: Dict[str, Dict]) -> Table:
    """Create a quality table for a specific section."""
    table = Table(title=f"{section_name} Quality Report", box=box.ROUNDED)
    
    table.add_column("Check", style="cyan", no_wrap=True)
    table.add_column("Status", justify="center")
    table.add_column("Issues", justify="center")
    table.add_column("Details", style="dim")
    
    for check_name, result in checks.items():
        status_style = "green" if "✅" in result["status"] else "red"
        issues_style = "green" if result["issues"] == 0 else "red"
        
        table.add_row(
            check_name,
            f"[{status_style}]{result['status']}[/{status_style}]",
            f"[{issues_style}]{result['issues']}[/{issues_style}]",
            result["details"]
        )
    
    return table


def create_summary_panel(all_checks: Dict[str, Dict[str, Dict]]) -> Panel:
    """Create a summary panel with overall statistics."""
    total_issues = 0
    total_checks = 0
    passed_checks = 0
    
    for section_checks in all_checks.values():
        for check_result in section_checks.values():
            total_checks += 1
            total_issues += check_result["issues"]
            if check_result["issues"] == 0:
                passed_checks += 1
    
    pass_rate = (passed_checks / total_checks * 100) if total_checks > 0 else 0
    
    summary_text = Text()
    summary_text.append("📊 Quality Summary\n\n", style="bold blue")
    summary_text.append(f"Total Checks: {total_checks}\n")
    summary_text.append(f"Passed: {passed_checks}\n", style="green")
    summary_text.append(f"Failed: {total_checks - passed_checks}\n", style="red" if total_checks - passed_checks > 0 else "green")
    summary_text.append(f"Pass Rate: {pass_rate:.1f}%\n", style="green" if pass_rate >= 90 else "yellow" if pass_rate >= 70 else "red")
    summary_text.append(f"Total Issues: {total_issues}\n", style="red" if total_issues > 0 else "green")
    
    if total_issues == 0:
        summary_text.append("\n🎉 All quality checks passed!", style="bold green")
    else:
        summary_text.append(f"\n⚠️  {total_issues} issues need attention", style="bold yellow")
    
    return Panel(summary_text, title="Quality Dashboard Summary", border_style="blue")


def print_miri_logo():
    """Print MIRI-PY logo with image and text side by side."""
    from pathlib import Path
    
    # ASCII art version of the MIRI logo (circular design with M pattern)
    logo_image = """
    ╭─────────────╮
    │   ▓▓▓▓▓▓▓   │
    │ ▓▓▓▓▓▓▓▓▓▓▓ │
    │▓▓▓▓▓▓▓▓▓▓▓▓▓│
    │▓▓█▓▓▓▓▓▓▓█▓▓│
    │▓▓██▓▓▓▓▓██▓▓│
    │▓▓▓██▓▓▓██▓▓▓│
    │▓▓▓▓██▓██▓▓▓▓│
    │▓▓▓▓▓███▓▓▓▓▓│
    │▓▓▓▓▓▓▓▓▓▓▓▓▓│
    │ ▓▓▓▓▓▓▓▓▓▓▓ │
    │   ▓▓▓▓▓▓▓   │
    ╰─────────────╯
    """
    
    # MIRI-PY text art
    miri_text = """
    ███╗   ███╗██╗██████╗ ██╗      ██████╗ ██╗   ██╗
    ████╗ ████║██║██╔══██╗██║      ██╔══██╗╚██╗ ██╔╝
    ██╔████╔██║██║██████╔╝██║█████╗██████╔╝ ╚████╔╝ 
    ██║╚██╔╝██║██║██╔══██╗██║╚════╝██╔═══╝   ╚██╔╝  
    ██║ ╚═╝ ██║██║██║  ██║██║      ██║        ██║   
    ╚═╝     ╚═╝╚═╝╚═╝  ╚═╝╚═╝      ╚═╝        ╚═╝   
    """
    
    # Try to display the actual image if possible
    image_path = Path("assets/img/miri-green.png")
    if image_path.exists():
        try:
            # Try using Rich's experimental image support
            from rich.console import Console
            from rich.columns import Columns
            from rich.panel import Panel
            
            # Create panels for logo and text
            logo_panel = Panel(logo_image, style="green", border_style="green", title="MIRI")
            text_panel = Panel(miri_text, style="bold green", border_style="blue", title="MIRI-PY")
            
            # Display side by side
            columns = Columns([logo_panel, text_panel], equal=False, expand=False)
            console.print(columns)
            console.print("Python Implementation Tools - Quality Dashboard", style="bold blue", justify="center")
            return
        except Exception:
            pass
    
    # Fallback to combined display
    combined_logo = f"""
    ╭─────────────╮    ███╗   ███╗██╗██████╗ ██╗      ██████╗ ██╗   ██╗
    │   ▓▓▓▓▓▓▓   │    ████╗ ████║██║██╔══██╗██║      ██╔══██╗╚██╗ ██╔╝
    │ ▓▓▓▓▓▓▓▓▓▓▓ │    ██╔████╔██║██║██████╔╝██║█████╗██████╔╝ ╚████╔╝ 
    │▓▓▓▓▓▓▓▓▓▓▓▓▓│    ██║╚██╔╝██║██║██╔══██╗██║╚════╝██╔═══╝   ╚██╔╝  
    │▓▓█▓▓▓▓▓▓▓█▓▓│    ██║ ╚═╝ ██║██║██║  ██║██║      ██║        ██║   
    │▓▓██▓▓▓▓▓██▓▓│    ╚═╝     ╚═╝╚═╝╚═╝  ╚═╝╚═╝      ╚═╝        ╚═╝   
    │▓▓▓██▓▓▓██▓▓▓│
    │▓▓▓▓██▓██▓▓▓▓│
    │▓▓▓▓▓███▓▓▓▓▓│
    │▓▓▓▓▓▓▓▓▓▓▓▓▓│
    │ ▓▓▓▓▓▓▓▓▓▓▓ │
    │   ▓▓▓▓▓▓▓   │
    ╰─────────────╯
    """
    
    console.print(combined_logo, style="bold green")
    console.print("MIRI-PY - Python Implementation Tools - Quality Dashboard", style="bold blue", justify="center")


def main():
    """Main function to run the quality dashboard."""
    parser = argparse.ArgumentParser(description="MIRI-py Quality Dashboard")
    parser.add_argument("--section", choices=["overall", "src", "tests"], 
                       help="Show specific section only")
    parser.add_argument("--table", action="store_true", 
                       help="Show table format")
    parser.add_argument("--summary", action="store_true", 
                       help="Show summary only")
    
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
            "Black Formatting": check_black_formatting("src/miri_py"),
            "Import Sorting": check_isort_imports("src/miri_py"),
            "Ruff Linting": check_ruff_linting("src/miri_py"),
            "MyPy Typing": check_mypy_typing("src/miri_py"),
            "Bandit Security": check_bandit_security("src/miri_py"),
        }
        all_checks["Source Code (src/miri_py)"] = src_checks
    
    # Test code checks
    if not args.section or args.section == "tests":
        test_checks = {
            "Black Formatting": check_black_formatting("tests"),
            "Import Sorting": check_isort_imports("tests"),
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
        console.print("  make format          # Fix formatting (Black + isort)")
        console.print("  make lint            # Run linting checks")
        console.print("  make type-check      # Run type checking")
        console.print()


if __name__ == "__main__":
    main()
