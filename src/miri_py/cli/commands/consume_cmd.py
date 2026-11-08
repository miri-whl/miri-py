"""MIRI consume command — the reference consumer (Consumer Conformance).

Runs one Consumption Map task against an installed package and reports
what it established. The output is deliberately unexciting: it attributes
every claim, names every skipped step, and declines to conclude anything
the evidence does not support.

Rendering carries real obligations here rather than being decoration.
Publisher-authored text is escaped before it reaches Rich, because markup
in a package's metadata is directive text arriving through the back door
(MIRI-CONSUMER-020). Publisher URLs are emitted defanged with highlighting
off, because a terminal that auto-links `https://…` has converted a quoted
claim into a one-click outbound request (MIRI-CONSUMER-031).
"""

from __future__ import annotations

from typing import Final

import click
from pydantic import BaseModel, ConfigDict, Field
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table

from miri_framework.consume.pointers import PointerDisposition
from miri_framework.mcp.envelope import ListEnvelope

from ...consume import (
    BriefBuilder,
    ConsumptionBrief,
    DocumentState,
    GuardedUrl,
    QuotedAntipattern,
    StepOutcome,
    SymbolFinding,
    TaskId,
    TestDouble,
    TestPattern,
)
from ...mcp.provider import LocalMetadataProvider
from ..main import MIRIContext
from ..output import ErrorCode, emit_error, emit_success, json_output_option

# Stated wherever advisory sources appear. A package's own metadata can
# report where to ask about vulnerabilities; it can never answer the
# question (MIRI-CONSUMER-030).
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


class ConsumePayload(BaseModel):
    """Machine payload for `miri consume`."""

    model_config = ConfigDict(frozen=True)

    command: str = Field(default="consume")
    package: str = Field(default="")
    purl: str = Field(default="")
    task: str = Field(default="")
    steps: list[StepOutcome] = Field(default_factory=list)
    documents: list[DocumentState] = Field(default_factory=list)
    symbols: list[SymbolFinding] = Field(default_factory=list)
    symbols_truncated: bool = Field(default=False)
    symbol_cap: int = Field(default=0)
    index_was_filtered: bool = Field(default=False)
    antipatterns: list[QuotedAntipattern] = Field(default_factory=list)
    test_doubles: list[TestDouble] = Field(default_factory=list)
    test_patterns: list[TestPattern] = Field(default_factory=list)
    test_patterns_run: int = Field(default=0)
    lifecycle_status: str = Field(default="")
    advisory_sources: list[GuardedUrl] = Field(default_factory=list)
    replacement: str = Field(default="")
    replacement_namespace_differs: bool = Field(default=False)
    identity_disputed: bool = Field(default=False)
    directive_text_fields: list[str] = Field(default_factory=list)
    verdict: None = Field(default=None)

    @classmethod
    def of(cls, brief: ConsumptionBrief) -> ConsumePayload:
        """Build the payload from a brief.

        Args:
            brief: The assembled brief.

        Returns:
            The machine payload. ``verdict`` is always null and is
            present deliberately: a consumer that omitted the key could
            be mistaken for one that computed a verdict and found
            nothing.
        """
        return cls(
            package=brief.package,
            purl=brief.purl,
            task=brief.task.value,
            steps=brief.steps,
            documents=brief.documents,
            symbols=brief.symbols,
            symbols_truncated=brief.symbols_truncated,
            symbol_cap=brief.symbol_cap,
            index_was_filtered=brief.index_was_filtered,
            antipatterns=brief.quotable_antipatterns(),
            test_doubles=brief.test_doubles,
            test_patterns=brief.test_patterns,
            lifecycle_status=brief.lifecycle.status,
            advisory_sources=brief.lifecycle.advisory_sources,
            replacement=brief.lifecycle.replacement,
            replacement_namespace_differs=(
                brief.lifecycle.replacement_namespace_differs
            ),
            identity_disputed=brief.identity_disputed,
            directive_text_fields=brief.directives.fields,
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

    if facts.advisory_sources:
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


def _render_symbols(console: Console, brief: ConsumptionBrief) -> None:
    """Print the routing view and what settled each entry.

    Args:
        console: The Rich console.
        brief: The assembled brief.
    """
    if not brief.symbols:
        return
    console.print(
        "\n[bold]Surface[/bold] [dim](the package's index claims, each "
        "checked against the installed source)[/dim]"
    )
    table = Table(show_header=True, header_style="dim", box=None, padding=(0, 2))
    table.add_column("symbol")
    table.add_column("established")
    table.add_column("where")
    # The declaration, which is the answer to "how do I call this". The
    # table printed a name and a file and nothing else, so the question
    # the product exists to answer was the one it would not answer.
    table.add_column("declared as")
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
            escape(finding.signature) if finding.signature else "[dim]-[/dim]",
        )
    console.print(table)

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

    unverified = brief.unverified_symbols()
    if unverified:
        names = ", ".join(escape(finding.name) for finding in unverified)
        console.print(
            f"  [yellow]The index claims {names}, and the installed source "
            "defines no such name.[/yellow]",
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
        "none run)[/dim]"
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


def _render(console: Console, brief: ConsumptionBrief) -> None:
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


def _render_package_list(miri_ctx: MIRIContext, query: str) -> None:
    """Show which installed packages ship agent metadata.

    The same question `miri_list_packages` answers over MCP, asked from
    the CLI, because that is where someone stands when `consume` tells
    them a package is not readable.

    Args:
        miri_ctx: The CLI context, for the console and the output mode.
        query: An optional case-insensitive substring filter on the name.
    """
    # Read off the typed envelope, not a dict dump of it. `ListEnvelope`
    # and `PackageRow` are frozen models with named fields; digging keys
    # out of `model_dump()` would reintroduce the string-literal lookups
    # this project counts, and a renamed field would read as absent
    # rather than failing.
    envelope = LocalMetadataProvider().list_packages(query or None)
    if miri_ctx.json_output:
        # The envelope IS the payload: it is already the surface-owned
        # shape a caller parses, so dumping it to a dict here would only
        # lose the type on the way out.
        emit_success(envelope)
        return
    # The operation returns a union, and one arm is an error. Narrowing
    # it is not a typing formality: assuming the success arm would have
    # this crash on exactly the environments where listing fails, which
    # are the ones a reader runs it on.
    if not isinstance(envelope, ListEnvelope):
        miri_ctx.console.print(
            "[red]Could not list installed packages.[/red] "
            f"[dim]{envelope.model_dump(exclude_none=True)}[/dim]"
        )
        return

    rows = envelope.packages
    if not rows:
        miri_ctx.console.print(
            "[yellow]No installed package ships agent-metadata/.[/yellow]\n"
            "[dim]Adoption is early: most packages on PyPI carry none. "
            "miri-py itself does, so `miri consume miri_py` always has "
            "something to read.[/dim]"
        )
        return

    table = Table(title="Installed packages that ship agent metadata")
    table.add_column("Import", style="cyan")
    table.add_column("Distribution", style="green")
    table.add_column("Version", style="dim")
    # The documents are NAMED, not counted. "4" tells a reader nothing
    # about whether the one they need is there, and which documents a
    # package ships is the whole question behind "can I consume this".
    table.add_column("Documents", style="yellow")
    for row in rows:
        table.add_row(
            row.package,
            row.distribution_name,
            row.version,
            ", ".join(name.removesuffix(".json") for name in row.documents) or "-",
        )
    miri_ctx.console.print(table)
    if envelope.truncated:
        miri_ctx.console.print(
            f"[dim]Cut at the cap of {envelope.cap}. Narrow with `--query` "
            f"to see the rest.[/dim]"
        )


@click.command("consume")
@click.argument("package", required=False)
@click.option(
    "--list",
    "list_packages",
    is_flag=True,
    help="List installed packages that ship agent metadata, and exit.",
)
@click.option(
    "--task",
    type=click.Choice([task.value for task in TaskId]),
    default=TaskId.FIRST_USE.value,
    help="Which Consumption Map task to run (§3.1–§3.6).",
)
@click.option(
    "--query",
    default="",
    help="Narrow routing steps, or name the symbol a resolve step should settle.",
)
@json_output_option
@click.pass_context
def consume(
    ctx: click.Context,
    package: str | None,
    list_packages: bool,
    task: str,
    query: str,
) -> bool:
    """🧭 Read what an installed package offers an agent.

    Runs one Consumption Map task against the package's metadata-query
    surface, reporting what each read-step established and naming every
    step it skipped, with a reason.

    It reports; it never concludes. No URL is resolved, no declared file
    pointer is opened, and nothing found in metadata is executed.

    Examples:
        miri consume requests
        miri consume miri_py --query score
        miri consume miri_py --task 3.5
        miri consume miri_py --json
    """
    miri_ctx = MIRIContext.of(ctx)

    # The error below used to tell a stuck reader to run `miri mcp
    # list`, which is not a command, for a capability the CLI did not
    # expose at all: `list` existed only over MCP, so the one question
    # someone asks after "package not installed" had no answer from
    # where they were standing (reported against 0.8.6). Pointing at a
    # real command meant having one.
    if list_packages:
        _render_package_list(miri_ctx, query)
        return True

    if not package:
        emit_error(
            ErrorCode.USAGE_ERROR,
            "name a package to consume, or pass --list to see which ship metadata",
            command="consume",
            exit_code=2,
        )

    brief = BriefBuilder(LocalMetadataProvider()).build(package, query, TaskId(task))

    if brief.error:
        emit_error(
            ErrorCode.INVALID_PACKAGE_PATH,
            f"cannot read {package!r}: {brief.error}",
            command="consume",
            suggestions=[
                f"confirm `{package}` is installed in this environment",
                "run `miri consume --list` to see packages that ship agent metadata",
            ],
        )

    if miri_ctx.json_output:
        emit_success(ConsumePayload.of(brief))
    else:
        _render(miri_ctx.console, brief)
    return True
