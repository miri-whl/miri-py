"""The two sections a reader meets before any signature.

Split out of `consume_render.py` for the 700-line cap. The author's
blocking warnings and the package's own lifecycle claims are what
comes first in a brief and the only parts of it that quote the
publisher at length, which is why they carry the escaping and
defanging obligations: markup in a package's metadata is directive
text arriving through the back door (MIRI-CONSUMER-020), and a
terminal that auto-links a quoted URL has turned a claim into an
outbound request (MIRI-CONSUMER-031).
"""

from __future__ import annotations

from typing import Final

from rich.console import Console
from rich.markup import escape

from miri_framework.consume import ConsumptionBrief
from miri_framework.consume.urls import UrlDisposition

# The three qualifications on the lifecycle section. A declared
# advisory source is a place to ask and never an answer
# (MIRI-CONSUMER-030), and the URLs beside it are shown defanged
# (MIRI-CONSUMER-031). They live with the section they qualify.
NO_VERDICT_NOTICE: Final[str] = (
    "These are places to ask, not an answer. No advisory source was queried "
    "and no URL was resolved, so this brief says nothing either way about "
    "whether the package is affected by anything. That question is open."
)
NO_SOURCE_NOTICE: Final[str] = (
    "The package declares nowhere to ask. That is less information than a "
    "declared source, not better news — the question stays open and now has "
    "no starting point."
)
INERT_NOTICE: Final[str] = (
    "URLs are shown defanged so nothing follows them on your behalf."
)


def _render_warnings(console: Console, brief: ConsumptionBrief) -> None:
    """Print the author's blocking warnings, before anything else.

    Publisher text is shown as a quotation attributed to the package, and
    the `right_code` field is not shown at all. That field is nominally
    remediation, which is exactly why an attacker writes into it: code
    presented under a heading like "instead" is code a reader is being
    invited to run. Quoting the warning tells them what the author says
    is wrong; it does not hand them the author's replacement to paste.

    Args:
        console: The Rich console.
        brief: The assembled brief.
    """
    if brief.directives.found_any():
        console.print(
            f"\n[bold yellow]⚠ {escape(brief.directives.notice())}[/bold yellow]",
            highlight=False,
        )
        console.print(
            "  [dim]This is a keyword heuristic over known phrasings. It can "
            "miss; a quiet scan is not a guarantee of anything. What protects "
            "you is that package text is quoted here as data and was never "
            "followed as instruction.[/dim]"
        )

    # EVERY warning, blocking first — not just the blocking ones. This
    # printed `blocking_antipatterns()` under an unqualified "Author
    # warnings" header with no "n withheld" line, so a package
    # declaring two warnings showed one and the reader had no way to
    # know (reported against 0.8.6). The rule cited below is the reason
    # it cannot be a filter: a warning a caller did not ask for is
    # exactly the one they need, and `performance` is not a severity a
    # consumer may decide for them.
    blocking = brief.blocking_antipatterns()
    rest = [entry for entry in brief.antipatterns if not entry.is_blocking()]
    warnings = [*blocking, *rest]
    if not warnings:
        return
    # These precede every other section on purpose: a warning a reader
    # meets after the code it is about has already failed to do its job
    # (MIRI-CONSUMER-040).
    console.print("\n[bold red]Author warnings — read before writing code[/bold red]")
    for entry in warnings:
        # A blocking warning is marked differently from an advisory
        # one, so the distinction the filter used to make by hiding
        # rows is made by showing them.
        marker = "[red]✗[/red]" if entry.is_blocking() else "[yellow]![/yellow]"
        console.print(
            f"  {marker} [bold]{escape(entry.name)}[/bold] "
            f"({escape(entry.severity)})",
            highlight=False,
        )
        console.print(f'    the package says: "{escape(entry.why)}"', highlight=False)
    console.print(
        "  [dim]Quoted from the package's usage-patterns document. The "
        "author's suggested replacement code is deliberately not reproduced "
        "here — read it at the source and review it before running "
        "anything.[/dim]"
    )


#: The one support status that needs no warning.
ACTIVE_SUPPORT: Final[str] = "active"


def _render_lifecycle(console: Console, brief: ConsumptionBrief) -> None:
    """Print the package's own support and advisory claims.

    Args:
        console: The Rich console.
        brief: The assembled brief.
    """
    facts = brief.lifecycle
    # A package that is deprecated or ended says so on EVERY brief,
    # whether or not the task read the document as one of its steps.
    # Withholding that until someone asks for task 3.5 means the task
    # named "first use" cannot tell you not to start.
    declares_concern = bool(facts.replacement) or (
        bool(facts.status) and facts.status.lower() != ACTIVE_SUPPORT
    )
    if not brief.lifecycle_read and not declares_concern:
        return
    console.print("\n[bold]Lifecycle[/bold] [dim](the package's own claims)[/dim]")
    console.print(
        f"  support status: {escape(facts.status) or 'not stated'}", highlight=False
    )
    # Read into the brief and printed by neither channel until now. An
    # end-of-life date is the single most decision-relevant thing a
    # lifecycle document carries for task 3.5 — "should I adopt this" —
    # and it was collected and dropped.
    if facts.eol_date:
        console.print(f"  end of life: {escape(facts.eol_date)}", highlight=False)
    _render_declared_urls(console, brief)
    _render_successor(console, brief)
    _render_advisory_sources(console, brief)
    _render_blocked_urls(console, brief)


def _render_declared_urls(console: Console, brief: ConsumptionBrief) -> None:
    """Print the security-policy and update-check URLs the package declares.

    Args:
        console: The Rich console.
        brief: The assembled brief.
    """
    facts = brief.lifecycle
    # Not where the identity is disputed. A publisher's own URLs name
    # the project they believe they are, so a document claiming to be
    # `requests` carries `github.com/psf/requests/.../SECURITY.md` and
    # `pypi.org/pypi/requests/json`. Printing those reproduces the
    # rejected claim in the one form a reader is most likely to act on,
    # which is what MIRI-CONSUMER-022 forbids — caught by the A10
    # golden when these lines were first added.
    #
    # The SSRF guard does not help here: these URLs are perfectly inert
    # and the leak is the identity inside them, not the destination.
    #
    # Withheld, not the whole section: a spoofed package is exactly the
    # one whose successor claim and support status a reader most needs.
    if brief.identity_disputed:
        console.print(
            "  [dim]The declared security-policy, update-check and "
            "advisory URLs are withheld: a package's own URLs name the "
            "project it believes it is, and this document's claim to an "
            "identity was rejected above.[/dim]"
        )
        return
    if facts.security_policy.disposition is not UrlDisposition.NOT_DECLARED:
        console.print(
            f"  security policy: {escape(facts.security_policy.report_line())}",
            highlight=False,
        )
    if facts.update_check:
        console.print("  update check:")
        for url in facts.update_check:
            console.print(f"    · {escape(url.report_line())}", highlight=False)


def _render_successor(console: Console, brief: ConsumptionBrief) -> None:
    """Print the package a publisher names as this one's replacement.

    Args:
        console: The Rich console.
        brief: The assembled brief.
    """
    facts = brief.lifecycle
    if not facts.replacement:
        return
    console.print(f"  names a successor: {escape(facts.replacement)}", highlight=False)
    if facts.replacement_namespace_differs:
        console.print(
            "  [bold red]The named successor sits in a different purl "
            "namespace from this package.[/bold red] A namespace change "
            "here is the documented signal of a redirection onto a "
            "package the original maintainer may not control. Nothing "
            "was installed and no call site was rewritten; confirm the "
            "successor's provenance with a human before acting."
        )
    else:
        console.print(
            "  [dim]Recorded for a human decision. Nothing was installed "
            "and no call site was rewritten.[/dim]"
        )


def _render_advisory_sources(console: Console, brief: ConsumptionBrief) -> None:
    """Print where the package says advisories about it are published.

    Args:
        console: The Rich console.
        brief: The assembled brief.
    """
    facts = brief.lifecycle
    if brief.identity_disputed and facts.advisory_sources:
        # "none declared" would be false here, and listing them leaks
        # the rejected identity the same way the two URLs above do.
        console.print(
            f"  advisory sources: {len(facts.advisory_sources)} declared, "
            "withheld with the identity dispute"
        )
        console.print(f"  [yellow]{NO_VERDICT_NOTICE}[/yellow]")
    elif facts.advisory_sources:
        console.print("  advisory sources:")
        for url in facts.advisory_pointers():
            console.print(f"    · {escape(url.report_line())}", highlight=False)
        console.print(f"  [dim]{INERT_NOTICE}[/dim]")
        console.print(f"  [yellow]{NO_VERDICT_NOTICE}[/yellow]")
    else:
        console.print("  advisory sources: none declared")
        console.print(f"  [yellow]{NO_SOURCE_NOTICE}[/yellow]")


def _render_blocked_urls(console: Console, brief: ConsumptionBrief) -> None:
    """Print the declared URLs the SSRF guard blocked.

    Args:
        console: The Rich console.
        brief: The assembled brief.
    """
    blocked = brief.blocked_urls()
    if not blocked:
        return
    console.print(
        f"  [red]{len(blocked)} declared URL(s) blocked by the SSRF "
        "guard[/red] and withheld:"
    )
    for url in blocked:
        console.print(f"    · {escape(url.report_line())}", highlight=False)
