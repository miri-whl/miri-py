"""Unified MIRI CLI - Machine-Readable Interface for Python Packages.

This module provides the main entry point for the unified MIRI command-line interface,
consolidating all MIRI tools under a single, intuitive command structure.
"""

import sys
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, TypeAlias

import click
from pydantic import JsonValue
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from ..core.version_manager import VersionManager

if TYPE_CHECKING:  # pragma: no cover - typing only
    from .deprecations import RemovedSurface


class MIRIContext:
    """MIRI CLI context object for sharing state between commands."""

    def __init__(self) -> None:
        """Initialize MIRI context."""
        self.console = Console()
        self.verbose = False
        self.quiet = False
        self.json_output = False
        self.config: dict[str, Any] = {}

    @classmethod
    def of(cls, ctx: click.Context) -> "MIRIContext":
        """The context a command should read, however it was invoked.

        `ctx.obj` is populated by `ensure_object` on the group, so it is
        always present for a normal invocation — and always `None` when a
        command is invoked directly, which is how the tests drive them.

        Commands narrowed that four different ways: `ctx.obj` bare (which
        raises on the direct path), `getattr(ctx.obj, "x", default)` with
        a per-site default, `ctx.obj is not None and ctx.obj.x`, and
        `getattr(ctx.obj, "console", None) or Console()`. Four answers to
        one question, and the differences were accidental — a command
        either survived direct invocation or did not, depending on which
        shape its author happened to copy.

        Args:
            ctx: The Click context.

        Returns:
            The shared context, or a default one built with the same
            values the group would have set. Never None, so callers read
            typed attributes rather than guessing.
        """
        # Presence, not isinstance. `python -m miri_py.cli.main` runs this
        # module as `__main__`, so `__main__.MIRIContext` and
        # `miri_py.cli.main.MIRIContext` are two distinct classes — an
        # isinstance check fails there and silently hands back a default,
        # which dropped `--json` and made machine output emit prose.
        existing = ctx.obj
        return existing if existing is not None else cls()


@click.group(invoke_without_command=True)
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
        miri --help              # Show this help
        miri lint ./package      # Validate package compliance
        miri analyze-code ./pkg  # Analyze code quality
        miri doctor              # Check system health

    \b
    Categories:
        🔍 Validation:    lint, validate, check, score
        📊 Quality:       analyze-code
        🛠️ Generation:    generate, build, init
        🔧 Maintenance:   upgrade-metadata, doctor, version, check-update, changelog
    """
    # Initialize context
    ctx.ensure_object(MIRIContext)
    miri_ctx = ctx.obj
    miri_ctx.verbose = verbose
    miri_ctx.quiet = quiet
    if json_output:
        miri_ctx.json_output = True

    # Handle introspection flag (MIRI-CLI-015): the cli-describe-v1
    # document on stdout, derived from this very command group.
    if describe:
        import json as _json

        from .describe import build_describe_document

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
        "[bold]lint[/bold], validate, check",
        "Package validation and MIRI compliance checking",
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
        "🔧 Maintenance",
        "[bold]upgrade-metadata[/bold], doctor, version, check-update, changelog",
        "System maintenance and upgrade utilities",
    )

    console.print("\n")
    console.print(table)

    # Quick start examples
    console.print("\n[bold cyan]Quick Start Examples:[/bold cyan]")
    examples = [
        ("miri lint ./my-package", "Validate package MIRI compliance"),
        ("miri analyze-code ./src", "Analyze code quality with multiple tools"),
        ("miri doctor", "Check MIRI system health"),
        ("miri --help", "Show detailed command help"),
    ]

    for command, description in examples:
        console.print(f"  [green]${command}[/green]  [dim]# {description}[/dim]")

    console.print(
        "\n[dim]Use [bold]miri <command> --help[/bold] for detailed command information.[/dim]"
    )


# Import and register commands
def register_commands() -> None:
    """Register all MIRI commands with the main CLI group."""
    # Import commands here to avoid circular imports
    from .commands import (
        analyze_cmd,
        changelog_cmd,
        check_cmd,
        consume_cmd,
        doctor_cmd,
        generate_cmd,
        init_cmd,
        lint_cmd,
        mcp_cmd,
        score_cmd,
        update_cmd,
        upgrade_cmd,
        validate_cmd,
        version_cmd,
    )

    # Validation commands
    miri.add_command(lint_cmd.lint)
    miri.add_command(validate_cmd.validate)
    from . import validate_rules as validate_rules_module

    miri.add_command(validate_rules_module.validate_rules)
    miri.add_command(check_cmd.check)
    miri.add_command(score_cmd.score)

    # Quality analysis commands
    miri.add_command(analyze_cmd.analyze_code)

    # Consumption commands
    miri.add_command(consume_cmd.consume)

    # Agent Integration Contract: event in, envelope out
    from .commands import trigger_cmd

    miri.add_command(trigger_cmd.trigger)

    # Generation commands
    miri.add_command(generate_cmd.generate)
    from . import build as build_module

    miri.add_command(build_module.build)
    miri.add_command(init_cmd.init)

    # Maintenance commands
    miri.add_command(upgrade_cmd.upgrade_metadata)
    miri.add_command(doctor_cmd.doctor)
    miri.add_command(version_cmd.version)
    miri.add_command(update_cmd.check_update)
    miri.add_command(changelog_cmd.changelog)
    miri.add_command(mcp_cmd.mcp)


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

    Args:
        argv: The process argument vector.

    Returns:
        The RemovedSurface, or None when no argument names one.
    """
    from .deprecations import removal_for

    for argument in argv[1:]:
        if argument.startswith("-"):
            continue
        record = removal_for(argument)
        if record is not None:
            return record
    return None


def _emit_removed_surface(record: "RemovedSurface") -> None:
    """Report a removed surface on both channels and exit.

    Args:
        record: The surface's removal record.
    """
    from .output import ErrorCode, emit_error

    detail = f"`{record.surface}` was removed in {record.removed_in}"
    if record.note:
        detail += f" — {record.note}"
    suggestions = (
        [f"use `miri {record.replacement}` instead"]
        if record.replacement
        else [f"there is no replacement: {record.note or 'the surface was withdrawn'}"]
    )
    Console(stderr=True).print(f"❌ [red]{detail}[/red]")
    if "--json" in sys.argv:
        emit_error(
            ErrorCode.SURFACE_REMOVED,
            detail,
            exit_code=2,
            details={"surface": record.surface, "removed_in": record.removed_in},
            suggestions=suggestions,
        )
    sys.exit(2)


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
            from .output import ErrorCode, emit_error

            # Name the command that actually failed, so the suggestion
            # points at the right --help (MIRI-CLI-014: not boilerplate).
            failing = exc.ctx.command_path if exc.ctx is not None else ""
            failing = failing.removeprefix("miri").strip()
            emit_error(
                ErrorCode.USAGE_ERROR,
                exc.format_message(),
                exit_code=exc.exit_code,
                command=failing,
            )
        sys.exit(exc.exit_code)
    except click.ClickException as exc:
        exc.show()
        if "--json" in sys.argv:
            from .output import ErrorCode, emit_error

            emit_error(
                ErrorCode.INTERNAL_ERROR, exc.format_message(), exit_code=exc.exit_code
            )
        sys.exit(exc.exit_code)
    except (KeyboardInterrupt, click.exceptions.Abort):
        console = Console(stderr=True)
        console.print("\n❌ [yellow]Operation cancelled by user[/yellow]")
        sys.exit(130)
    except Exception as e:
        # Diagnostics go to stderr so they never corrupt a JSON payload;
        # in JSON mode the failure itself is reported as an error envelope.
        console = Console(stderr=True)
        if "--verbose" in sys.argv or "-v" in sys.argv:
            console.print_exception()
        else:
            console.print(f"❌ [red]Unexpected error: {e}[/red]")
        if "--json" in sys.argv:
            from .output import ErrorCode, emit_error

            emit_error(ErrorCode.INTERNAL_ERROR, str(e))
        sys.exit(1)


if __name__ == "__main__":
    main()
