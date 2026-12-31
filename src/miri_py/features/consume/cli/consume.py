"""MIRI consume command — the reference consumer (Consumer Conformance).

Runs one Consumption Map task against an installed package and reports
what it established. The output is deliberately unexciting: it attributes
every claim, names every skipped step, and declines to conclude anything
the evidence does not support.

The work is `features/consume/service/consume.py`; this command renders it. Rendering
carries real obligations here rather than being decoration.
Publisher-authored text is escaped before it reaches Rich, because markup
in a package's metadata is directive text arriving through the back door
(MIRI-CONSUMER-020). Publisher URLs are emitted defanged with highlighting
off, because a terminal that auto-links `https://…` has converted a quoted
claim into a one-click outbound request (MIRI-CONSUMER-031).
"""

from __future__ import annotations

import click
from rich.table import Table

from miri_framework.cli.context import MIRIContext
from miri_framework.cli.output import emit_success, json_output_option
from miri_framework.consume import TaskId
from miri_framework.mcp.envelope import Envelope, ListEnvelope

from ....core.service import ServiceError
from ....core.service_bridge import report_service_error
from ..service.consume import (
    COMMAND_NAME,
    ConsumePayload,
    consume_package,
    list_consumable,
)
from .render import render_brief


def _render_package_list(miri_ctx: MIRIContext, envelope: Envelope) -> None:
    """Show which installed packages ship agent metadata.

    Args:
        miri_ctx: The CLI context, for the console and the output mode.
        envelope: What `list_consumable` answered.
    """
    # Read off the typed envelope, not a dict dump of it. `ListEnvelope`
    # and `PackageRow` are frozen models with named fields; digging keys
    # out of `model_dump()` would reintroduce the string-literal lookups
    # this project counts, and a renamed field would read as absent
    # rather than failing.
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


@click.command(COMMAND_NAME)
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

    \b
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
        _render_package_list(miri_ctx, list_consumable(query))
        return True

    try:
        brief = consume_package(package or "", task=TaskId(task), query=query)
    except ServiceError as error:
        report_service_error(miri_ctx, error, COMMAND_NAME)

    if miri_ctx.json_output:
        emit_success(ConsumePayload.of(brief))
    else:
        render_brief(miri_ctx.console, brief)
    return True
