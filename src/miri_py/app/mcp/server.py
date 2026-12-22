"""The producer MCP server: the tool table over the Python SDK, on stdio or HTTP.

This is the one module that imports the SDK. It turns each row of
`app.mcp.tools.TOOLS` into an MCP tool whose result is the document the
mirrored command prints with `--json`: the same envelope, the same
fields, the same error codes. A tool never runs `miri` as a subprocess;
it calls the service function the command calls.

The server serves one project, fixed when it starts, and binds it to
every tool, so the agent names paths relative to the project and never
the project itself.
"""

from __future__ import annotations

import functools
import inspect
import json
import logging
import typing
from collections.abc import Callable
from typing import Final

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ResourceError, ResourceNotFoundError
from mcp.server.mcpserver.prompts.base import Prompt
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import CallToolResult, TextContent, ToolAnnotations
from pydantic import JsonValue

from miri_framework.cli.output import (
    ErrorCode,
    MachineError,
    build_error_envelope,
)

from ..._version import package_version
from ...core.json_types import JsonObject
from ...core.mcp.background import MESSAGE_CRASHED, as_document
from ...core.mcp.workspace import Workspace
from ...core.service import ServiceError
from .clientconfig import SERVER_NAME
from .http import ENDPOINT_PATH, HttpGuard, HttpSettings
from .prompts import PROMPTS, PromptAnswer
from .resources import RESOURCES, ResourceMissing, ResourceSpec
from .tools import TOOLS, ToolAnswer, ToolSpec

# The SDK logs each failed call at INFO; a client shows the server's
# stderr, where that is noise next to the tool's own error result.
LOG_LEVEL: Final = "WARNING"
_LOG = logging.getLogger(__name__)

# The key `__annotations__` holds a function's return type under.
RETURN_ANNOTATION: Final = "return"
# The parameter each tool body takes first, which the server binds.
WORKSPACE_PARAMETER: Final[str] = "workspace"
# Where a docstring's sections start; the input schema already carries
# each argument's description.
DOCSTRING_SECTIONS: Final[tuple[str, ...]] = ("Args:", "Returns:", "Raises:")
ENVELOPE_OK: Final[str] = "ok"

INSTRUCTIONS: Final[str] = """\
miri makes Python wheels agent-ready under the MIRI Standard. This server \
serves the project at {project}; every path a tool takes is relative to it, \
and a path outside it is refused.

Every tool returns the document the matching miri command prints with \
--json. Most carry schema_version, ok and the command's own fields; score \
returns the lint-report-v1 document itself. A failure returns ok: false and \
an error with a machine code and suggestions. The codes are the MIRI \
Standard's (VALIDATION, CONFIRMATION_REQUIRED, TRANSIENT, FLAG_REMOVED) \
wherever one applies, and miri's own otherwise; a renamed code also \
carries its old name as legacy_code. retryable says whether the same call \
can succeed later. A non-compliant project or a failing check is a result, not an \
error.

Start with score on the built wheel. Its first_move groups the failing MUST \
checks by root cause, the root that clears the most other checks first; its \
scores.substance.documents rows each carry the effort their fix takes and \
whether it blocks the rest, so take the blockers, then the least effort. \
check and validate read the project's source and its \
agent-metadata. These tools write nothing and run no project code; score \
skips the checks that would and reports them as unassessed.

Four tools write into the project or run its code: init, generate, build and \
score_execute. Each needs the confirm token its plan tool (plan_init, \
plan_generate, plan_build, plan_score_execute) returns for the same \
arguments. A plan lists every file the run would touch, or every example it \
would run. Show the person the plan, and call the tool only when they say \
to. A token lasts ten minutes and starts one run. It is refused if the \
plan changed, or if the contents of a file the run reads (the project's \
files, or the wheel) changed since the plan, even when the plan still \
lists the same files.

build and score_execute answer at once with a run id and go on in the \
background: run_status (with wait_seconds to wait for the end) gives the \
run's step and, once it ends, the document its command prints or its \
error, and cancel_run stops it at its next step. The server makes one \
gated run at a time; a gated call while one is under way is refused with \
TRANSIENT, which is retryable. The token is not spent, but the retry still \
checks it: after a run that changed the project (a build does) it is \
refused, and you plan again.

The server keeps the last score report at miri://project/score/last, and \
lists the package's agent-metadata documents at \
miri://project/agent-metadata, each with the URI to read it at. Two \
prompts, make_agent_ready and fix_first_must_failure, walk the whole loop: \
score, read first_move, plan the fix, confirm, run and score again."""


def _result(document: JsonObject) -> CallToolResult:
    """A tool result carrying one document, as structured content and as text.

    Args:
        document: The success or failure document.

    Returns:
        The result; its text is the JSON the command prints, and it is an
        error exactly when the document says `ok: false`.
    """
    return CallToolResult(
        content=[TextContent(type="text", text=json.dumps(document))],
        structured_content=document,
        is_error=document.get(ENVELOPE_OK) is False,
    )


def _description(answer: ToolAnswer | PromptAnswer) -> str:
    """A tool's or a prompt's description: its docstring, without the Google sections.

    Args:
        answer: The tool's or the prompt's body.

    Returns:
        The summary and the paragraphs after it.
    """
    lines: list[str] = []
    for line in inspect.cleandoc(answer.__doc__ or "").splitlines():
        if line.strip() in DOCSTRING_SECTIONS:
            break
        lines.append(line)
    return "\n".join(lines).strip()


def _as_tool(spec: ToolSpec, workspace: Workspace) -> Callable[..., CallToolResult]:
    """Wrap a tool's body so it answers in the command's envelope.

    Args:
        spec: The tool's row.
        workspace: The project the server serves, bound as the body's
            first argument.

    Returns:
        The function the SDK registers.
    """
    answer = spec.answer

    @functools.wraps(answer)
    def tool(**arguments: JsonValue) -> CallToolResult:
        try:
            return _result(as_document(answer(workspace, **arguments)))
        except ServiceError as error:
            return _result(build_error_envelope(_machine_error(error, spec)))
        except Exception:
            _LOG.exception("tool %s failed unexpectedly", spec.name)
            crashed = MachineError(
                code=ErrorCode.INTERNAL_ERROR, message=MESSAGE_CRASHED
            )
            return _result(build_error_envelope(crashed))

    return _carry_parameters(tool, answer)


def _machine_error(error: ServiceError, spec: ToolSpec) -> MachineError:
    """A tool's error, with suggestions that name only real surfaces.

    Suggestions derived from the code name the mirrored command (`run
    miri score --help`). A tool no command mirrors, such as run_status,
    would be sent to `miri run_status --help`, which exits 2; it keeps
    only the suggestions its error states, and its message says the rest.

    Args:
        error: The service's failure.
        spec: The tool's row.

    Returns:
        The envelope's error object.
    """
    command = spec.command()
    if command is not None:
        return error.machine_error(command)
    return error.machine_error().model_copy(
        update={"suggestions": error.suggestions or []}
    )


def _carry_parameters(
    wrapper: Callable[..., CallToolResult], body: ToolAnswer
) -> Callable[..., CallToolResult]:
    """Give a wrapper the body's parameters after the workspace.

    The SDK builds the input schema from the signature and annotations it
    reads off the registered function; neither may point back at the body,
    whose workspace parameter the agent never passes and whose return type
    would otherwise become the tool's output schema.

    Args:
        wrapper: The function the SDK registers, made by `functools.wraps`.
        body: The function it calls.

    Returns:
        The wrapper, carrying the body's tool arguments with their
        annotations resolved.

    Raises:
        TypeError: When the body does not take the workspace first.
    """
    hints = typing.get_type_hints(body, include_extras=True)
    first, *rest = inspect.signature(body).parameters.values()
    if first.name != WORKSPACE_PARAMETER:
        raise TypeError(f"{body.__name__} must take {WORKSPACE_PARAMETER} first")
    params = [param.replace(annotation=hints[param.name]) for param in rest]
    del wrapper.__wrapped__  # type: ignore[attr-defined]
    wrapper.__signature__ = inspect.Signature(  # type: ignore[attr-defined]
        params, return_annotation=CallToolResult
    )
    wrapper.__annotations__ = {param.name: param.annotation for param in params}
    wrapper.__annotations__[RETURN_ANNOTATION] = CallToolResult
    return wrapper


def _annotations(spec: ToolSpec) -> ToolAnnotations:
    """The tool's hints, from the sets `--describe` publishes.

    Args:
        spec: The tool's row.

    Returns:
        Read-only and destructive as the commands declare them, and open
        world for a tool that can reach the network.
    """
    effects = spec.effects()
    return ToolAnnotations(
        title=spec.title,
        # Running project code can change anything, so a destructive tool
        # is never advertised as read-only, whatever it writes itself.
        read_only_hint=not (effects.mutating or effects.destructive),
        destructive_hint=effects.destructive,
        open_world_hint=spec.open_world,
    )


def _read(spec: ResourceSpec, workspace: Workspace, *names: str) -> str:
    """Answer a resource, failing in the protocol's terms.

    Args:
        spec: The resource's row.
        workspace: The project the server serves.
        names: The document's name, for a template.

    Returns:
        The resource's text.

    Raises:
        ResourceNotFoundError: When what was asked for is not there.
        ResourceError: When the body refuses it, such as a path out of
            the project.
    """
    try:
        return spec.answer(workspace, *names)
    except ResourceMissing as missing:
        raise ResourceNotFoundError(str(missing)) from missing
    except ServiceError as error:
        raise ResourceError(error.message) from error


def _add_resource(server: MCPServer, spec: ResourceSpec, workspace: Workspace) -> None:
    """Register one resource row, bound to the project.

    The SDK tells a template from a fixed resource by the URI, and binds
    a template's variable to the parameter of the same name, so each
    kind gets a reader with exactly the parameters its URI holds.

    Args:
        server: The server.
        spec: The resource's row.
        workspace: The project the server serves.
    """
    register = server.resource(
        spec.uri,
        name=spec.name,
        title=spec.title,
        description=spec.description,
        mime_type=spec.mime_type,
    )
    if spec.templated:

        def read_document(name: str) -> str:
            return _read(spec, workspace, name)

        register(read_document)
        return

    def read() -> str:
        return _read(spec, workspace)

    register(read)


def build_server(workspace: Workspace) -> MCPServer:
    """The server for one project, with every tool, resource and prompt in its table.

    Args:
        workspace: The project it serves, named in its instructions.

    Returns:
        The server, ready to run over a transport.
    """
    server = MCPServer(
        name=SERVER_NAME,
        version=package_version(),
        log_level=LOG_LEVEL,
        instructions=INSTRUCTIONS.format(project=workspace.root),
    )
    for spec in TOOLS:
        server.add_tool(
            _as_tool(spec, workspace),
            name=spec.name,
            title=spec.title,
            description=_description(spec.answer),
            annotations=_annotations(spec),
        )
    for resource in RESOURCES:
        _add_resource(server, resource, workspace)
    for prompt in PROMPTS:
        server.add_prompt(
            Prompt.from_function(
                prompt.answer,
                name=prompt.name,
                title=prompt.title,
                description=_description(prompt.answer),
            )
        )
    return server


def serve_stdio(workspace: Workspace) -> None:
    """Serve one project over stdio until the client hangs up.

    Args:
        workspace: The project it serves.
    """
    build_server(workspace).run("stdio")


def http_app(workspace: Workspace, settings: HttpSettings) -> HttpGuard:
    """The server as an ASGI application, behind its guard.

    The SDK's own Host and Origin check is turned off: it would accept
    any port on localhost, a page on another local port included, and two
    checks with two lists would disagree. The guard is the one check.

    Args:
        workspace: The project it serves.
        settings: Where it listens, the names it answers to, its token.

    Returns:
        The guarded application.
    """
    app = build_server(workspace).streamable_http_app(
        streamable_http_path=ENDPOINT_PATH,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=False
        ),
        host=settings.host,
    )
    return HttpGuard(app, settings)


def serve_http(workspace: Workspace, settings: HttpSettings) -> None:
    """Serve one project over streamable HTTP until interrupted.

    Args:
        workspace: The project it serves.
        settings: Where it listens, the names it answers to, its token.
    """
    import uvicorn

    uvicorn.run(
        http_app(workspace, settings),
        host=settings.host,
        port=settings.port,
        log_level=LOG_LEVEL.lower(),
    )
