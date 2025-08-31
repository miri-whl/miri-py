#!/usr/bin/env python3
"""Analyze project dependencies with enhanced MIRI linter.

This script analyzes all dependencies of the miri-py project and generates
a comprehensive MIRI compliance report.
"""

import sys
from pathlib import Path
from typing import Any, Dict, List

# Add src to path so we can import miri_py
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root / "src"))

from miri_py.core.models import AppConfig
from miri_py.linter.main import MIRILinter
from miri_py.linter.models.results import ComplianceLevel, LinterReport

# Import Rich for beautiful output
try:
    from rich.console import Console
    from rich.panel import Panel
    from rich.progress import Progress, SpinnerColumn, TextColumn
    from rich.table import Table
    from rich.text import Text

    RICH_AVAILABLE = True
except ImportError:
    RICH_AVAILABLE = False
    print("Rich not available, using plain text output")


def get_project_dependencies() -> List[str]:
    """Get list of project dependencies from pyproject.toml."""
    try:
        import tomllib

        pyproject_path = project_root / "pyproject.toml"
        if pyproject_path.exists():
            with open(pyproject_path, "rb") as f:
                data = tomllib.load(f)

            dependencies = []

            # Poetry format: [tool.poetry.dependencies]
            if (
                "tool" in data
                and "poetry" in data["tool"]
                and "dependencies" in data["tool"]["poetry"]
            ):
                for dep_name, dep_spec in data["tool"]["poetry"][
                    "dependencies"
                ].items():
                    if dep_name != "python":  # Skip Python version requirement
                        dependencies.append(dep_name)

            # Poetry dev dependencies: [tool.poetry.group.dev.dependencies]
            if (
                "tool" in data
                and "poetry" in data["tool"]
                and "group" in data["tool"]["poetry"]
            ):
                for group_name, group_data in data["tool"]["poetry"]["group"].items():
                    if "dependencies" in group_data:
                        for dep_name in group_data["dependencies"]:
                            if dep_name not in dependencies:
                                dependencies.append(dep_name)

            # Legacy Poetry dev dependencies: [tool.poetry.dev-dependencies]
            if (
                "tool" in data
                and "poetry" in data["tool"]
                and "dev-dependencies" in data["tool"]["poetry"]
            ):
                for dep_name in data["tool"]["poetry"]["dev-dependencies"]:
                    if dep_name not in dependencies:
                        dependencies.append(dep_name)

            return sorted(dependencies)
    except Exception as e:
        print(f"Error reading dependencies: {e}")

    # Fallback to common dependencies we know exist
    return ["click", "rich", "pydantic", "pytest", "black", "isort", "mypy"]


def analyze_dependencies(console=None) -> List[LinterReport]:
    """Analyze all project dependencies."""
    dependencies = get_project_dependencies()
    site_packages = project_root / ".venv" / "lib" / "python3.13" / "site-packages"

    if not site_packages.exists():
        if console:
            console.print("[red]❌ Virtual environment not found[/red]")
        else:
            print("❌ Virtual environment not found")
        return []

    linter = MIRILinter(AppConfig(debug=False))  # Disable debug for cleaner output
    reports = []

    if console and RICH_AVAILABLE:
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console,
        ) as progress:
            task = progress.add_task(
                "Analyzing dependencies...", total=len(dependencies)
            )

            for dep_name in dependencies:
                progress.update(task, description=f"Analyzing {dep_name}")

                package_path = site_packages / dep_name
                if package_path.exists():
                    try:
                        report = linter.validate(package_path)
                        reports.append(report)
                    except Exception as e:
                        # Create error report
                        error_report = linter._create_error_report(package_path, str(e))
                        reports.append(error_report)

                progress.advance(task)
    else:
        # Plain text progress
        for i, dep_name in enumerate(dependencies, 1):
            print(f"Analyzing {i}/{len(dependencies)}: {dep_name}")

            package_path = site_packages / dep_name
            if package_path.exists():
                try:
                    report = linter.validate(package_path)
                    reports.append(report)
                except Exception as e:
                    error_report = linter._create_error_report(package_path, str(e))
                    reports.append(error_report)

    return reports


def create_summary_stats(reports: List[LinterReport]) -> Dict[str, Any]:
    """Create summary statistics from reports."""
    if not reports:
        return {}

    scores = [r.overall_score for r in reports]
    compliance_levels = [r.compliance_level for r in reports]

    # Count by compliance level
    level_counts = {}
    for level in ComplianceLevel:
        level_counts[level.value] = sum(1 for cl in compliance_levels if cl == level)

    # Layer scores
    standard_scores = [r.standard_whl_result.score for r in reports]
    miri_scores = [r.miri_compliance_result.score for r in reports]
    quality_scores = [r.quality_assessment_result.score for r in reports]
    practices_scores = [r.best_practices_result.score for r in reports]

    return {
        "total_packages": len(reports),
        "overall_score": {
            "average": sum(scores) / len(scores),
            "min": min(scores),
            "max": max(scores),
        },
        "compliance_levels": level_counts,
        "layer_scores": {
            "standard_whl": sum(standard_scores) / len(standard_scores),
            "miri_compliance": sum(miri_scores) / len(miri_scores),
            "quality_assessment": sum(quality_scores) / len(quality_scores),
            "best_practices": sum(practices_scores) / len(practices_scores),
        },
        "top_performers": sorted(reports, key=lambda r: r.overall_score, reverse=True)[
            :5
        ],
        "needs_improvement": sorted(reports, key=lambda r: r.overall_score)[:5],
    }


def display_results_rich(reports: List[LinterReport], stats: Dict[str, Any]):
    """Display results using Rich formatting."""
    console = Console()

    # Title
    console.print(
        Panel.fit(
            "[bold blue]🧪 MIRI-py Project Dependencies Analysis[/bold blue]",
            border_style="blue",
        )
    )

    # Summary Statistics
    console.print("\n[bold green]📊 Summary Statistics[/bold green]")

    summary_table = Table(show_header=True, header_style="bold magenta")
    summary_table.add_column("Metric", style="cyan")
    summary_table.add_column("Value", style="green")

    summary_table.add_row("Total Packages", str(stats["total_packages"]))
    summary_table.add_row(
        "Average Score", f"{stats['overall_score']['average']:.1f}/100"
    )
    summary_table.add_row(
        "Score Range",
        f"{stats['overall_score']['min']:.1f} - {stats['overall_score']['max']:.1f}",
    )

    console.print(summary_table)

    # Compliance Levels
    console.print("\n[bold green]🎯 Compliance Levels[/bold green]")

    compliance_table = Table(show_header=True, header_style="bold magenta")
    compliance_table.add_column("Level", style="cyan")
    compliance_table.add_column("Count", style="green")
    compliance_table.add_column("Percentage", style="yellow")

    total = stats["total_packages"]
    for level, count in stats["compliance_levels"].items():
        percentage = (count / total * 100) if total > 0 else 0
        compliance_table.add_row(level.title(), str(count), f"{percentage:.1f}%")

    console.print(compliance_table)

    # Layer Scores
    console.print("\n[bold green]🏗️ Validation Layer Scores[/bold green]")

    layer_table = Table(show_header=True, header_style="bold magenta")
    layer_table.add_column("Layer", style="cyan")
    layer_table.add_column("Average Score", style="green")

    for layer, score in stats["layer_scores"].items():
        layer_name = layer.replace("_", " ").title()
        layer_table.add_row(layer_name, f"{score:.1f}/100")

    console.print(layer_table)

    # Top Performers
    console.print("\n[bold green]🏆 Top Performers[/bold green]")

    top_table = Table(show_header=True, header_style="bold magenta")
    top_table.add_column("Package", style="cyan")
    top_table.add_column("Score", style="green")
    top_table.add_column("Compliance", style="yellow")

    for report in stats["top_performers"]:
        top_table.add_row(
            report.package_info.name,
            f"{report.overall_score:.1f}/100",
            report.compliance_level.value.title(),
        )

    console.print(top_table)

    # Needs Improvement
    console.print("\n[bold yellow]⚠️ Needs Improvement[/bold yellow]")

    improve_table = Table(show_header=True, header_style="bold magenta")
    improve_table.add_column("Package", style="cyan")
    improve_table.add_column("Score", style="red")
    improve_table.add_column("Main Issues", style="yellow")

    for report in stats["needs_improvement"]:
        issues = []
        if report.standard_whl_result.errors:
            issues.append(f"{len(report.standard_whl_result.errors)} errors")
        if report.standard_whl_result.warnings:
            issues.append(f"{len(report.standard_whl_result.warnings)} warnings")

        improve_table.add_row(
            report.package_info.name,
            f"{report.overall_score:.1f}/100",
            ", ".join(issues) if issues else "No specific issues",
        )

    console.print(improve_table)


def display_results_plain(reports: List[LinterReport], stats: Dict[str, Any]):
    """Display results using plain text formatting."""
    print("\n" + "=" * 60)
    print("🧪 MIRI-py Project Dependencies Analysis")
    print("=" * 60)

    print(f"\n📊 Summary Statistics:")
    print(f"  Total Packages: {stats['total_packages']}")
    print(f"  Average Score: {stats['overall_score']['average']:.1f}/100")
    print(
        f"  Score Range: {stats['overall_score']['min']:.1f} - {stats['overall_score']['max']:.1f}"
    )

    print(f"\n🎯 Compliance Levels:")
    total = stats["total_packages"]
    for level, count in stats["compliance_levels"].items():
        percentage = (count / total * 100) if total > 0 else 0
        print(f"  {level.title()}: {count} ({percentage:.1f}%)")

    print(f"\n🏗️ Validation Layer Scores:")
    for layer, score in stats["layer_scores"].items():
        layer_name = layer.replace("_", " ").title()
        print(f"  {layer_name}: {score:.1f}/100")

    print(f"\n🏆 Top Performers:")
    for report in stats["top_performers"]:
        print(
            f"  {report.package_info.name}: {report.overall_score:.1f}/100 ({report.compliance_level.value})"
        )

    print(f"\n⚠️ Needs Improvement:")
    for report in stats["needs_improvement"]:
        print(f"  {report.package_info.name}: {report.overall_score:.1f}/100")


def main():
    """Run dependency analysis."""
    console = Console() if RICH_AVAILABLE else None

    if console:
        console.print(
            "[bold blue]🚀 Starting MIRI-py Dependencies Analysis[/bold blue]"
        )
    else:
        print("🚀 Starting MIRI-py Dependencies Analysis")

    # Analyze dependencies
    reports = analyze_dependencies(console)

    if not reports:
        if console:
            console.print("[red]❌ No packages analyzed[/red]")
        else:
            print("❌ No packages analyzed")
        return

    # Generate statistics
    stats = create_summary_stats(reports)

    # Display results
    if RICH_AVAILABLE and console:
        display_results_rich(reports, stats)
    else:
        display_results_plain(reports, stats)

    if console:
        console.print(
            f"\n[bold green]✅ Analysis complete! Analyzed {len(reports)} packages.[/bold green]"
        )
    else:
        print(f"\n✅ Analysis complete! Analyzed {len(reports)} packages.")


if __name__ == "__main__":
    main()
