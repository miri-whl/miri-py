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
command's reading form (`score` without `--execute`, `--output` or a
report file, `validate` without `--output`) says so with
`Access.READS`; a test holds every other row to the command's own
`--describe` annotations. A tool is idempotent when it changes nothing,
or only stops a run: one that writes or runs code promises nothing about
a second call.

Each tool's `outputSchema` comes from the model of its success document
(`outputs`): the payload its answer returns, in the success envelope, or
what the row names when the answer's return type can't say, such as a
plan's dry run with its token.

Each tool also says which command it is (`miri.command`, MCP Conformance
§3.2): `miri <command>` when its hints agree with that command's row in
`--describe`, and null for a tool no command mirrors or one that serves
only part of its command. `miri_describe` serves the server's own
describe document, built from this table, whose `command_line` names
miri's command line as the twin.
"""

from __future__ import annotations

import inspect
import typing
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Final, TypeAlias, TypedDict

from pydantic import BaseModel, JsonValue

from miri_framework.cli.describe import DescribeCommand

from ...constants.effects import (
    DESTRUCTIVE_COMMANDS,
    DESTRUCTIVE_FLAGS,
    MODEL_COMMANDS,
    MUTATING_COMMANDS,
    MUTATING_FLAGS,
    OPEN_WORLD_COMMANDS,
    OPEN_WORLD_FLAGS,
)
from ...constants.errors import (
    COMMAND_ERROR_CODES,
    GATED_TOOL_ERROR_CODES,
    SHARED_ERROR_CODES,
)
from ...core.json_types import JsonObject
from ...core.mcp.confirm import GatedTool
from ...core.mcp.origin import Relaying
from ...core.mcp.workspace import Workspace
from ...features.analyze import AnalyzePlan
from ...features.analyze import mcp as analyze
from ...features.build import BuildPayload
from ...features.build import mcp as build
from ...features.doctor import mcp as doctor
from ...features.generate import GeneratePayload
from ...features.generate import mcp as generate
from ...features.init import InitPayload
from ...features.init import mcp as init
from ...features.meta import mcp as meta
from ...features.score import ExecutionPlan
from ...features.score import mcp as score
from ...features.score.mcp import relayed_from_wheel
from ...features.validate import mcp as validate
from . import runs
from .clientconfig import EXECUTABLE
from .describe import server_document
from .outputs import PublishedDescribe, PublishedLintReport, enveloped, planned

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
ERROR_UNDECLARED_OUTPUT: Final[str] = (
    "tool {name} returns no payload model, so its row must name its output"
)
#: The key `typing.get_type_hints` holds a function's return type under.
RETURN_HINT: Final[str] = "return"
GATED_TOOLS: Final[frozenset[str]] = frozenset(tool.value for tool in GatedTool)


class Access(StrEnum):
    """What a tool may do, against the commands it mirrors."""

    #: Whatever the mirrored commands declare in `--describe`.
    AS_COMMAND = "as-command"
    #: Only a command's reading form; never writes or runs package code.
    READS = "reads"
    #: Stops a run the server started; writes nothing itself.
    STOPS = "stops"


class DescribeMarks(TypedDict):
    """A tool's effects under the names a describe-v2 command entry uses.

    Attributes:
        mutating: Whether it changes anything.
        destructive: Whether it runs project code or overwrites data.
    """

    mutating: bool
    destructive: bool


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

    def marks(self) -> DescribeMarks:
        """The two marks, as a describe-v2 command entry names them.

        Returns:
            `mutating` and `destructive`, ready to pass to `DescribeCommand`.
        """
        return {"mutating": self.mutating, "destructive": self.destructive}

    def read_only(self) -> bool:
        """Whether the tool only reads.

        Running project code can change anything, so a destructive tool is
        never read-only, whatever it writes itself.

        Returns:
            True when it neither changes anything nor is destructive.
        """
        return not (self.mutating or self.destructive)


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
        twin: Whether the tool names its command as `miri.command`.
            False for a tool that serves only part of its command, such
            as its reading form or its dry run, where the command's
            `--describe` row also covers what the tool never does, so
            the pair would disagree. A test holds every row's value to
            the command's row.
        output: The model of the tool's success document, when its
            answer's return type is not a payload model: a plan's dry run
            with its token, or a document the standard publishes a
            schema for. None takes the returned payload, enveloped.
    """

    name: str
    title: str
    answer: ToolAnswer
    commands: tuple[str, ...] = ()
    access: Access = Access.AS_COMMAND
    open_world: bool = False
    flags: tuple[str, ...] = ()
    relays: RelayFinder | None = None
    twin: bool = True
    output: type[BaseModel] | None = None

    def __post_init__(self) -> None:
        """Refuse a row that would have no hints, or no output schema, to take.

        Raises:
            ValueError: When a tool mirrors no command and does not say
                what it does.
        """
        if not self.commands and self.access is Access.AS_COMMAND:
            raise ValueError(ERROR_UNDECLARED_ACCESS.format(name=self.name))
        self.output_model()

    def output_model(self) -> type[BaseModel]:
        """The model of the tool's success document, which its `outputSchema` is.

        Returns:
            The row's `output`, or the payload model the answer returns,
            in the success envelope.

        Raises:
            ValueError: When the row names no output and the answer
                returns no payload model.
        """
        if self.output is not None:
            return self.output
        returned = typing.get_type_hints(self.answer).get(RETURN_HINT)
        if not (inspect.isclass(returned) and issubclass(returned, BaseModel)):
            raise ValueError(ERROR_UNDECLARED_OUTPUT.format(name=self.name))
        return enveloped(returned)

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

    def idempotent(self) -> bool:
        """The tool's idempotent hint: whether a second call adds nothing.

        A tool that changes nothing has the same effect however often it
        is called, and so does one that only stops a run, which a second
        call leaves stopping. A tool that writes or runs project code
        promises nothing about a second call.

        Returns:
            Whether repeating a call with the same arguments changes
            nothing more.
        """
        if self.access is Access.STOPS:
            return True
        return self.effects().read_only()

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

    def miri_command(self) -> str | None:
        """The command-line invocation the tool declares it is (`miri.command`).

        Returns:
            `miri <command>`, or None for a tool no command mirrors or one
            that serves only part of its command.
        """
        if not self.commands or not self.twin:
            return None
        return f"{EXECUTABLE} {self.commands[0]}"

    def error_codes(self) -> list[str]:
        """The codes the tool can raise, in their published names.

        Returns:
            Every command's shared codes, the mirrored commands' own, and
            for a gated tool the gate's, sorted.
        """
        codes = set(SHARED_ERROR_CODES)
        for command in self.commands:
            codes |= COMMAND_ERROR_CODES.get(command, frozenset())
        if self.name in GATED_TOOLS:
            codes |= GATED_TOOL_ERROR_CODES
        return sorted(codes)

    def uses_model(self) -> bool:
        """Whether a call can reach a language model.

        Returns:
            True when a mirrored command does; no miri command does.
        """
        return any(command in MODEL_COMMANDS for command in self.commands)

    def describe(self) -> DescribeCommand:
        """The tool as an entry of the server's describe document.

        Returns:
            Its name, title, marks and error codes. The marks are the
            tool's effects, so `mutating: false` with `destructive: false`
            is exactly a tool advertised as read-only.
        """
        return DescribeCommand(
            name=self.name,
            description=self.title,
            **self.effects().marks(),
            open_world=self.reaches(),
            uses_model=self.uses_model(),
            error_codes=self.error_codes(),
        )

    def command(self) -> str | None:
        """The command an error's suggestions should name.

        Returns:
            The first mirrored command, or None for a tool no command
            mirrors: it has no `--help` to point at, and its own name is
            not a command.
        """
        return self.commands[0] if self.commands else None


def miri_describe(workspace: Workspace) -> JsonObject:
    """Describe this server: who it is, how it is supported, and each tool it serves.

    Returns the describe-v2 document (Discovery Contract §6.4): miri's
    identity, support status and advisory sources, as `miri --describe`
    states them, and one entry per tool with what it changes, whether it
    can destroy data or reach the network, and the error codes it can
    raise. `command_line` names miri's command line, which ships beside
    this server; each tool's `miri.command` names its command there.

    Args:
        workspace: The project the server serves.

    Returns:
        The describe document.
    """
    del workspace  # It describes the server, not the project.
    return server_document(TOOLS)


TOOLS: tuple[ToolSpec, ...] = (
    # --- the wheel ---
    ToolSpec(
        name="score",
        title="Score a wheel against the MIRI Standard",
        answer=score.score,
        commands=("score",),
        access=Access.READS,
        open_world=True,
        relays=relayed_from_wheel,
        # --describe marks score destructive for --execute, never taken here.
        twin=False,
        output=PublishedLintReport,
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
        name="miri_describe",
        title="Describe this server and its tools",
        answer=miri_describe,
        access=Access.READS,
        output=PublishedDescribe,
    ),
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
        # --describe marks conformance destructive for --subject, never taken here.
        twin=False,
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
    # A plan runs nothing, and its command's --describe row says what the
    # run does, so a plan tool names no command as its twin.
    ToolSpec(
        name="plan_init",
        title="Plan setting the project up for MIRI",
        answer=init.plan_init,
        commands=("init",),
        access=Access.READS,
        twin=False,
        output=planned(InitPayload),
    ),
    ToolSpec(
        name="plan_generate",
        title="Plan regenerating the agent metadata",
        answer=generate.plan_generate,
        commands=("generate",),
        access=Access.READS,
        twin=False,
        output=planned(GeneratePayload),
    ),
    ToolSpec(
        name="plan_build",
        title="Plan a MIRI-enhanced wheel build",
        answer=build.plan_build,
        commands=("build",),
        access=Access.READS,
        twin=False,
        output=planned(BuildPayload),
    ),
    ToolSpec(
        name="plan_score_execute",
        title="Plan scoring a wheel by running its code",
        answer=score.plan_score_execute,
        commands=("score",),
        access=Access.READS,
        twin=False,
        output=planned(ExecutionPlan),
    ),
    ToolSpec(
        name="plan_analyze_code",
        title="Plan running the code-quality tools on a project",
        answer=analyze.plan_analyze_code,
        commands=("analyze-code",),
        access=Access.READS,
        twin=False,
        output=planned(AnalyzePlan),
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
        # It takes `network`; score's --describe row reaches nothing without it.
        twin=False,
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
