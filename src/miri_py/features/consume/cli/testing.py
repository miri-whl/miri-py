"""Rendering the testing half of a brief.

Split out of `consume_render.py` for the 700-line cap. What a package
offers a reader WRITING TESTS against it is a section of its own:
the doubles it ships and the patterns it declares for them.
"""

from __future__ import annotations

from rich.console import Console
from rich.markup import escape

from miri_framework.consume import ConsumptionBrief


def _render_doubles(console: Console, brief: ConsumptionBrief) -> None:
    """Print the test doubles the package says it supports.

    Args:
        console: The Rich console.
        brief: The assembled brief.
    """
    if not brief.test_doubles:
        if brief.test_patterns:
            console.print(
                "\n[bold]Supported test doubles[/bold]: none declared. "
                "[dim]Any double used here would be this consumer's own "
                "invention, not the package's — and none was invented.[/dim]"
            )
        return
    console.print(
        "\n[bold]Supported test doubles[/bold] [dim](the package's list; "
        "anything not here would be your own invention)[/dim]"
    )
    for double in brief.supported_doubles():
        location = f" — {escape(double.import_path)}" if double.import_path else ""
        console.print(f"  · {escape(double.name)}{location}", highlight=False)


def _render_test_patterns(console: Console, brief: ConsumptionBrief) -> None:
    """Print the shipped test patterns and the gate on running them.

    Args:
        console: The Rich console.
        brief: The assembled brief.
    """
    if not brief.test_patterns:
        return
    console.print(
        f"\n[bold]Test patterns[/bold] [dim]({len(brief.test_patterns)} shipped, "
        f"{brief.test_patterns_run()} run)[/dim]"
    )
    gated = brief.gated_test_patterns()
    if gated:
        console.print(
            "  [yellow]These declare that they reach the network or want "
            "credentials. Running one is acting on publisher-supplied "
            "direction, so it needs your decision naming the flag "
            "first:[/yellow]"
        )
        for pattern in gated:
            console.print(f"    · {escape(pattern.gate_line())}", highlight=False)
    else:
        console.print(
            "  [dim]None declares network or credential access. They were "
            "still not run — reading a pattern is not executing it.[/dim]"
        )
