"""Unified MIRI CLI - Machine-Readable Interface for Python Packages.

This module provides the main entry point for the unified MIRI command-line interface,
consolidating all MIRI tools under a single, intuitive command structure.
"""

import sys
from collections.abc import Mapping
from typing import TYPE_CHECKING, NoReturn, TypeAlias

import click
from pydantic import JsonValue
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from miri_framework.cli.context import MIRIContext

from ..core.version_manager import VersionManager
from .agent_help import AGENT_LINES, TITLE, agent_epilog

if TYPE_CHECKING:  # pragma: no cover - typing only
    from ..core.deprecations import RemovedSurface


@click.group(invoke_without_command=True, epilog=agent_epilog())
@click.option("--verbose", "-v", is_flag=True, help="Enable verbose output")
@click.option("--quiet", "-q", is_flag=True, help="Suppress non-essential output")
@click.option("--version", is_flag=True, help="Show version information")
@click.option(
    "--describe",
    is_flag=True,
    help="Emit the machine-readable CLI introspection document (JSON).",
)
@click.option(
    "--json",
    "json_output",
    is_flag=True,
    help="Emit machine-readable JSON on stdout (inherited by every command).",
)
@click.pass_context
def miri(
    ctx: click.Context,
    verbose: bool,
    quiet: bool,
    version: bool,
    describe: bool,
    json_output: bool,
) -> None:
    """🤖 MIRI - Machine-Readable Interface for Python Packages

    Unified toolkit for AI-ready Python package development and validation.

    MIRI helps create packages that autonomous agents can understand and use
    effectively by providing comprehensive metadata, validation, and quality
    analysis tools.

    \b
    Quick Start:
        miri consume PACKAGE     # Read an installed package, as an agent
        miri score dist/pkg-1.0.0-py3-none-any.whl   # Score one built wheel
        miri analyze-code ./pkg  # Analyze code quality
        miri doctor              # Check system health
        miri --help              # Show this help

    \b
    Categories:
        🤖 Agent surface: consume, mcp, serve, trigger
        🔍 Validation:    score, validate, check, conformance
        📊 Quality:       analyze-code
        🛠️ Generation:    generate, build, init
        🔧 Maintenance:   doctor, version, check-update, changelog
    """
    # Initialize context
    ctx.ensure_object(MIRIContext)
    miri_ctx = ctx.obj
    miri_ctx.verbose = verbose
    miri_ctx.quiet = quiet
    if json_output:
        miri_ctx.json_output = True

    # Handle introspection flag (MIRI-CLI-015): the describe-v2
    # document on stdout, derived from this very command group.
    if describe:
        import json as _json

        from ..features.meta.cli.describe import build_describe_document

        click.echo(_json.dumps(build_describe_document(miri), indent=2))
        sys.exit(0)

    # Handle version flag.
    # MIRI-CLI-003: a single parseable `<name> <version>` line on stdout,
    # exit 0, offline. Rich component detail lives in `miri version --detailed`.
    if version:
        try:
            miri_version = VersionManager.get_version()
        except Exception:
            miri_version = "unknown"
        click.echo(f"miri {miri_version}")
        sys.exit(0)

    # Show enhanced help if no command provided
    if ctx.invoked_subcommand is None:
        show_enhanced_help(miri_ctx.console)


def show_enhanced_help(console: Console) -> None:
    """Display enhanced help with categorized commands.

    Args:
        console: The Rich console to print the help tables to.
    """
    # Main title
    title_text = Text()
    title_text.append("🤖 ", style="bold cyan")
    title_text.append("MIRI", style="bold cyan")
    title_text.append(" - Machine-Readable Interface", style="cyan")

    console.print(
        Panel(
            title_text,
            subtitle="Unified toolkit for AI-ready Python packages",
            border_style="cyan",
        )
    )

    # Command categories table
    table = Table(show_header=True, header_style="bold magenta", show_lines=True)
    table.add_column("Category", style="cyan", no_wrap=True, width=15)
    table.add_column("Commands", style="white", width=30)
    table.add_column("Description", style="dim", width=40)

    table.add_row(
        "🔍 Validation",
        "[bold]score[/bold], validate, check, conformance",
        "Score a wheel against the standard and check a project",
    )
    table.add_row(
        "📊 Quality Analysis",
        "[bold]analyze-code[/bold]",
        "Code quality analysis with external tool integration",
    )
    table.add_row(
        "🛠️ Generation",
        "[bold]generate[/bold], build, init",
        "MIRI metadata generation and enhanced wheel building",
    )
    table.add_row(
        "🤖 Agent surface",
        "[bold]consume[/bold], mcp, serve, trigger",
        "Read an installed package's metadata, serve it or this project to an agent",
    )
    table.add_row(
        "🔧 Maintenance",
        "[bold]doctor[/bold], version, check-update, changelog",
        "Check the installation and see what changed",
    )

    console.print("\n")
    console.print(table)

    # Quick start examples
    console.print("\n[bold cyan]Quick Start Examples:[/bold cyan]")
    examples = [
        # First, because a reader of a package is a consumer and this
        # help was written entirely for producers: an agent reported
        # never finding `consume` because it appears only in the full
        # command list (reported as C5).
        ("miri consume PACKAGE", "Read an installed package, as an agent"),
        ("miri score dist/pkg-1.0.0-py3-none-any.whl", "Score one built wheel"),
        ("miri analyze-code ./src", "Analyze code quality with multiple tools"),
        ("miri doctor", "Check MIRI system health"),
        ("miri --help", "Show detailed command help"),
    ]

    for command, description in examples:
        console.print(f"  [green]${command}[/green]  [dim]# {description}[/dim]")

    # The same list `miri --help` ends with, for an agent reading this one.
    console.print(f"\n[bold cyan]{TITLE}:[/bold cyan]")
    for entry in AGENT_LINES:
        console.print(f"  [green]${entry.command}[/green]  [dim]# {entry.says}[/dim]")

    console.print(
        "\n[dim]Use [bold]miri <command> --help[/bold] for detailed command information.[/dim]"
    )


# Import and register commands
def register_commands() -> None:
    """Register all MIRI commands with the main CLI group."""
    # Import commands here to avoid circular imports
    from ..features.analyze import cli as analyze_cmd
    from ..features.consume.cli import consume as consume_cmd
    from ..features.consume.cli import mcp as mcp_cmd
    from ..features.consume.cli import trigger as trigger_cmd
    from ..features.doctor import cli as doctor_cli
    from ..features.generate import cli as generate_cmd
    from ..features.init import cli as init_cmd
    from ..features.meta.cli import changelog as changelog_cmd
    from ..features.meta.cli import conformance as conformance_cmd
    from ..features.meta.cli import update as update_cmd
    from ..features.meta.cli import version as version_cmd
    from ..features.score.cli import score as score_cmd
    from ..features.validate.cli import check as check_cmd
    from ..features.validate.cli import validate as validate_cmd
    from . import serve as serve_cmd

    # Validation commands
    miri.add_command(validate_cmd.validate)

    miri.add_command(check_cmd.check)
    miri.add_command(score_cmd.score)

    # Quality analysis commands
    miri.add_command(analyze_cmd.analyze_code)

    # Consumption commands
    miri.add_command(consume_cmd.consume)

    # Agent Integration Contract: event in, envelope out
    miri.add_command(trigger_cmd.trigger)

    # Generation commands
    miri.add_command(generate_cmd.generate)
    from ..features.build.cli import build as build_module

    miri.add_command(build_module.build)
    miri.add_command(init_cmd.init)

    # Maintenance commands
    miri.add_command(doctor_cli.doctor)
    miri.add_command(version_cmd.version)
    miri.add_command(update_cmd.check_update)
    miri.add_command(changelog_cmd.changelog)
    miri.add_command(mcp_cmd.mcp)
    # The producer MCP server: one project's read tools (phase 0.12.0).
    miri.add_command(serve_cmd.serve)
    miri.add_command(conformance_cmd.conformance)


# Register commands when module is imported (for testing).
# Registration must fail loudly: swallowing an ImportError here silently
# removes most of the CLI while --help still advertises every command.
register_commands()


# What a click command hands back to the result callback. Ten commands
# return a bool success flag, seven return None, and `analyze-code`
# returns its report document. Only the first two carry an exit
# signal, which is what the callback below reads; the rest mean there
# is no code to apply.
CommandResult: TypeAlias = bool | int | None | Mapping[str, JsonValue]


# Error handling
@miri.result_callback()
@click.pass_context
def handle_result(
    ctx: click.Context, result: CommandResult, **kwargs: JsonValue
) -> None:
    """Handle command results and provide consistent error reporting.

    Args:
        ctx: The click context carrying the shared MIRIContext.
        result: The invoked command's return value. A bool is a
            success flag and an int an exit code; None and a report
            document both mean there is no code to apply.
        **kwargs: The group-level options click forwards (unused).
    """
    miri_ctx = ctx.obj

    # In JSON mode stdout is the machine channel: commands emit their own
    # error envelopes, so no prose may be added here (MIRI-CLI-011/013).
    prose_allowed = not miri_ctx.quiet and not miri_ctx.json_output

    # bool must be handled before int: True/False are int instances, so a
    # successful `return True` would otherwise fall into the exit-code branch.
    if isinstance(result, bool):
        if not result:
            # Command failed
            if prose_allowed:
                miri_ctx.console.print("❌ [red]Command failed[/red]")
            sys.exit(1)
    elif isinstance(result, int) and result != 0:
        # Command returned error code
        if prose_allowed:
            miri_ctx.console.print(
                f"❌ [red]Command failed with exit code {result}[/red]"
            )
        sys.exit(result)


def _removed_surface_in(argv: list[str]) -> "RemovedSurface | None":
    """The removal record for a removed surface named on the command line.

    The command is the first word that isn't an option: every option of
    the `miri` group is a switch, so none takes the word after it. Any
    later word is an argument, and `miri validate lint` names a folder.

    Args:
        argv: The process argument vector.

    Returns:
        The RemovedSurface, or None when neither the command nor one of
        its flags was removed.
    """
    from ..core.deprecations import removal_for

    words = argv[1:]
    command = next((word for word in words if not word.startswith("-")), "")
    flags = [word for word in words if word.startswith("-")]
    for surface in (command, *(f"{command} {flag}" for flag in flags)):
        record = removal_for(surface)
        if record is not None:
            return record
    return None


def _emit_removed_surface(record: "RemovedSurface") -> None:
    """Report a removed surface on both channels and exit.

    Args:
        record: The surface's removal record.
    """
    from miri_framework.cli.output import ErrorCode, MachineError, emit_error

    # Both strings were built here from four of the record's fields,
    # which is the record describing itself.
    detail = record.detail()
    suggestions = record.suggestions()
    Console(stderr=True).print(f"❌ [red]{detail}[/red]")
    if "--json" in sys.argv:
        emit_error(
            MachineError.for_code(
                ErrorCode.SURFACE_REMOVED,
                detail,
                details={"surface": record.surface, "removed_in": record.removed_in},
                suggestions=suggestions,
            ),
            exit_code=2,
        )
    sys.exit(2)


def _exit_usage_error(exc: click.UsageError) -> NoReturn:
    """Report an invocation click could not parse, and exit.

    Args:
        exc: What click refused.
    """
    # MIRI-CLI-033: a surface an earlier release advertised must not
    # fail the same way a typo does. An agent working from the old
    # --describe needs "it is gone, and here is what replaced it".
    removed = _removed_surface_in(sys.argv)
    if removed is not None:
        _emit_removed_surface(removed)
    # Human-facing prose stays on stderr; machine callers get the
    # envelope on stdout (MIRI-CLI-013).
    exc.show()
    if "--json" in sys.argv:
        from miri_framework.cli.output import ErrorCode, MachineError, emit_error

        # Name the command that actually failed, so the suggestion
        # points at the right --help (MIRI-CLI-014: not boilerplate).
        failing = exc.ctx.command_path if exc.ctx is not None else ""
        failing = failing.removeprefix("miri").strip()
        emit_error(
            MachineError.for_code(
                ErrorCode.USAGE_ERROR, exc.format_message(), command=failing
            ),
            exit_code=exc.exit_code,
        )
    sys.exit(exc.exit_code)


def _exit_click_error(exc: click.ClickException) -> NoReturn:
    """Report a failure click raised that is not a usage error, and exit.

    Args:
        exc: The failure.
    """
    exc.show()
    if "--json" in sys.argv:
        from miri_framework.cli.output import ErrorCode, MachineError, emit_error

        emit_error(
            MachineError.for_code(ErrorCode.INTERNAL_ERROR, exc.format_message()),
            exit_code=exc.exit_code,
        )
    sys.exit(exc.exit_code)


def _exit_unexpected(error: Exception) -> NoReturn:
    """Report a failure nothing handled, and exit.

    Args:
        error: The failure.
    """
    # Diagnostics go to stderr so they never corrupt a JSON payload;
    # in JSON mode the failure itself is reported as an error envelope.
    console = Console(stderr=True)
    if "--verbose" in sys.argv or "-v" in sys.argv:
        console.print_exception()
    else:
        console.print(f"❌ [red]Unexpected error: {error}[/red]")
    if "--json" in sys.argv:
        from miri_framework.cli.output import ErrorCode, MachineError, emit_error

        emit_error(MachineError.for_code(ErrorCode.INTERNAL_ERROR, str(error)))
    sys.exit(1)


def main() -> None:
    """Main entry point for the MIRI CLI.

    Runs click non-standalone so argument-parse failures (unknown flag,
    missing argument, bad choice) can be routed through the machine
    envelope in ``--json`` mode (MIRI-CLI-013) — standalone click would
    print prose and exit 2 before any command code runs.
    """
    try:
        # Ensure commands are registered (may already be done at import time)
        if not miri.commands:
            register_commands()

        # click 8 RETURNS the Exit code in non-standalone mode (ctx.exit,
        # --help); bool is excluded because it is an int subclass and a
        # command's `return True` must not become exit code 1.
        result = miri(standalone_mode=False)
        exit_code = (
            result if isinstance(result, int) and not isinstance(result, bool) else 0
        )
        sys.exit(exit_code)

    except click.exceptions.Exit as exc:
        # Older click raises Exit through in non-standalone mode.
        sys.exit(exc.exit_code)
    except click.UsageError as exc:
        _exit_usage_error(exc)
    except click.ClickException as exc:
        _exit_click_error(exc)
    except (KeyboardInterrupt, click.exceptions.Abort):
        console = Console(stderr=True)
        console.print("\n❌ [yellow]Operation cancelled by user[/yellow]")
        sys.exit(130)
    except Exception as e:
        _exit_unexpected(e)


if __name__ == "__main__":
    main()
