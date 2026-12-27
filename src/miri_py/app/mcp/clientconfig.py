"""What an MCP client needs to start this project's server (`miri serve --print-config`).

Two forms of the same thing: the `claude mcp add` line for Claude Code,
and the `mcpServers` block other clients read from a JSON file. Over
stdio, both name the project with `-C` and an absolute path, and the
`miri` that printed them by its absolute path, so the server starts
against this project, from this install (which has the `mcp` extra),
wherever the client launches it from. Over HTTP the server is already
running, so both name its URL, and the token by its variable only.
"""

from __future__ import annotations

import shlex
import shutil
import sys
from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

# The name a client lists the server under. The consumer server is
# registered as `miri-context`; this one serves a project being built.
SERVER_NAME: Final[str] = "miri-producer"
# The executable's name, which a launcher on PATH also carries.
EXECUTABLE: Final[str] = "miri"
SERVE_COMMAND: Final[str] = "serve"
WORKSPACE_OPTION: Final[str] = "-C"
TRANSPORT_HTTP: Final[str] = "http"
HEADER_AUTHORIZATION: Final[str] = "Authorization"
# The token by name, never by value: a shell expands the first when the
# line is run, and Claude Code expands the second when it reads the block.
AUTHORIZATION_FOR_SHELL: Final[str] = HEADER_AUTHORIZATION + ": Bearer $MCP_TOKEN"
AUTHORIZATION_FOR_FILE: Final[str] = "Bearer ${MCP_TOKEN}"


class ClientEntry(BaseModel):
    """How a client starts the server: a command and its arguments.

    Attributes:
        command: The executable, by absolute path where it could be found.
        args: Its arguments.
    """

    model_config = ConfigDict(frozen=True)

    command: str
    args: list[str]


class HttpClientEntry(BaseModel):
    """How a client reaches a server already listening over HTTP.

    Attributes:
        type: The transport, as client settings files name it.
        url: The endpoint.
        headers: What each request carries: the token, by name.
    """

    model_config = ConfigDict(frozen=True)

    type: str = Field(default=TRANSPORT_HTTP)
    url: str
    headers: dict[str, str] = Field(default_factory=dict)


class ClientConfig(BaseModel):
    """The `serve --print-config` payload: one server, in both client forms.

    Attributes:
        command: The command that produced it.
        name: The name a client lists the server under.
        project: The folder the server will serve, absolute.
        claude_code: The `claude mcp add` line, quoted for a POSIX shell.
        mcp_servers: The block other clients read, keyed by server name.
    """

    # Published as `mcpServers`, the key every client's settings file uses,
    # so the block can be pasted as it is printed.
    model_config = ConfigDict(
        frozen=True, populate_by_name=True, serialize_by_alias=True
    )

    command: str = Field(default=SERVE_COMMAND)
    name: str
    project: str
    claude_code: str
    mcp_servers: dict[str, ClientEntry | HttpClientEntry] = Field(alias="mcpServers")

    @classmethod
    def of(cls, project: Path, executable: str) -> ClientConfig:
        """The config that starts `miri serve` against one project.

        Args:
            project: The project folder; made absolute.
            executable: The `miri` to start.

        Returns:
            The `claude mcp add` line and the `mcpServers` block.
        """
        return cls.starting(project, [executable, *serve_arguments(project)])

    @classmethod
    def starting(cls, project: Path, argv: list[str]) -> ClientConfig:
        """The config that starts the server by a command line of its own.

        A sandbox starts the server inside a runtime, so the command a
        client runs is the runtime's, with `miri serve` at its end.

        Args:
            project: The project folder; made absolute.
            argv: The command and its arguments.

        Returns:
            The `claude mcp add` line and the `mcpServers` block.
        """
        command, *args = argv
        line = shlex.join(["claude", "mcp", "add", SERVER_NAME, "--", *argv])
        return cls(
            name=SERVER_NAME,
            project=str(project.resolve()),
            claude_code=line,
            mcp_servers={SERVER_NAME: ClientEntry(command=command, args=args)},
        )

    @classmethod
    def over_http(cls, project: Path, url: str, token: bool) -> ClientConfig:
        """The config that reaches `miri serve --http` at its URL.

        The server is started by hand, and the client only connects.

        Args:
            project: The folder the server serves.
            url: Its endpoint.
            token: Whether it requires `MCP_TOKEN`.

        Returns:
            The `claude mcp add` line and the `mcpServers` block, each
            naming the token's variable, never its value.
        """
        line = shlex.join(
            ["claude", "mcp", "add", "--transport", TRANSPORT_HTTP, SERVER_NAME, url]
        )
        headers = {}
        if token:
            # Double quotes, so the shell running the line puts the token in.
            line += f' --header "{AUTHORIZATION_FOR_SHELL}"'
            headers = {HEADER_AUTHORIZATION: AUTHORIZATION_FOR_FILE}
        return cls(
            name=SERVER_NAME,
            project=str(project.resolve()),
            claude_code=line,
            mcp_servers={SERVER_NAME: HttpClientEntry(url=url, headers=headers)},
        )


def serve_arguments(project: Path) -> list[str]:
    """The arguments after `miri` that serve one project over stdio.

    Args:
        project: The project folder; made absolute.

    Returns:
        `serve -C <project>`.
    """
    return [SERVE_COMMAND, WORKSPACE_OPTION, str(project.resolve())]


def running_executable() -> str:
    """The `miri` being run, by absolute path, or the bare name as a fallback.

    The install that printed the config is the one known to have the `mcp`
    extra; a `miri` found later on a client's PATH may be another. The
    script is looked for beside the running interpreter, where a venv or a
    tool install puts it.

    Returns:
        The running install's `miri` script, else the one on PATH, else
        `miri`.
    """
    # Not resolved: a venv's python is a link to the base interpreter,
    # whose folder holds no `miri`.
    beside = Path(sys.executable).parent / EXECUTABLE
    if beside.is_file():
        return str(beside.absolute())
    return shutil.which(EXECUTABLE) or EXECUTABLE
