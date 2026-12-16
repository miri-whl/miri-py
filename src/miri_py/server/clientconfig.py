"""What an MCP client needs to start this project's server (`miri serve --print-config`).

Two forms of the same thing: the `claude mcp add` line for Claude Code,
and the `mcpServers` block other clients read from a JSON file. Both name
the project with `-C` and an absolute path, and the `miri` that printed
them by its absolute path, so the server starts against this project,
from this install (which has the `mcp` extra), wherever the client
launches it from.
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


class ClientEntry(BaseModel):
    """How a client starts the server: a command and its arguments.

    Attributes:
        command: The executable, by absolute path where it could be found.
        args: Its arguments.
    """

    model_config = ConfigDict(frozen=True)

    command: str
    args: list[str]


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
    mcp_servers: dict[str, ClientEntry] = Field(alias="mcpServers")

    @classmethod
    def of(cls, project: Path, executable: str) -> ClientConfig:
        """The config that starts `miri serve` against one project.

        Args:
            project: The project folder; made absolute.
            executable: The `miri` to start.

        Returns:
            The `claude mcp add` line and the `mcpServers` block.
        """
        where = str(project.resolve())
        args = [SERVE_COMMAND, WORKSPACE_OPTION, where]
        line = shlex.join(
            ["claude", "mcp", "add", SERVER_NAME, "--", executable, *args]
        )
        return cls(
            name=SERVER_NAME,
            project=where,
            claude_code=line,
            mcp_servers={SERVER_NAME: ClientEntry(command=executable, args=args)},
        )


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
