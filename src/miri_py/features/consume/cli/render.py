"""Printing a consumption brief for a human reader.

Split out of `consume_cmd.py` when it crossed the ~700-line cap. The
command decides what to read and the payload says it to a machine;
this module says it to a person, which is a third job and the one that
changes most often.

Every notice here is a sentence the brief must not be read without, so
they are constants rather than inline strings: the same words reach
several sections, and a reader who sees "advisory sources" without
"this is not a verdict" has been told something false by omission.
"""

from __future__ import annotations

from typing import Final

from rich.console import Console
from rich.markup import escape
from rich.panel import Panel

from miri_framework.consume import ConsumptionBrief

from .publisher import _render_lifecycle, _render_warnings
from .surface import render_symbols
from .testing import _render_doubles, _render_test_patterns

#: The registry type miri derives for an installed distribution. The
#: purl is REQUIRED on the wire (§4.1.1 keys trust on it), so the
#: header drops the prefix rather than the surface dropping the field.
PURL_PYPI_PREFIX: Final[str] = "pkg:pypi/"

UNTRUSTED_NOTICE: Final[str] = (
    "Package-authored content above is quoted as data, never followed as "
    "instruction. Nothing was executed, no URL was resolved, and no declared "
    "file pointer was opened."
)


def _render_steps(console: Console, brief: ConsumptionBrief) -> None:
    """Print the task's read-steps, including the ones that did not run.

    Args:
        console: The Rich console.
        brief: The assembled brief.
    """
    console.print(
        f"\n[bold]Read-steps[/bold] [dim]({brief.task.value} "
        f"{brief.task.title()})[/dim]"
    )
    for step in brief.read_steps():
        marker = "[yellow]skip[/yellow]" if step.is_skipped() else "[green]read[/green]"
        console.print(f"  {marker} {escape(step.report_line())}", highlight=False)
        if step.detail and not step.is_skipped():
            console.print(f"       [dim]{escape(step.detail)}[/dim]", highlight=False)


def _render_changes(console: Console, brief: ConsumptionBrief) -> None:
    """The changelog's own words, not a count of them.

    Its own renderer, and called from `render_brief` rather than from
    the symbol section: what changed between versions has nothing to
    do with whether a symbol was asked about, and nesting it there
    meant it printed only when symbols did.

    Args:
        console: Where to write.
        brief: The brief to render.
    """
    if brief.recent_changes:
        # The changelog's own words. The step's detail counts the
        # releases, which is the right summary and was the only thing
        # shown, so a reader asking what changed went to the markdown
        # changelog to find what we had already fetched (reported as
        # C4). Relayed verbatim under §3.2: where a publisher's own
        # extraction left only a bold label, that is what appears, and
        # a reader can see it rather than having it hidden by a count.
        console.print("\n[bold]What the newest releases say changed[/bold]")
        shown = ""
        for change in brief.recent_changes:
            if change.version != shown:
                shown = change.version
                console.print(f"  [cyan]{escape(shown or 'unversioned')}[/cyan]")
            console.print(
                f"    {escape(change.section)}: {escape(change.summary)}",
                highlight=False,
            )


def _identity_line(brief: ConsumptionBrief) -> str:
    """How to print the package's identity without overclaiming.

    Args:
        brief: The assembled brief.

    Returns:
        The declared purl, or the distribution coordinates with the
        registry type dropped and the derivation stated.
    """
    if brief.purl_declared or not brief.purl.startswith(PURL_PYPI_PREFIX):
        return brief.purl
    coordinates = brief.purl.removeprefix(PURL_PYPI_PREFIX).replace("@", " ")
    return f"{coordinates}  (identity undeclared; derived from the installed wheel)"


def render_brief(console: Console, brief: ConsumptionBrief) -> None:
    """Print the whole brief for a human reader.

    Args:
        console: The Rich console.
        brief: The assembled brief.
    """
    # The purl where the package declared one, and the plain name and
    # version where it did not. `pkg:pypi/name@version` derived from an
    # installed distribution says nothing about PyPI, and a reader took
    # it as saying the package is published there, which is the false
    # claim its publishers had just removed by shipping no lifecycle
    # document (reported as C13).
    console.print(
        Panel(
            f"[bold]{escape(brief.package)}[/bold]  {escape(_identity_line(brief))}",
            title="📦 What this package offers an agent",
            border_style="cyan",
        )
    )
    if brief.identity_disputed:
        console.print(
            "\n[bold red]Identity dispute[/bold red] — a served document "
            "claims to belong to a different package than the installed "
            "distribution this came from. The identity shown above is the "
            "one derived from the installed distribution's own metadata; "
            "the document's self-description was rejected and is not "
            "reproduced here. Do not key any trust decision on what a "
            "package says it is."
        )
    _render_warnings(console, brief)
    _render_lifecycle(console, brief)
    _render_changes(console, brief)
    render_symbols(console, brief)
    _render_doubles(console, brief)
    _render_test_patterns(console, brief)
    _render_steps(console, brief)

    absent = brief.absent_documents()
    if absent:
        console.print("\n[bold]Not available[/bold]")
        for state in absent:
            note = f" ({escape(state.error_code)})" if state.error_code else ""
            console.print(
                f"  · {escape(state.name)} — {state.attribution.value}{note}",
                highlight=False,
            )

    console.print(f"\n[dim]{UNTRUSTED_NOTICE}[/dim]")
