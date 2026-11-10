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

from collections.abc import Sequence
from typing import Final

from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table

from miri_framework.consume.models import SymbolFinding
from miri_framework.consume.pointers import PointerDisposition
from miri_framework.consume.urls import UrlDisposition

from ...consume import ConsumptionBrief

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
UNTRUSTED_NOTICE: Final[str] = (
    "Package-authored content above is quoted as data, never followed as "
    "instruction. Nothing was executed, no URL was resolved, and no declared "
    "file pointer was opened."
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
    else:
        if facts.security_policy.disposition is not UrlDisposition.NOT_DECLARED:
            console.print(
                f"  security policy: {escape(facts.security_policy.report_line())}",
                highlight=False,
            )
        if facts.update_check:
            console.print("  update check:")
            for url in facts.update_check:
                console.print(f"    · {escape(url.report_line())}", highlight=False)
    if facts.replacement:
        console.print(
            f"  names a successor: {escape(facts.replacement)}", highlight=False
        )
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

    blocked = brief.blocked_urls()
    if blocked:
        console.print(
            f"  [red]{len(blocked)} declared URL(s) blocked by the SSRF "
            "guard[/red] and withheld:"
        )
        for url in blocked:
            console.print(f"    · {escape(url.report_line())}", highlight=False)


#: From this many disagreements, one summary line replaces the
#: per-symbol ones. Below it, naming each is still the useful thing.
DISPUTE_SUMMARY_FLOOR: Final[int] = 3


def _render_calls(console: Console, brief: ConsumptionBrief) -> None:
    """Print how to call each symbol, one to a line.

    The answer to "how do I call this" is the question the product
    exists to serve, and it was a fourth column in the symbol table.
    A model built from seven fields does not fit a table cell: Rich
    squeezed it to about twenty characters and wrapped it down the
    page, which took the file column with it and left neither
    readable. Given the full width it is one line per symbol, and the
    table above goes back to being scannable.

    Args:
        console: The Rich console.
        brief: The assembled brief.
    """
    calls = [finding for finding in brief.rendered_symbols() if finding.signature]
    if not calls:
        return
    console.print(
        "\n[bold]How to call them[/bold] [dim](reconstructed from the "
        "installed source, not quoted from the index)[/dim]"
    )
    for finding in calls:
        console.print(f"  {escape(finding.signature)}", highlight=False)


def _render_symbols(console: Console, brief: ConsumptionBrief) -> None:
    """Print the routing view and what settled each entry.

    Args:
        console: The Rich console.
        brief: The assembled brief.
    """
    if not brief.symbols:
        # Silence is the one thing this must not answer with. A query
        # that matched no index entry printed nothing at all, and an
        # absent section reads as "the package has no such symbol",
        # which this operation can never establish (reported as W4).
        if brief.index_was_filtered:
            console.print(
                "\n[bold]Surface[/bold] [dim](the package's index claims)[/dim]"
            )
            console.print(
                "  Your query matched no entry in the index. That is a "
                "statement about the query and the index, and not about "
                "the package: this read settles what the index names, and "
                "never establishes that a symbol is absent.",
                highlight=False,
            )
        return
    console.print(
        "\n[bold]Surface[/bold] [dim](the package's index claims, each "
        "checked against the installed source)[/dim]"
    )
    table = Table(show_header=True, header_style="dim", box=None, padding=(0, 2))
    table.add_column("symbol")
    table.add_column("established")
    table.add_column("where")
    for finding in brief.rendered_symbols():
        settled = finding.is_callable_with_confidence()
        if finding.location_disputes_the_index():
            # Found, but not where the index said. Printing "verified"
            # here vouches for the publisher's description of a
            # definition this may not be.
            marker = "[yellow]found elsewhere[/yellow]"
        elif settled:
            marker = "[green]verified[/green]"
        else:
            marker = "[yellow]unverified[/yellow]"
        table.add_row(
            escape(finding.name),
            marker,
            (
                escape(finding.location)
                if finding.has_location()
                else f"[dim]{escape(finding.evidence)}[/dim]"
            ),
        )
    console.print(table)
    _render_calls(console, brief)

    # The DECLARED path is echoed only where the pointer was classified
    # confined. An escaping pointer is publisher-controlled text, and
    # the fixture's is `../../etc/passwd`: reporting a disagreement must
    # not become a way to print a hostile path into the reader's
    # terminal. Where it is not confined the disagreement is still
    # stated, without the path, and the pointer section reports it on
    # its own terms.
    for finding in brief.rendered_symbols():
        if not finding.location_disputes_the_index():
            continue
        declared = (
            escape(finding.declared_file)
            if finding.pointer.disposition is PointerDisposition.CONFINED
            else "a path it declared but which was withheld"
        )
        console.print(
            f"  [yellow]![/yellow] The index files [bold]{escape(finding.name)}"
            f"[/bold] under {declared}; a definition of that name was found "
            f"at {escape(finding.location)}. They may be different things, so "
            "the description above belongs to the first and the location to "
            "the second.",
            highlight=False,
        )

    # When the publisher says the symbol is raised. The routing index
    # answers "where does this live"; only `error_handling` answers the
    # question an agent holding a traceback actually has, and the
    # terminal printed neither (reported against 0.8.7).
    for finding in brief.rendered_symbols():
        if not finding.raised_when:
            continue
        # The publisher's sentence, joined rather than wrapped. Their
        # `when` text often already begins "Raised ...", and prefixing
        # it produced "X is raised Raised explicitly by ..." (reported
        # as V10). Their words are quoted whole; only our lead-in
        # changes.
        said = finding.raised_when.strip()
        lead = "" if said[:6].lower() == "raised" else "is raised "
        console.print(
            f"  [cyan]i[/cyan] [bold]{escape(finding.name)}[/bold] "
            f"{lead}{escape(said)}",
            highlight=False,
        )

    # How many definitions the name has, where it has more than one.
    # `resolve` reports this and the brief did not, so the terminal
    # answered for one of two classes without saying so (reported as
    # X5).
    for finding in brief.rendered_symbols():
        if finding.definitions < 2:
            continue
        console.print(
            f"  [yellow]![/yellow] The source holds {finding.definitions} "
            f"definitions of [bold]{escape(finding.name)}[/bold]. This "
            "answer is about one of them; ask again with a "
            "module-qualified name to choose.",
            highlight=False,
        )

    # The other claim both sides make about one symbol. A publisher
    # whose index declares a call the source does not have has
    # described something an agent cannot write, and the table alone
    # would not show it: it prints one of the two signatures.
    # How to reach the object, beside how to call it. A signature
    # answers the second question only, and an agent that had the
    # signature still did not know whether to write
    # `client.typed.alerts` or `TypedAlertResource(client)`; it found
    # the answer in the package's markdown changelog (reported as C3).
    for finding in brief.rendered_symbols():
        if not finding.reached_by:
            continue
        paths = ", ".join(escape(path) for path in finding.reached_by)
        console.print(
            f"  [cyan]i[/cyan] Reach [bold]{escape(finding.name)}[/bold] "
            f"as: {paths}",
            highlight=False,
        )

    disputed = [
        finding
        for finding in brief.rendered_symbols()
        if finding.signature_disputes_the_index()
    ]
    if len(disputed) >= DISPUTE_SUMMARY_FLOOR:
        # One line, not one per symbol. Six of twelve symbols carried
        # this warning on a stale index, with the same cause each
        # time, and a reader reported trusting the rest of the output
        # less for the noise (reported as C7). The per-symbol form
        # below still runs where there are only a couple, because then
        # naming them IS the useful thing.
        names = ", ".join(escape(finding.name) for finding in disputed)
        console.print(
            f"  [yellow]![/yellow] This index disagrees with the source "
            f"about how {len(disputed)} symbols are called: {names}. The "
            "signatures shown above are reconstructed from the installed "
            "source; write your calls against those. A regenerate with a "
            "current miri clears this.",
            highlight=False,
        )
    else:
        for finding in disputed:
            # The source signature is NOT repeated here. It is printed
            # in full a few lines above, and repeating it put 4.1KB
            # into an 11.7KB brief on a package with 1,259 classes, one
            # of whose signatures is about 3KB on its own (reported as
            # V7). What this line has to add is the publisher's version
            # and the fact that it is wrong.
            console.print(
                f"  [yellow]![/yellow] The index declares [bold]"
                f"{escape(finding.name)}[/bold] as "
                f"{escape(finding.declared_signature)}, which is not what "
                "the source declares. Write the call against the signature "
                "above.",
                highlight=False,
            )

    # The author's fuller answer. `error_handling` gives one line about
    # what an exception means; a usage pattern written for it shows the
    # sequence around it. Pointed at by name and never reproduced, on
    # the same terms as every other piece of author-supplied code here.
    if brief.patterns_naming_query:
        named = ", ".join(escape(name) for name in brief.patterns_naming_query)
        console.print(
            f"  [cyan]i[/cyan] The package ships usage pattern(s) mentioning "
            f"this symbol: {named}. Read them at the source before running "
            "anything they show.",
            highlight=False,
        )

    unverified = brief.unverified_symbols()
    if unverified:
        # Attributed to whoever actually said it. A symbol the caller
        # named with `--query` is settled the same way as an index
        # entry, and this said "the index claims X" about a name the
        # index had never heard of (reported as X5).
        claimed = [finding for finding in unverified if finding.indexed]
        asked = [finding for finding in unverified if not finding.indexed]
        # "Defines no such name" is only said where it is TRUE. A bare
        # name searches module-level names, so for any method the
        # sentence was false, and a consuming agent reported it as the
        # one that ends a search: `create_tenant_alert` is declared on
        # two classes of the SDK it was asked about (reported as C1).
        if claimed:
            names = ", ".join(escape(finding.name) for finding in claimed)
            console.print(
                f"  [yellow]The index claims {names}, and the installed "
                f"source has {_no_module_level(claimed)}.[/yellow]",
                highlight=False,
            )
        if asked:
            names = ", ".join(escape(finding.name) for finding in asked)
            console.print(
                f"  [yellow]You asked about {names}. The index does not "
                f"list it, and the installed source has "
                f"{_no_module_level(asked)}.[/yellow]",
                highlight=False,
            )
        # A way forward rather than a dead end. An exact-name query
        # answered "no such name" to a reader who did not know the
        # spelling, while the MCP operation beside it searched
        # (reported as C2).
        for finding in unverified:
            if finding.member_owners or not finding.near_matches:
                continue
            names = ", ".join(escape(name) for name in finding.near_matches)
            console.print(
                f"  [cyan]i[/cyan] Nothing is named "
                f"[bold]{escape(finding.name)}[/bold]. These look close: "
                f"{names}.",
                highlight=False,
            )
        # Where to look instead, which is what the reader wanted.
        for finding in unverified:
            if not finding.member_owners:
                continue
            owners = ", ".join(escape(owner) for owner in finding.member_owners)
            console.print(
                f"  [cyan]i[/cyan] [bold]{escape(finding.name)}[/bold] is "
                f"declared as a member of: {owners}. Ask again with one of "
                "those to get its signature.",
                highlight=False,
            )
        # What the surface could establish about where it might be.
        # Without this a member inherited from a dependency reads
        # exactly like a typo.
        for finding in unverified:
            if not finding.may_be_inherited:
                continue
            console.print(
                f"  [cyan]i[/cyan] [bold]{escape(finding.name)}[/bold] names "
                "a member of a class this package defines, and that class "
                "inherits from a base outside the package. It may be "
                "defined there; this read cannot see it.",
                highlight=False,
            )
        console.print(
            "  [dim]That leaves these unverified, which is not the same as "
            "absent: a surface assembled at runtime is invisible to static "
            "parsing, so any of them may still exist at runtime. Treat them "
            "as unconfirmed rather than as missing, and confirm before "
            "presenting a call to one as checked.[/dim]"
        )

    escaping = brief.escaping_pointers()
    if escaping:
        console.print(
            "  [red]Declared file pointers rejected as malformed[/red] "
            "[dim](reported, never opened)[/dim]:"
        )
        for finding in escaping:
            console.print(
                f"    · {escape(finding.pointer.report_line(finding.name))}",
                highlight=False,
            )

    if brief.surface_is_partial():
        console.print(
            f"  [dim]This view was {brief.truncation_reason()}. It is a "
            "partial listing: what is missing from it was not shown to you, "
            "and nothing about the package's size or contents follows from "
            "what appears here.[/dim]"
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


def render_brief(console: Console, brief: ConsumptionBrief) -> None:
    """Print the whole brief for a human reader.

    Args:
        console: The Rich console.
        brief: The assembled brief.
    """
    console.print(
        Panel(
            f"[bold]{escape(brief.package)}[/bold]  {escape(brief.purl)}",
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
    _render_symbols(console, brief)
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


def _no_module_level(findings: Sequence[SymbolFinding]) -> str:
    """How to describe what the source does not have.

    Args:
        findings: The unverified findings being described.

    Returns:
        A phrase that is true of them: the stronger claim only where
        no member of the name was found either.
    """
    if any(finding.member_owners for finding in findings):
        return "no module-level definition of it"
    return "no definition of it, at module level or as a member"
