"""MIRI version command - Show version information."""

import click
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from ...core.version_manager import VersionManager


@click.command("version")
@click.option("--detailed", is_flag=True, help="Show detailed version information")
@click.pass_context
def version(ctx: click.Context, detailed: bool) -> bool:
    """📋 Show MIRI version and component information.

    Displays version information for MIRI and its components,
    including system information and dependency versions.

    Examples:
        miri version                 # Basic version info
        miri version --detailed      # Detailed component versions
    """
    miri_ctx = ctx.obj
    console = miri_ctx.console

    # Get MIRI version
    try:
        miri_version = VersionManager.get_version()
    except Exception:
        miri_version = "unknown"

    if not detailed:
        # Simple version display
        console.print(f"MIRI v{miri_version}")
        return True

    # Detailed version information
    version_text = Text()
    version_text.append("MIRI ", style="bold cyan")
    version_text.append(f"v{miri_version}", style="bold green")
    version_text.append("\n")
    version_text.append("Machine-Readable Interface for Python Packages", style="dim")

    panel = Panel(
        version_text,
        title="🤖 Version Information",
        title_align="left",
        border_style="cyan",
    )

    console.print(panel)

    # Component versions table
    components_table = Table(show_header=True, header_style="bold magenta")
    components_table.add_column("Component", style="cyan", no_wrap=True)
    components_table.add_column("Version", style="green")
    components_table.add_column("Status", style="white")

    components_table.add_row("MIRI Core", miri_version, "✅ Active")
    components_table.add_row("CLI Interface", "2.0", "✅ Unified")
    components_table.add_row("Validation Engine", "6-Layer", "✅ Enhanced")
    components_table.add_row("Quality Analysis", "Multi-Tool", "✅ Integrated")

    # Add dependency versions
    try:
        import click

        components_table.add_row("Click", click.__version__, "✅ Available")
    except:
        components_table.add_row("Click", "Unknown", "❌ Error")

    try:
        import rich

        components_table.add_row("Rich", rich.__version__, "✅ Available")
    except:
        components_table.add_row("Rich", "Unknown", "❌ Error")

    try:
        import pydantic

        components_table.add_row("Pydantic", pydantic.__version__, "✅ Available")
    except:
        components_table.add_row("Pydantic", "Unknown", "❌ Error")

    console.print("\n")
    console.print(components_table)

    return True
