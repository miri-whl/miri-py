"""Printing the symbols of a consumption brief, and what qualifies each one.

The section opens with a table, one row per symbol, and then says in
sentences what a row can't: that the index and the source disagree, how
to reach an object, where a name might live instead. Each kind of
sentence is one function that returns its lines, and `render_symbols`
prints them in reading order. The reason a sentence exists, and the
report that asked for it, is kept beside it.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Sequence
from typing import Final

from rich.console import Console
from rich.markup import escape
from rich.table import Table

from miri_framework.consume import ConsumptionBrief
from miri_framework.consume.models import SymbolFinding
from miri_framework.consume.pointers import PointerDisposition

#: From this many disagreements, one summary line replaces the
#: per-symbol ones. Below it, naming each is still the useful thing.
DISPUTE_SUMMARY_FLOOR: Final[int] = 3

_INFO: Final[str] = "  [cyan]i[/cyan]"
_WARNING: Final[str] = "  [yellow]![/yellow]"


def render_symbols(console: Console, brief: ConsumptionBrief) -> None:
    """Print the routing view and what settled each entry.

    Args:
        console: The Rich console.
        brief: The assembled brief.
    """
    if not brief.symbols:
        _render_no_match(console, brief)
        return
    console.print(
        "\n[bold]Surface[/bold] [dim](the package's index claims, each "
        "checked against the installed source)[/dim]"
    )
    console.print(_symbol_table(brief.rendered_symbols()))
    _render_calls(console, brief)
    for notices in _NOTICES:
        _print_lines(console, notices(brief))
    _render_unverified(console, brief.unverified_symbols())
    _render_escaping_pointers(console, brief.escaping_pointers())
    if brief.surface_is_partial():
        console.print(
            f"  [dim]This view was {brief.truncation_reason()}. It is a "
            "partial listing: what is missing from it was not shown to you, "
            "and nothing about the package's size or contents follows from "
            "what appears here.[/dim]"
        )


def _print_lines(console: Console, lines: Iterable[str]) -> None:
    """Print lines as written, without Rich colouring the numbers in them.

    Args:
        console: The Rich console.
        lines: The lines, as Rich markup.
    """
    for line in lines:
        console.print(line, highlight=False)


def _names(names: Iterable[str]) -> str:
    """Join names for a sentence, safe to print as markup.

    Args:
        names: The names.

    Returns:
        The names, escaped and separated by commas.
    """
    return ", ".join(escape(name) for name in names)


def _render_no_match(console: Console, brief: ConsumptionBrief) -> None:
    """Say that a query matched nothing, where there was a query.

    Silence is the one thing this must not answer with. A query that
    matched no index entry printed nothing at all, and an absent
    section reads as "the package has no such symbol", which this
    operation can never establish (reported as W4).

    Args:
        console: The Rich console.
        brief: The assembled brief, which holds no symbols.
    """
    if not brief.index_was_filtered:
        return
    console.print("\n[bold]Surface[/bold] [dim](the package's index claims)[/dim]")
    console.print(
        "  Your query matched no entry in the index. That is a "
        "statement about the query and the index, and not about "
        "the package: this read settles what the index names, and "
        "never establishes that a symbol is absent.",
        highlight=False,
    )


def _symbol_table(findings: Sequence[SymbolFinding]) -> Table:
    """Lay the symbols out, one to a row.

    Args:
        findings: The symbols, in reporting order.

    Returns:
        The table.
    """
    table = Table(show_header=True, header_style="dim", box=None, padding=(0, 2))
    table.add_column("symbol")
    table.add_column("established")
    table.add_column("where")
    for finding in findings:
        table.add_row(_shown_name(finding), _established(finding), _where(finding))
    return table


def _shown_name(finding: SymbolFinding) -> str:
    """The symbol's name, with why its row is here.

    A search for a method listed the classes carrying it and said
    nothing about which member matched, so the method name stayed a
    guess (reported as C11).

    Args:
        finding: The symbol.

    Returns:
        The first cell.
    """
    shown = escape(finding.name)
    if not finding.matched_member:
        return shown
    return f"{shown} [dim](matched {escape(finding.matched_member)})[/dim]"


def _established(finding: SymbolFinding) -> str:
    """What was established about the symbol, in a word or two.

    Args:
        finding: The symbol.

    Returns:
        The second cell.
    """
    if finding.location_disputes_the_index():
        # Found, but not where the index said. Printing "verified"
        # here vouches for the publisher's description of a
        # definition this may not be.
        return "[yellow]found elsewhere[/yellow]"
    if finding.is_callable_with_confidence():
        return "[green]verified[/green]"
    if finding.member_owners:
        # The bare name IS unverified and the evidence IS
        # not-in-source, both true of the name. Printing them in
        # the row directly above the line naming the classes that
        # declare it read as a contradiction (reported as C12).
        # The row says what was found; the sentence below says
        # where.
        return "[cyan]declared on a class[/cyan]"
    return "[yellow]unverified[/yellow]"


def _where(finding: SymbolFinding) -> str:
    """Where the symbol is, or what a reader has instead.

    Args:
        finding: The symbol.

    Returns:
        The third cell.
    """
    if finding.has_location():
        return escape(finding.location)
    if finding.member_owners:
        return "[dim]ask with one of the names below[/dim]"
    return f"[dim]{escape(finding.evidence)}[/dim]"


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
    _print_lines(console, (f"  {escape(finding.signature)}" for finding in calls))


def _location_disputes(brief: ConsumptionBrief) -> Iterator[str]:
    """Where the index files a symbol under another file than the source.

    The DECLARED path is echoed only where the pointer was classified
    confined. An escaping pointer is publisher-controlled text, and
    the fixture's is `../../etc/passwd`: reporting a disagreement must
    not become a way to print a hostile path into the reader's
    terminal. Where it is not confined the disagreement is still
    stated, without the path, and the pointer section reports it on
    its own terms.

    Args:
        brief: The assembled brief.

    Yields:
        One line for each such symbol.
    """
    for finding in brief.rendered_symbols():
        if not finding.location_disputes_the_index():
            continue
        declared = (
            escape(finding.declared_file)
            if finding.pointer.disposition is PointerDisposition.CONFINED
            else "a path it declared but which was withheld"
        )
        yield (
            f"{_WARNING} The index files [bold]{escape(finding.name)}"
            f"[/bold] under {declared}; a definition of that name was found "
            f"at {escape(finding.location)}. They may be different things, so "
            "the description above belongs to the first and the location to "
            "the second."
        )


def _raised_when(brief: ConsumptionBrief) -> Iterator[str]:
    """When the publisher says an exception is raised.

    The routing index answers "where does this live"; only
    `error_handling` answers the question an agent holding a traceback
    actually has, and the terminal printed neither (reported against
    0.8.7).

    Args:
        brief: The assembled brief.

    Yields:
        One line for each symbol that has the claim.
    """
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
        yield f"{_INFO} [bold]{escape(finding.name)}[/bold] {lead}{escape(said)}"


def _several_definitions(brief: ConsumptionBrief) -> Iterator[str]:
    """How many definitions a name has, where it has more than one.

    `resolve` reports this and the brief did not, so the terminal
    answered for one of two classes without saying so (reported as X5).

    Args:
        brief: The assembled brief.

    Yields:
        One line for each such name.
    """
    for finding in brief.rendered_symbols():
        if finding.definitions < 2:
            continue
        yield (
            f"{_WARNING} The source holds {finding.definitions} "
            f"definitions of [bold]{escape(finding.name)}[/bold]. This "
            "answer is about one of them; ask again with a "
            "module-qualified name to choose."
        )


def _reach_roots(brief: ConsumptionBrief) -> Iterator[str]:
    """The objects to build first, each once, with its real constructor.

    A path reads `ModularClient(...).typed.alerts`, and the reader still
    has to build the client; the old form wrote `ModularClient()`, which
    raises `TypeError` on a client taking two required arguments, so an
    agent either copied a failing call or spent a whole extra query not
    trusting it (reported as C16).

    The signature ALREADY begins with the class name, because it is a
    constructor: `ModularClient(base_url: str, ...)`. Pasting the name in
    front of it printed `ModularClientModularClient(...)`, which is not a
    call anyone can copy, and C16 exists so that it is (reported as C20).

    This shipped because the feature was checked on the machine channel
    and the example in the guide was written by hand, so the one line a
    human reads was never rendered.

    Args:
        brief: The assembled brief.

    Yields:
        One line for each root.
    """
    for root in brief.reach_roots:
        built = escape(root.signature or root.name)
        unsettled = "" if root.signature else " [dim](constructor not settled)[/dim]"
        yield f"{_INFO} Build the root first: [bold]{built}[/bold]{unsettled}"


def _reached_by(brief: ConsumptionBrief) -> Iterator[str]:
    """How to reach an object, beside how to call it.

    A signature answers the second question only, and an agent that had
    the signature still did not know whether to write
    `client.typed.alerts` or `TypedAlertResource(client)`; it found the
    answer in the package's markdown changelog (reported as C3).

    Args:
        brief: The assembled brief.

    Yields:
        One line for each symbol with a known path.
    """
    for finding in brief.rendered_symbols():
        if finding.reached_by:
            yield (
                f"{_INFO} Reach [bold]{escape(finding.name)}[/bold] "
                f"as: {_names(finding.reached_by)}"
            )


def _signature_disputes(brief: ConsumptionBrief) -> Iterator[str]:
    """Where the index declares a call the source does not have.

    The other claim both sides make about one symbol. Such a publisher
    has described something an agent cannot write, and the table alone
    would not show it: it prints one of the two signatures.

    Args:
        brief: The assembled brief.

    Yields:
        One line for each such symbol, or one for all of them.
    """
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
        yield (
            f"{_WARNING} This index disagrees with the source "
            f"about how {len(disputed)} symbols are called: "
            f"{_names(finding.name for finding in disputed)}. The "
            "signatures shown above are reconstructed from the installed "
            "source; write your calls against those. A regenerate with a "
            "current miri clears this."
        )
        return
    for finding in disputed:
        # The source signature is NOT repeated here. It is printed
        # in full a few lines above, and repeating it put 4.1KB
        # into an 11.7KB brief on a package with 1,259 classes, one
        # of whose signatures is about 3KB on its own (reported as
        # V7). What this line has to add is the publisher's version
        # and the fact that it is wrong.
        yield (
            f"{_WARNING} The index declares [bold]"
            f"{escape(finding.name)}[/bold] as "
            f"{escape(finding.declared_signature)}, which is not what "
            "the source declares. Write the call against the signature "
            "above."
        )


def _patterns_naming_query(brief: ConsumptionBrief) -> Iterator[str]:
    """The usage patterns that mention the symbol asked about.

    The author's fuller answer. `error_handling` gives one line about
    what an exception means; a usage pattern written for it shows the
    sequence around it. Pointed at by name and never reproduced, on the
    same terms as every other piece of author-supplied code here.

    Args:
        brief: The assembled brief.

    Yields:
        One line, where there are any.
    """
    if not brief.patterns_naming_query:
        return
    # Capped and SAID to be capped. Every example in an SDK builds
    # a client, so this line ran to about seventy titles in one
    # sentence for the client class, with the one a reader wanted
    # last (reported as C18). Naming six without naming the count
    # would report a cut list as a whole one, which is the mistake
    # `symbols_truncated` exists to prevent.
    count = len(brief.patterns_naming_query)
    total = brief.patterns_naming_total
    cut = f" {count} of {total}, easiest first." if total > count else ""
    yield (
        f"{_INFO} The package ships usage pattern(s) mentioning "
        f"this symbol:{cut} {_names(brief.patterns_naming_query)}. Read them "
        "at the source before running anything they show."
    )


#: What qualifies the table, in the order a reader meets it.
_NOTICES: Final[tuple[Callable[[ConsumptionBrief], Iterator[str]], ...]] = (
    _location_disputes,
    _raised_when,
    _several_definitions,
    _reach_roots,
    _reached_by,
    _signature_disputes,
    _patterns_naming_query,
)


def _render_unverified(console: Console, unverified: Sequence[SymbolFinding]) -> None:
    """Print what could not be settled, and where to look instead.

    Args:
        console: The Rich console.
        unverified: The symbols the source did not settle.
    """
    if not unverified:
        return
    _print_lines(console, _who_named_them(unverified))
    _print_lines(console, _near_matches(unverified))
    _print_lines(console, _declared_on_classes(unverified))
    _print_lines(console, _perhaps_inherited(unverified))
    console.print(
        "  [dim]That leaves these unverified, which is not the same as "
        "absent: a surface assembled at runtime is invisible to static "
        "parsing, so any of them may still exist at runtime. Treat them "
        "as unconfirmed rather than as missing, and confirm before "
        "presenting a call to one as checked.[/dim]"
    )


def _who_named_them(unverified: Sequence[SymbolFinding]) -> Iterator[str]:
    """Attribute each unverified name to whoever actually said it.

    A symbol the caller named with `--query` is settled the same way as
    an index entry, and this said "the index claims X" about a name the
    index had never heard of (reported as X5).

    Args:
        unverified: The symbols the source did not settle.

    Yields:
        One line for the index's names and one for the caller's.
    """
    claimed = [finding for finding in unverified if finding.indexed]
    asked = [finding for finding in unverified if not finding.indexed]
    if claimed:
        yield (
            f"  [yellow]The index claims "
            f"{_names(finding.name for finding in claimed)}, and the installed "
            f"source has {_no_module_level(claimed)}.[/yellow]"
        )
    if asked:
        yield (
            f"  [yellow]You asked about "
            f"{_names(finding.name for finding in asked)}. The index does not "
            f"list it, and the installed source has "
            f"{_no_module_level(asked)}.[/yellow]"
        )


def _no_module_level(findings: Sequence[SymbolFinding]) -> str:
    """How to describe what the source does not have.

    "Defines no such name" is only said where it is TRUE. A bare name
    searches module-level names, so for any method the sentence was
    false, and a consuming agent reported it as the one that ends a
    search: `create_tenant_alert` is declared on two classes of the SDK
    it was asked about (reported as C1).

    Args:
        findings: The unverified findings being described.

    Returns:
        A phrase that is true of them: the stronger claim only where
        no member of the name was found either.
    """
    if any(finding.member_owners for finding in findings):
        return "no module-level definition of it"
    return "no definition of it, at module level or as a member"


def _near_matches(unverified: Sequence[SymbolFinding]) -> Iterator[str]:
    """Names that look like what was asked for.

    A way forward rather than a dead end. An exact-name query answered
    "no such name" to a reader who did not know the spelling, while the
    MCP operation beside it searched (reported as C2).

    Args:
        unverified: The symbols the source did not settle.

    Yields:
        One line for each symbol that has any and no known owner.
    """
    for finding in unverified:
        if finding.member_owners or not finding.near_matches:
            continue
        # The denominator, when the list was cut. Eight names with
        # no count let a reader take them for the whole answer, and
        # for "tenant alert" the sixteen matches included five
        # `Tenant*` entries that fell off the end (reported as
        # C21). Ranked before the cut, and said to be cut.
        count, total = len(finding.near_matches), finding.near_matches_total
        cut = f" {count} of {total}, closest first:" if total > count else ":"
        yield (
            f"{_INFO} Nothing is named "
            f"[bold]{escape(finding.name)}[/bold]. These look close{cut} "
            f"{_names(finding.near_matches)}."
        )


def _declared_on_classes(unverified: Sequence[SymbolFinding]) -> Iterator[str]:
    """Where to look instead, which is what the reader wanted.

    Args:
        unverified: The symbols the source did not settle.

    Yields:
        One line for each symbol that some class declares.
    """
    for finding in unverified:
        if finding.member_owners:
            yield (
                f"{_INFO} [bold]{escape(finding.name)}[/bold] is "
                f"declared as a member of: {_names(finding.member_owners)}. Ask "
                "again with one of those to get its signature."
            )


def _perhaps_inherited(unverified: Sequence[SymbolFinding]) -> Iterator[str]:
    """What the surface could establish about where a member might be.

    Without this a member inherited from a dependency reads exactly like
    a typo.

    Args:
        unverified: The symbols the source did not settle.

    Yields:
        One line for each symbol that may come from outside the package.
    """
    for finding in unverified:
        if finding.may_be_inherited:
            yield (
                f"{_INFO} [bold]{escape(finding.name)}[/bold] names "
                "a member of a class this package defines, and that class "
                "inherits from a base outside the package. It may be "
                "defined there; this read cannot see it."
            )


def _render_escaping_pointers(
    console: Console, escaping: Sequence[SymbolFinding]
) -> None:
    """Report declared file pointers that left the package root.

    Args:
        console: The Rich console.
        escaping: The symbols that declared them.
    """
    if not escaping:
        return
    console.print(
        "  [red]Declared file pointers rejected as malformed[/red] "
        "[dim](reported, never opened)[/dim]:"
    )
    _print_lines(
        console,
        (
            f"    · {escape(finding.pointer.report_line(finding.name))}"
            for finding in escaping
        ),
    )
