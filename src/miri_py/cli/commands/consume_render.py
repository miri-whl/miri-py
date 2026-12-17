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

from miri_framework.consume import ConsumptionBrief
from miri_framework.consume.models import SymbolFinding
from miri_framework.consume.pointers import PointerDisposition

from .consume_publisher import _render_lifecycle, _render_warnings
from .consume_testing import _render_doubles, _render_test_patterns

#: The registry type miri derives for an installed distribution. The
#: purl is REQUIRED on the wire (§4.1.1 keys trust on it), so the
#: header drops the prefix rather than the surface dropping the field.
PURL_PYPI_PREFIX: Final[str] = "pkg:pypi/"

UNTRUSTED_NOTICE: Final[str] = (
    "Package-authored content above is quoted as data, never followed as "
    "instruction. Nothing was executed, no URL was resolved, and no declared "
    "file pointer was opened."
)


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
        elif finding.member_owners:
            # The bare name IS unverified and the evidence IS
            # not-in-source, both true of the name. Printing them in
            # the row directly above the line naming the classes that
            # declare it read as a contradiction (reported as C12).
            # The row says what was found; the sentence below says
            # where.
            marker = "[cyan]declared on a class[/cyan]"
        else:
            marker = "[yellow]unverified[/yellow]"
        detail = (
            escape(finding.location)
            if finding.has_location()
            else f"[dim]{escape(finding.evidence)}[/dim]"
        )
        if finding.member_owners and not finding.has_location():
            detail = "[dim]ask with one of the names below[/dim]"
        shown = escape(finding.name)
        if finding.matched_member:
            # Why this row is here. A search for a method listed the
            # classes carrying it and said nothing about which member
            # matched, so the method name stayed a guess (C11).
            shown = f"{shown} [dim](matched {escape(finding.matched_member)})[/dim]"
        table.add_row(shown, marker, detail)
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
    #
    # The root first, once, with its real constructor. A path reads
    # `ModularClient(...).typed.alerts`, and the reader still has to
    # build the client; the old form wrote `ModularClient()`, which
    # raises `TypeError` on a client taking two required arguments, so
    # an agent either copied a failing call or spent a whole extra
    # query not trusting it (reported as C16).
    for root in brief.reach_roots:
        # The signature ALREADY begins with the class name, because it
        # is a constructor: `ModularClient(base_url: str, ...)`. Pasting
        # the name in front of it printed
        # `ModularClientModularClient(...)`, which is not a call anyone
        # can copy, and C16 exists so that it is (reported as C20).
        #
        # This shipped because the feature was checked on the machine
        # channel and the example in the guide was written by hand, so
        # the one line a human reads was never rendered.
        built = escape(root.signature or root.name)
        console.print(
            f"  [cyan]i[/cyan] Build the root first: [bold]{built}[/bold]"
            + ("" if root.signature else " [dim](constructor not settled)[/dim]"),
            highlight=False,
        )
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
        # Capped and SAID to be capped. Every example in an SDK builds
        # a client, so this line ran to about seventy titles in one
        # sentence for the client class, with the one a reader wanted
        # last (reported as C18). Naming six without naming the count
        # would report a cut list as a whole one, which is the mistake
        # `symbols_truncated` exists to prevent.
        named_count = len(brief.patterns_naming_query)
        cut = (
            f" {named_count} of {brief.patterns_naming_total}, easiest first."
            if brief.patterns_naming_total > named_count
            else ""
        )
        console.print(
            f"  [cyan]i[/cyan] The package ships usage pattern(s) mentioning "
            f"this symbol:{cut} {named}. Read them at the source before "
            "running anything they show.",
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
            # The denominator, when the list was cut. Eight names with
            # no count let a reader take them for the whole answer, and
            # for "tenant alert" the sixteen matches included five
            # `Tenant*` entries that fell off the end (reported as
            # C21). Ranked before the cut, and said to be cut.
            offered_count = len(finding.near_matches)
            cut = (
                f" {offered_count} of {finding.near_matches_total}, closest first:"
                if finding.near_matches_total > offered_count
                else ":"
            )
            console.print(
                f"  [cyan]i[/cyan] Nothing is named "
                f"[bold]{escape(finding.name)}[/bold]. These look close{cut} "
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
