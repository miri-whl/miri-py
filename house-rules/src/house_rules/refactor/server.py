"""Running Pyrefly and asking it questions."""

from __future__ import annotations

import asyncio
import os
import shutil
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Final

from house_rules.constants import DIST_NAME, REFACTOR_EXTRA, TEXT_ENCODING
from house_rules.jsonio import Node, NoFields, decode, encode
from house_rules.refactor.wire import (
    Answer,
    Folder,
    Introduction,
    Method,
    Notification,
    OpenDocument,
    Opened,
    RefactorError,
    Request,
    SymbolSearch,
)

PYREFLY: Final[str] = "pyrefly"
#: Without one of these at the root, Pyrefly answers from part of the repo and
#: gives no sign of it.
PROJECT_FILES: Final[tuple[str, ...]] = ("pyproject.toml", "pyrefly.toml")
ANSWER_TIMEOUT_SECONDS: Final[float] = 60.0
#: How long the index must stay the same before it counts as built.
QUIET_SECONDS: Final[float] = 2.0
_HEADER_END: Final[bytes] = b"\r\n\r\n"
_LENGTH_HEADER: Final[bytes] = b"content-length"


def pyrefly_binary() -> str:
    """Find the `pyrefly` command, preferring the one beside this Python.

    Returns:
        The command's path.

    Raises:
        RefactorError: No `pyrefly` is installed.
    """
    search = os.pathsep.join(
        [str(Path(sys.executable).parent), os.environ.get("PATH", "")]
    )
    found = shutil.which(PYREFLY, path=search)
    if found is None:
        raise RefactorError(
            f"`{PYREFLY}` is not installed; install {DIST_NAME}[{REFACTOR_EXTRA}]"
        )
    return found


class Pyrefly:
    """One running Pyrefly."""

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

    async def ask(self, method: Method, params: object) -> Node:
        """Ask one question and wait for its answer.

        Args:
            method: What to ask.
            params: The question's dataclass.

        Returns:
            The answer.

        Raises:
            RefactorError: Pyrefly refused, stopped or took too long.
        """
        self._asked += 1
        number = self._asked
        try:
            async with asyncio.timeout(ANSWER_TIMEOUT_SECONDS):
                await self._send(Request(number, method, params))
                reply = await self._reply_to(number)
        except TimeoutError as error:
            raise RefactorError(f"Pyrefly gave no answer to {method}") from error
        failure = reply.at("error")
        if not failure.is_empty:
            raise RefactorError(f"Pyrefly refused {method}: {failure.value}")
        return reply.at("result")

    async def introduce(self, root: Path) -> None:
        """Say which repo the questions are about.

        Args:
            root: The repo's root.
        """
        folder = Folder(root.as_uri(), root.name)
        await self.ask(Method.INITIALIZE, Introduction(root.as_uri(), (folder,)))
        await self._send(Notification(Method.INITIALIZED, NoFields()))

    async def open(self, path: Path, known: str) -> None:
        """Open a file, which starts the index, and wait until it is built.

        A question asked too early is answered from the open file alone, with no
        sign that anything is missing.

        Args:
            path: The file.
            known: A name the file defines, which the finished index must hold.

        Raises:
            RefactorError: The index never settled.
        """
        document = OpenDocument(path.as_uri(), path.read_text(encoding=TEXT_ENCODING))
        await self._send(Notification(Method.DID_OPEN, Opened(document)))
        previous: tuple[Node, ...] = ()
        for _ in range(int(ANSWER_TIMEOUT_SECONDS / QUIET_SECONDS)):
            await asyncio.sleep(QUIET_SECONDS)
            found = (await self.ask(Method.FIND_SYMBOL, SymbolSearch(known))).each()
            if found and found == previous:
                return
            previous = found
        raise RefactorError(f"Pyrefly never finished indexing {known}")

    async def _reply_to(self, number: int) -> Node:
        """Read messages until one answers a question.

        Args:
            number: The question's id.

        Returns:
            Its answer.
        """
        while True:
            message = await self._read()
            if message.at("method").is_empty:
                if message.at("id").value == number:
                    return message
                continue
            if not message.at("id").is_empty:
                # It asks for settings, one per item. An empty object is the
                # default.
                items = message.at("params", "items").each()
                result = tuple(NoFields() for _ in items) or None
                await self._send(Answer(message.at("id"), result))

    async def _send(self, message: object) -> None:
        """Write one message.

        Args:
            message: Its dataclass.

        Raises:
            RefactorError: Pyrefly stopped reading.
        """
        body = encode(message)
        try:
            self._questions.write(b"Content-Length: %d%s" % (len(body), _HEADER_END))
            self._questions.write(body)
            await self._questions.drain()
        except ConnectionError as error:
            raise RefactorError("Pyrefly stopped") from error

    async def _read(self) -> Node:
        """Read one message.

        Returns:
            The message.

        Raises:
            RefactorError: Pyrefly stopped, or named no length.
        """
        try:
            header = await self._replies.readuntil(_HEADER_END)
            for line in header.splitlines():
                name, _, value = line.partition(b":")
                if name.strip().lower() == _LENGTH_HEADER:
                    return decode(await self._replies.readexactly(int(value)))
        except asyncio.IncompleteReadError as error:
            raise RefactorError("Pyrefly stopped before it answered") from error
        raise RefactorError("Pyrefly sent a message without a length")


@asynccontextmanager
async def running(root: Path) -> AsyncIterator[Pyrefly]:
    """Run Pyrefly on a repo, and stop it at the end whatever happens.

    Args:
        root: The repo's root.

    Yields:
        The server, ready for questions.

    Raises:
        RefactorError: Pyrefly isn't installed or didn't start, or the repo has
            no project file.
    """
    if not any((root / name).is_file() for name in PROJECT_FILES):
        raise RefactorError(
            f"{root} has no {' or '.join(PROJECT_FILES)}, and Pyrefly misses uses "
            "without one"
        )
    process = await asyncio.create_subprocess_exec(
        pyrefly_binary(),
        "lsp",
        cwd=root,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        if process.stdout is None or process.stdin is None:
            raise RefactorError("Pyrefly started without its input and output")
        server = Pyrefly(process.stdout, process.stdin)
        await server.introduce(root)
        yield server
    finally:
        if process.returncode is None:
            process.kill()
        await process.wait()
