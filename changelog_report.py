#!/usr/bin/env python3
"""
Standalone Changelog Validation Report with Rich formatting.
Shows detailed changelog validation results in beautiful Rich tables.
"""

import sys
from pathlib import Path
sys.path.insert(0, 'src')

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.text import Text
from rich.columns import Columns
from rich import box
import time

from miri_py.linter.validators.changelog_validator import ChangelogValidator
from miri_py.core.models import AppConfig
from miri_py.linter.models.results import PackageInfo

def create_changelog_report(package_path: str, package_name: str = None, package_version: str = "1.0.0"):
    """Generate a Rich formatted changelog validation report."""
    console = Console()
    
    # Header
    console.print()
    console.print("🔍 [bold blue]MIRI Layer 6: Changelog Validation Report[/bold blue]", justify="center")
    console.print("=" * 60, style="dim", justify="center")
    console.print()
    
    path = Path(package_path)
    if not path.exists():
        console.print(f"❌ [red]Package not found:[/red] {package_path}")
        return
    
    # Extract package name if not provided
    if not package_name:
        if path.is_file() and path.suffix == '.whl':
            package_name = path.stem.split('-')[0]
        else:
            package_name = path.name
    
    # Show package info
    info_table = Table(show_header=False, box=box.ROUNDED, title="📦 Package Information")
    info_table.add_column("Field", style="cyan", no_wrap=True)
    info_table.add_column("Value", style="white")
    
    info_table.add_row("Name", package_name)
    info_table.add_row("Version", package_version)
    info_table.add_row("Path", str(path))
    info_table.add_row("Type", "wheel" if path.suffix == '.whl' else "source")
    
    console.print(info_table)
    console.print()
    
    # Progress animation
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
        transient=True
    ) as progress:
        task = progress.add_task("🔍 Analyzing changelog compliance...", total=None)
        time.sleep(1)  # Simulate processing
        
        # Run validation
        config = AppConfig()
        validator = ChangelogValidator(config)
        
        package_info = PackageInfo(
            name=package_name,
            version=package_version,
            path=path,
            package_type='wheel' if path.suffix == '.whl' else 'source',
            size_bytes=path.stat().st_size if path.exists() else 0
        )
        
        result = validator.validate(path, package_info)
        progress.update(task, description="✅ Analysis complete!")
        time.sleep(0.5)
    
    # Main Results Panel
    score_color = "green" if result.score >= 90 else "yellow" if result.score >= 70 else "red"
    score_emoji = "🎉" if result.score >= 90 else "👍" if result.score >= 70 else "⚠️"
    
    results_panel = Panel(
        f"[bold {score_color}]{score_emoji} Score: {result.score}/100[/bold {score_color}]\n"
        f"[dim]Changelog files found: {len(result.changelog_files)}[/dim]\n"
        f"[dim]Validation status: {'✅ PASSED' if result.is_valid else '❌ FAILED'}[/dim]",
        title="📊 Overall Results",
        border_style=score_color
    )
    console.print(results_panel)
    console.print()
    
    # Changelog Files Table
    if result.changelog_files:
        files_table = Table(title="📋 Detected Changelog Files", box=box.ROUNDED)
        files_table.add_column("Filename", style="cyan", no_wrap=True)
        files_table.add_column("Format", style="green")
        files_table.add_column("Size", style="yellow", justify="right")
        files_table.add_column("Status", style="bold")
        
        for changelog_file in result.changelog_files:
            files_table.add_row(
                changelog_file.filename,
                changelog_file.format_type.upper(),
                f"{changelog_file.size_bytes:,} bytes",
                "✅ Valid"
            )
        
        console.print(files_table)
        console.print()
    else:
        no_files_panel = Panel(
            "[yellow]No changelog files detected[/yellow]\n"
            "[dim]Common names: CHANGELOG.md, HISTORY.md, NEWS.md, RELEASES.md[/dim]",
            title="📋 Changelog Files",
            border_style="yellow"
        )
        console.print(no_files_panel)
        console.print()
    
    # Issues and Recommendations
    if result.errors or result.warnings:
        issues_table = Table(title="⚠️ Issues Found", box=box.ROUNDED)
        issues_table.add_column("Type", style="bold", no_wrap=True)
        issues_table.add_column("Message", style="white")
        
        for error in result.errors:
            issues_table.add_row("❌ ERROR", error)
        
        for warning in result.warnings:
            issues_table.add_row("⚠️ WARNING", warning)
        
        console.print(issues_table)
        console.print()
    
    # Recommendations
    recommendations = []
    if result.score < 100:
        if len(result.changelog_files) == 0:
            recommendations.append("Add a CHANGELOG.md file using Keep a Changelog format")
        if result.score < 90:
            recommendations.append("Improve changelog structure with proper version headers")
            recommendations.append("Add categorized changes (Added, Changed, Fixed, etc.)")
        recommendations.append("Include release dates in version entries")
        recommendations.append("Document breaking changes with migration guidance")
    
    if recommendations:
        rec_panel = Panel(
            "\n".join(f"• {rec}" for rec in recommendations),
            title="💡 Recommendations",
            border_style="blue"
        )
        console.print(rec_panel)
        console.print()
    
    # Layer 6 Impact Analysis
    impact_table = Table(title="🎯 Layer 6 Impact Analysis", box=box.ROUNDED)
    impact_table.add_column("Metric", style="cyan", no_wrap=True)
    impact_table.add_column("Value", style="white")
    impact_table.add_column("Impact", style="green")
    
    layer_6_weight = 10  # 10% of overall score
    layer_6_contribution = (result.score / 100) * layer_6_weight
    
    impact_table.add_row("Layer 6 Weight", "10%", "Standard MIRI weighting")
    impact_table.add_row("Layer 6 Score", f"{result.score}/100", f"{result.score}% of maximum")
    impact_table.add_row("Overall Contribution", f"+{layer_6_contribution:.1f} points", "To total MIRI score")
    
    if result.score >= 90:
        impact_table.add_row("Quality Tier", "EXEMPLARY", "🎉 Excellent documentation!")
    elif result.score >= 70:
        impact_table.add_row("Quality Tier", "ENHANCED", "👍 Good documentation")
    else:
        impact_table.add_row("Quality Tier", "BASIC", "⚠️ Needs improvement")
    
    console.print(impact_table)
    console.print()
    
    # Summary
    summary_text = f"Layer 6 analysis complete! This package scores {result.score}/100 for changelog validation, "
    summary_text += f"contributing +{layer_6_contribution:.1f} points to the overall MIRI score."
    
    summary_panel = Panel(
        summary_text,
        title="📋 Summary",
        border_style="bright_blue"
    )
    console.print(summary_panel)
    console.print()

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Generate changelog validation report")
    parser.add_argument("package_path", help="Path to package or wheel file")
    parser.add_argument("--name", help="Package name (auto-detected if not provided)")
    parser.add_argument("--version", default="1.0.0", help="Package version")
    
    args = parser.parse_args()
    
    create_changelog_report(args.package_path, args.name, args.version)
