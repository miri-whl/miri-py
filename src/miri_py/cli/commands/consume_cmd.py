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

import click
from pydantic import BaseModel, ConfigDict, Field, computed_field
from rich.table import Table

from miri_framework.cli.context import MIRIContext
from miri_framework.mcp.envelope import ListEnvelope

from ...consume import (
    BriefBuilder,
    ConsumptionBrief,
    DocumentState,
    GuardedUrl,
    LifecycleFacts,
    QuotedAntipattern,
    ReachRoot,
    ReleaseChanges,
    StepOutcome,
    SymbolFinding,
    TaskId,
    TestDouble,
    TestPattern,
)
from ...mcp.provider import LocalMetadataProvider
from ..output import ErrorCode, emit_error, emit_success, json_output_option
from .consume_render import render_brief


# Stated wherever advisory sources appear. A package's own metadata can
# report where to ask about vulnerabilities; it can never answer the
# question (MIRI-CONSUMER-030).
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
    #: How many entries matched before any cap, so `--json` can tell
    #: twelve from twelve of four hundred and eighty one (§3.5.1).
    symbols_matched: int = Field(default=0)
    index_was_filtered: bool = Field(default=False)
    antipatterns: list[QuotedAntipattern] = Field(default_factory=list)
    #: The newest releases' own items, so `--json` carries the same
    #: facts the terminal shows (reported as #16, and as C4 for the
    #: content being absent from both).
    recent_changes: list[ReleaseChanges] = Field(default_factory=list)
    #: The classes the reach paths start from, with their own
    #: constructors, so `--json` carries what the terminal shows
    #: (reported as C16).
    reach_roots: list[ReachRoot] = Field(default_factory=list)
    test_doubles: list[TestDouble] = Field(default_factory=list)
    test_patterns: list[TestPattern] = Field(default_factory=list)
    test_patterns_run: int = Field(default=0)
    #: The lifecycle facts WHOLE, rather than four of its seven fields
    #: copied out by hand. `eol_date`, `security_policy` and
    #: `update_check` were collected, carried through the brief and
    #: then dropped at this boundary, so the machine channel could not
    #: see an end-of-life date the brief had read. Hand-copying a
    #: nested model is how one fact comes to live in two places; the
    #: four flat keys below are derived from this one so they cannot
    #: disagree with it again.
    lifecycle: LifecycleFacts = Field(default_factory=LifecycleFacts)
    #: Whether the task read the lifecycle document at all. Without it
    #: a machine reader cannot tell "not read" from "read and says
    #: nothing", which is the same conflation `symbols_truncated`
    #: exists to prevent on the other section.
    lifecycle_read: bool = Field(default=False)
    patterns_naming_query: list[str] = Field(default_factory=list)
    #: How many matched before the cap, so `--json` can tell six
    #: patterns from six of seventy (reported as C18).
    patterns_naming_total: int = Field(default=0)
    identity_disputed: bool = Field(default=False)
    directive_text_fields: list[str] = Field(default_factory=list)
    verdict: None = Field(default=None)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def lifecycle_status(self) -> str:
        """The declared support status.

        Kept as a top-level key because consumers already read it, and
        derived rather than copied so it is the same string the
        `lifecycle` object carries.

        Returns:
            The status, or "" when the package states none.
        """
        return self.lifecycle.status

    @computed_field  # type: ignore[prop-decorator]
    @property
    def advisory_sources(self) -> list[GuardedUrl]:
        """Where the package says to ask about vulnerabilities.

        Returns:
            The guarded URLs, which are pointers and never a verdict
            (MIRI-CONSUMER-030/031).
        """
        return list(self.lifecycle.advisory_sources)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def replacement(self) -> str:
        """The successor the package declares, if any.

        Returns:
            The claim, carried for a human and never applied.
        """
        return self.lifecycle.replacement

    @computed_field  # type: ignore[prop-decorator]
    @property
    def replacement_namespace_differs(self) -> bool:
        """Whether that successor sits in another purl namespace.

        Returns:
            True when it does, which is the documented redirection
            signal.
        """
        return self.lifecycle.replacement_namespace_differs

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
            symbols_matched=brief.symbols_matched,
            symbol_cap=brief.symbol_cap,
            index_was_filtered=brief.index_was_filtered,
            antipatterns=brief.quotable_antipatterns(),
            recent_changes=brief.recent_changes,
            reach_roots=brief.reach_roots,
            test_doubles=brief.test_doubles,
            test_patterns=brief.test_patterns,
            test_patterns_run=brief.test_patterns_run(),
            lifecycle=brief.lifecycle,
            lifecycle_read=brief.lifecycle_read,
            patterns_naming_query=brief.patterns_naming_query,
            patterns_naming_total=brief.patterns_naming_total,
            identity_disputed=brief.identity_disputed,
            directive_text_fields=brief.directives.fields,
        )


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
    # Whole, never cut and never wrapped. The import name is the one
    # value a reader needs NEXT, to pass to `miri consume`. Rich first
    # ellipsised `patitur_sdk_api_client` to `patitur_sdk_api_cli…`,
    # and folding it instead split it across two lines, which is still
    # not a token anyone can copy (reported as C5, then C12). The
    # documents column gives up its width instead: that one is a list,
    # and a list reads fine wrapped.
    table.add_column("Import", style="cyan", no_wrap=True)
    # Whole too. This one is what a reader passes to `pip install`, and
    # at 80 columns it folded to `patitur-sdk-api-cli` / `ent`, which is
    # the same defect as the import column one column over (reported as
    # C5, C12, then C12 again). Two names a reader has to copy; only one
    # of them had been protected.
    table.add_column("Distribution", style="green", no_wrap=True)
    table.add_column("Version", style="dim", no_wrap=True)
    # The documents are NAMED, not counted. "4" tells a reader nothing
    # about whether the one they need is there, and which documents a
    # package ships is the whole question behind "can I consume this".
    table.add_column("Documents", style="yellow", overflow="fold")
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
    # Named, not numbered. A bare "§3.1-§3.6" meant nothing to a
    # reader who had not read the Consumption Map, and an agent
    # reported picking the wrong task because of it (reported as C5).
    help=(
        "Which task to run: 3.1 first use, 3.2 writing a new call, "
        "3.3 upgrading, 3.4 diagnosing a failure, 3.5 security review, "
        "3.6 writing tests."
    ),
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
        render_brief(miri_ctx.console, brief)
    return True
