"""Asking a fresh Serena one question, over its standard input and output.

Serena is an MCP server: one JSON message a line. Only the four messages the
check needs are written here, so house-rules doesn't depend on an MCP library.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import re
import signal
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from house_rules import package_version
from house_rules.constants import DIST_NAME
from house_rules.jsonio import Message, Node, NoFields, ToolError, decode

SERVER_ARGS: Final[tuple[str, ...]] = (
    "start-mcp-server",
    "--context",
    "claude-code",
    "--project-from-cwd",
)
ANSWER_TIMEOUT_SECONDS: Final[float] = 90.0
STOP_TIMEOUT_SECONDS: Final[float] = 10.0
#: Serena's manual comes as one line, longer than asyncio's default limit.
_LINE_LIMIT: Final[int] = 16 * 1024 * 1024
_SESSION_ID: Final[re.Pattern[str]] = re.compile(r"session id is `(\w+)`")
_MANUAL_TOOL: Final[str] = "initial_instructions"
_REPL_TOOL: Final[str] = "serena_repl"


@dataclass(frozen=True)
class ClientInfo(Message):
    """Who is asking."""

    name: str
    version: str


@dataclass(frozen=True)
class Introduction(Message):
    """The first question's fields."""

    client_info: ClientInfo
    capabilities: NoFields = NoFields()
    protocol_version: str = "2025-06-18"


@dataclass(frozen=True)
class Code(Message):
    """Python for Serena to run in one session."""

    session: str
    code: str


@dataclass(frozen=True)
class ToolUse(Message):
    """A call of one of Serena's tools."""

    name: str
    arguments: Message = NoFields()


@dataclass(frozen=True)
class Question(Message):
    """A message that gets an answer."""

    id: int
    method: str
    params: Message
    jsonrpc: str = "2.0"


@dataclass(frozen=True)
class Notice(Message):
    """A message that gets none."""

    method: str
    jsonrpc: str = "2.0"


class SerenaSession:
    """One running Serena."""

    def __init__(
        self, replies: asyncio.StreamReader, questions: asyncio.StreamWriter
    ) -> None:
        """Wrap a started server's output and input.

        Args:
            replies: What it writes.
            questions: What it reads.
        """
        self._replies = replies
        self._questions = questions
        self._asked = 0

    @classmethod
    def from_process(cls, process: asyncio.subprocess.Process) -> SerenaSession:
        """Wrap a Serena that was just started.

        Args:
            process: The running program.

        Returns:
            The session.

        Raises:
            ToolError: It started without pipes to talk through.
        """
        if process.stdout is None or process.stdin is None:
            raise ToolError("Serena started without its input and output")
        return cls(process.stdout, process.stdin)

    async def introduce(self) -> None:
        """Say who is asking, which Serena wants before any question."""
        info = ClientInfo(DIST_NAME, package_version())
        await self._ask("initialize", Introduction(info))
        await self._send(Notice("notifications/initialized"))

    async def run(self, code: str) -> str:
        """Run Python inside Serena.

        Args:
            code: The code; its last expression is the answer.

        Returns:
            The answer as text, or Serena's manual when that names no session.
        """
        manual = await self._use(ToolUse(_MANUAL_TOOL))
        found = _SESSION_ID.search(manual)
        if found is None:
            return manual
        return await self._use(ToolUse(_REPL_TOOL, Code(found.group(1), code)))

    async def _use(self, tool: ToolUse) -> str:
        """Call a tool.

        Args:
            tool: The call.

        Returns:
            The text it answered with.
        """
        answer = await self._ask("tools/call", tool)
        blocks = answer.at("content").each()
        return "\n".join(block.at("text").text(default="") for block in blocks)

    async def _ask(self, method: str, params: Message) -> Node:
        """Ask one question and wait for its answer.

        Args:
            method: What to ask.
            params: The question's fields.

        Returns:
            The answer.

        Raises:
            ToolError: Serena refused, stopped or took too long.
        """
        self._asked += 1
        try:
            async with asyncio.timeout(ANSWER_TIMEOUT_SECONDS):
                await self._send(Question(self._asked, method, params))
                reply = Node()
                while reply.at("id").value != self._asked:
                    line = await self._replies.readline()
                    if not line:
                        raise ToolError("Serena stopped before it answered")
                    reply = decode(line)
        except TimeoutError as error:
            raise ToolError(f"Serena gave no answer to {method}") from error
        failure = reply.at("error")
        if not failure.is_empty:
            raise ToolError(f"Serena refused {method}: {failure.value}")
        return reply.at("result")

    async def _send(self, message: Message) -> None:
        """Write one message.

        Args:
            message: The message.

        Raises:
            ToolError: Serena stopped reading.
        """
        try:
            self._questions.write(message.encode() + b"\n")
            await self._questions.drain()
        except ConnectionError as error:
            raise ToolError("Serena stopped") from error


@asynccontextmanager
async def running(serena: str, root: Path) -> AsyncIterator[SerenaSession]:
    """Run a Serena of our own, and stop it and what it started at the end.

    Args:
        serena: The `serena` command's path.
        root: The checkout to serve.

    Yields:
        The server, ready for questions.

    Raises:
        ToolError: It started without its input and output.
    """
    process = await asyncio.create_subprocess_exec(
        serena,
        *SERVER_ARGS,
        *("--open-web-dashboard", "false"),
        cwd=root,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
        limit=_LINE_LIMIT,
        # Serena starts an analyser of its own; one group lets us stop both.
        start_new_session=True,
    )
    try:
        session = SerenaSession.from_process(process)
        await session.introduce()
        yield session
    finally:
        if process.stdin is not None:
            process.stdin.close()
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(process.wait(), STOP_TIMEOUT_SECONDS)
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(process.pid, signal.SIGKILL)
        await process.wait()
