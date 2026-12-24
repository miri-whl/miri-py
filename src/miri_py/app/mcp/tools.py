"""The tools the producer server serves, in one table (phase 0.12.0, M2).

Each row names a tool, the commands it mirrors, and the function that
answers it, which lives in its feature's `mcp` module. The function takes the workspace and the tool's arguments,
and returns what the command prints with `--json`: a payload model, which
the server wraps in the same success envelope, or a document that is
already its own wire form (`score`'s lint-report-v1). Nothing here imports
the MCP SDK, so the table can be read, and tested, without the extra.

A tool's read-only and destructive hints are not declared here: they come
from `constants.effects`, the sets `miri --describe` publishes, so a tool
that writes can never be advertised as a read. A tool that serves only a
command's reading form (`score` without `--execute` or `--output`,
`validate` without `--fix-auto`) says so with `Access.READS`; a test holds
every other row to the command's own `--describe` annotations.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import TypeAlias

from pydantic import BaseModel, JsonValue

from ...constants.effects import (
    DESTRUCTIVE_COMMANDS,
    DESTRUCTIVE_FLAGS,
    MUTATING_COMMANDS,
    MUTATING_FLAGS,
    OPEN_WORLD_COMMANDS,
    OPEN_WORLD_FLAGS,
)
from ...core.json_types import JsonObject
from ...core.mcp.origin import Relaying
from ...features.analyze import mcp as analyze
from ...features.build import mcp as build
from ...features.doctor import mcp as doctor
from ...features.generate import mcp as generate
from ...features.init import mcp as init
from ...features.meta import mcp as meta
from ...features.score import mcp as score
from ...features.validate import mcp as validate
from . import runs

__all__ = ["TOOLS", "Access", "ToolAnswer", "ToolEffects", "ToolSpec"]

#: What a tool's body returns: a payload the server envelopes, or a
#: document that is already the command's published form.
ToolAnswer: TypeAlias = Callable[..., BaseModel | JsonObject]
#: How a tool's document splits by author, given the document and the
#: tool's arguments: None when the server wrote all of it (§5.2).
RelayFinder: TypeAlias = Callable[
    [JsonObject, Mapping[str, JsonValue]], Relaying | None
]

ERROR_UNDECLARED_ACCESS = (
    "tool {name} mirrors no command, so it must declare what it does"
)


class Access(StrEnum):
    """What a tool may do, against the commands it mirrors."""

    #: Whatever the mirrored commands declare in `--describe`.
    AS_COMMAND = "as-command"
    #: Only a command's reading form; never writes or runs package code.
    READS = "reads"
    #: Stops a run the server started; writes nothing itself.
    STOPS = "stops"


@dataclass(frozen=True)
class ToolEffects:
    """A tool's hints, in the terms `--describe` uses.

    Attributes:
        mutating: Whether it changes anything: the project, or a run
            under way.
        destructive: Whether it runs project code or overwrites data.
    """

    mutating: bool = False
    destructive: bool = False


@dataclass(frozen=True)
class ToolSpec:
    """One tool: its name and title, the commands it mirrors, and its body.

    Attributes:
        name: The tool's name.
        title: A short human title.
        answer: The function that answers it; its first parameter is the
            workspace, and the rest are the tool's arguments.
        commands: The CLI commands it mirrors; empty for a tool no
            command has.
        access: What it may do, when that is less than its commands.
        open_world: Whether it can reach beyond the project, such as the
            network, where its commands don't already say so: a tool that
            only reads, such as score with `network`, says it here.
        flags: The command's flags whose effect the tool takes on, such as
            `--execute` or `--attest`. A tool is as grave as `--describe`
            says its command is with exactly these flags.
        relays: Splits the tool's document by author, so the strings the
            server copied rather than wrote go back in blocks of their
            own; None for a tool whose document is all the server's.
    """

    name: str
    title: str
    answer: ToolAnswer
    commands: tuple[str, ...] = ()
    access: Access = Access.AS_COMMAND
    open_world: bool = False
    flags: tuple[str, ...] = ()
    relays: RelayFinder | None = None

    def __post_init__(self) -> None:
        """Refuse a row that would have no hints to take.

        Raises:
            ValueError: When a tool mirrors no command and does not say
                what it does.
        """
        if not self.commands and self.access is Access.AS_COMMAND:
            raise ValueError(ERROR_UNDECLARED_ACCESS.format(name=self.name))

    def effects(self) -> ToolEffects:
        """The tool's hints: its commands' gravest, or what its access declares.

        Returns:
            Whether it writes and whether it is destructive.
        """
        if self.access is Access.READS:
            return ToolEffects()
        if self.access is Access.STOPS:
            return ToolEffects(mutating=True)
        return ToolEffects(
            mutating=any(command in MUTATING_COMMANDS for command in self.commands)
            or any(flag in MUTATING_FLAGS for flag in self.flags),
            destructive=any(
                command in DESTRUCTIVE_COMMANDS for command in self.commands
            )
            or any(flag in DESTRUCTIVE_FLAGS for flag in self.flags),
        )

    def reaches(self) -> bool:
        """The tool's open-world hint: what --describe says of its commands.

        A tool that runs its command reaches as far as `--describe` says
        the command does, with the tool's flags, so the server's hint and
        the command's `open_world` agree (MIRI-CLI-041 compares them). A
        plan tool, which runs nothing, says only what `open_world` says.

        Returns:
            Whether it can reach the network or a service off the machine.
        """
        if self.open_world:
            return True
        if self.access is not Access.AS_COMMAND:
            return False
        return any(command in OPEN_WORLD_COMMANDS for command in self.commands) or any(
            flag in OPEN_WORLD_FLAGS for flag in self.flags
        )

    def command(self) -> str | None:
        """The command an error's suggestions should name.

        Returns:
            The first mirrored command, or None for a tool no command
            mirrors: it has no `--help` to point at, and its own name is
            not a command.
        """
        return self.commands[0] if self.commands else None


TOOLS: tuple[ToolSpec, ...] = (
    # --- the wheel ---
    ToolSpec(
        name="score",
        title="Score a wheel against the MIRI Standard",
        answer=score.score,
        commands=("score",),
        access=Access.READS,
        open_world=True,
        relays=score.relayed_from_wheel,
    ),
    # --- the project ---
    ToolSpec(
        name="check",
        title="Quick check of a project's MIRI structure",
        answer=validate.check,
        commands=("check",),
    ),
    ToolSpec(
        name="validate",
        title="Validate a project's agent-metadata",
        answer=validate.validate,
        commands=("validate",),
        access=Access.READS,
    ),
    # --- miri itself ---
    ToolSpec(
        name="doctor",
        title="Diagnose the miri installation",
        answer=doctor.doctor,
        commands=("doctor",),
    ),
    ToolSpec(
        name="conformance",
        title="Run a behavioural check family against miri",
        answer=meta.conformance,
        commands=("conformance",),
    ),
    ToolSpec(
        name="version",
        title="The running miri version",
        answer=meta.version,
        commands=("version",),
    ),
    ToolSpec(
        name="changelog",
        title="What changed in each miri release",
        answer=meta.changelog,
        commands=("changelog",),
    ),
    ToolSpec(
        name="check_update",
        title="Whether a newer miri release exists",
        answer=meta.check_update,
        commands=("check-update",),
    ),
    # --- what a gated tool would do (its dry run), with its token ---
    ToolSpec(
        name="plan_init",
        title="Plan setting the project up for MIRI",
        answer=init.plan_init,
        commands=("init",),
        access=Access.READS,
    ),
    ToolSpec(
        name="plan_generate",
        title="Plan regenerating the agent metadata",
        answer=generate.plan_generate,
        commands=("generate",),
        access=Access.READS,
    ),
    ToolSpec(
        name="plan_build",
        title="Plan a MIRI-enhanced wheel build",
        answer=build.plan_build,
        commands=("build",),
        access=Access.READS,
    ),
    ToolSpec(
        name="plan_score_execute",
        title="Plan scoring a wheel by running its code",
        answer=score.plan_score_execute,
        commands=("score",),
        access=Access.READS,
    ),
    ToolSpec(
        name="plan_analyze_code",
        title="Plan running the code-quality tools on a project",
        answer=analyze.plan_analyze_code,
        commands=("analyze-code",),
        access=Access.READS,
    ),
    # --- the gated tools: each needs its plan's confirm token ---
    ToolSpec(
        name="init",
        title="Set the project up for MIRI (writes files)",
        answer=init.init,
        commands=("init",),
        flags=("--force",),
    ),
    ToolSpec(
        name="generate",
        title="Regenerate the agent metadata (writes files)",
        answer=generate.generate,
        commands=("generate",),
    ),
    ToolSpec(
        name="build",
        title="Build the wheel (runs project code, writes files)",
        answer=build.build,
        commands=("build",),
        flags=("--attest",),
    ),
    ToolSpec(
        name="score_execute",
        title="Score a wheel by running its code (runs code)",
        answer=score.score_execute,
        commands=("score",),
        flags=("--execute",),
        open_world=True,
    ),
    ToolSpec(
        name="analyze_code",
        title="Run the code-quality tools on a project (runs project code)",
        answer=analyze.analyze_code,
        commands=("analyze-code",),
    ),
    # --- the gated runs under way: follow one, stop one ---
    ToolSpec(
        name="run_status",
        title="Follow a build or an executing score",
        answer=runs.run_status,
        access=Access.READS,
    ),
    ToolSpec(
        name="cancel_run",
        title="Stop a build or an executing score",
        answer=runs.cancel_run,
        access=Access.STOPS,
    ),
)
