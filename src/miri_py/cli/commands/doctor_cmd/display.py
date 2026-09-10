"""The Rich rendering of a `miri doctor` run.

Presentation only: nothing here decides anything, and every number it
prints comes off the result object.
"""

from __future__ import annotations

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from .models import DiagnosticResult


def display_results(console: Console, result: DiagnosticResult) -> None:
    """Print the diagnostic report.

    Args:
        console: The Rich console to print to.
        result: What the run found.
    """

    # Overall status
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

    # Detailed results by category
    for section, checks in result.findings.items():
        if not checks:
            continue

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

    # Issues
    if result.issues:
        console.print("\n[bold red]❌ Issues Found:[/bold red]")
        for issue in result.issues:
            console.print(f"  • {issue}")

    # Recommendations
    if result.recommendations:
        console.print("\n[bold yellow]💡 Recommendations:[/bold yellow]")
        for recommendation in result.recommendations:
            console.print(f"  • {recommendation}")

    # Fixes applied
    if result.fixes_applied:
        console.print("\n[bold green]🔧 Fixes Applied:[/bold green]")
        for fix in result.fixes_applied:
            console.print(f"  • {fix}")
