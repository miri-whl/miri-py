"""The shared CLI context: one object, one way to read it.

Every command reads console/verbosity/machine-output state from here.
`MIRIContext.of` is the single answer to "which context am I in" - the
four accidental spellings it replaced are documented on the method.
"""

from __future__ import annotations

import click
from rich.console import Console


class MIRIContext:
    """MIRI CLI context object for sharing state between commands."""

    def __init__(self) -> None:
        """Initialize MIRI context."""
        self.console = Console()
        self.verbose = False
        self.quiet = False
        self.json_output = False

    @classmethod
    def of(cls, ctx: click.Context) -> MIRIContext:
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
