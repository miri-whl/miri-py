"""Running Pyrefly and asking it questions."""

from __future__ import annotations

import asyncio
import os
import shutil
import sys
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Final

from house_rules.constants import DIST_NAME, REFACTOR_EXTRA, TEXT_ENCODING
from house_rules.jsonio import Message, Node, NoFields, decode
from house_rules.refactor.wire import (
    Answer,
    Folder,
    Introduction,
    Landmark,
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
#: How many questions go out before the answers are read. Few enough to fit in
#: a pipe, or both sides would wait for the other to read.
_BATCH: Final[int] = 64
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
        self._shown: set[Path] = set()

    @classmethod
    def from_process(cls, process: asyncio.subprocess.Process) -> Pyrefly:
        """Wrap a Pyrefly that was just started.

        Args:
            process: The running program.

        Returns:
            The server.

        Raises:
            RefactorError: It started without pipes to talk through.
        """
        if process.stdout is None or process.stdin is None:
            raise RefactorError("Pyrefly started without its input and output")
        return cls(process.stdout, process.stdin)

    async def ask(self, method: Method, params: Message) -> Node:
        """Ask one question and wait for its answer.

        Args:
            method: What to ask.
            params: The question's fields.

        Returns:
            The answer.

        Raises:
            RefactorError: Pyrefly refused, stopped or took too long.
        """
        (answer,) = await self.ask_all(method, (params,))
        return answer

    async def ask_all(self, method: Method, given: Sequence[Message]) -> list[Node]:
        """Ask the same question about many things.

        It sends a batch before it reads the answers, which takes a fraction of
        the time of waiting for each one.

        Args:
            method: What to ask.
            given: Each question's fields.

        Returns:
            The answers, in the questions' order.

        Raises:
            RefactorError: Pyrefly refused, stopped or took too long.
        """
        answers: list[Node] = []
        for start in range(0, len(given), _BATCH):
            batch = given[start : start + _BATCH]
            try:
                async with asyncio.timeout(ANSWER_TIMEOUT_SECONDS):
                    answers += await self._batch(method, batch)
            except TimeoutError as error:
                raise RefactorError(f"Pyrefly gave no answer to {method}") from error
        return answers

    async def _batch(self, method: Method, given: Sequence[Message]) -> list[Node]:
        """Send some questions, then read their answers.

        Args:
            method: What to ask.
            given: Each question's fields.

        Returns:
            The answers, in the questions' order.

        Raises:
            RefactorError: Pyrefly refused or stopped.
        """
        numbers = range(self._asked + 1, self._asked + 1 + len(given))
        self._asked += len(given)
        for number, params in zip(numbers, given, strict=True):
            await self._send(Request(number, method, params))
        found: dict[int, Node] = {}
        while len(found) < len(numbers):
            reply = await self._next_reply()
            number = reply.at("id").number()
            if number not in numbers:
                continue
            failure = reply.at("error")
            if not failure.is_empty:
                raise RefactorError(f"Pyrefly refused {method}: {failure.value}")
            found[number] = reply.at("result")
        return [found[number] for number in numbers]

    async def introduce(self, root: Path) -> None:
        """Say which repo the questions are about.

        Args:
            root: The repo's root.
        """
        folder = Folder(root.as_uri(), root.name)
        await self.ask(Method.INITIALIZE, Introduction(root.as_uri(), (folder,)))
        await self._send(Notification(Method.INITIALIZED, NoFields()))

    async def show(self, path: Path) -> None:
        """Open a file without waiting, unless it is open already.

        Pyrefly answers a question about a file that isn't open with an empty
        list, the same answer it gives for a name nothing uses.

        Args:
            path: The file.
        """
        if path in self._shown:
            return
        self._shown.add(path)
        document = OpenDocument(path.as_uri(), path.read_text(encoding=TEXT_ENCODING))
        await self._send(Notification(Method.DID_OPEN, Opened(document)))

    async def open(self, known: Landmark) -> None:
        """Open a file, which starts the index, and wait until it is built.

        A question asked too early is answered from the open file alone, with no
        sign that anything is missing.

        Args:
            known: A name in the file, which the finished index must hold.

        Raises:
            RefactorError: The index never settled.
        """
        await self.show(known.path)
        previous: tuple[Node, ...] = ()
        for _ in range(int(ANSWER_TIMEOUT_SECONDS / QUIET_SECONDS)):
            await asyncio.sleep(QUIET_SECONDS)
            answer = await self.ask(Method.FIND_SYMBOL, SymbolSearch(known.name))
            found = answer.each()
            if found and found == previous:
                return
            previous = found
        raise RefactorError(f"Pyrefly never finished indexing {known.name}")

    async def _next_reply(self) -> Node:
        """Read messages until one is an answer.

        Returns:
            The answer, which carries its question's id.
        """
        while True:
            message = await self._read()
            if message.at("method").is_empty:
                return message
            if not message.at("id").is_empty:
                # It asks for settings, one per item. An empty object is the
                # default.
                items = message.at("params", "items").each()
                result = tuple(NoFields() for _ in items) or None
                await self._send(Answer(message.at("id"), result))

    async def _send(self, message: Message) -> None:
        """Write one message.

        Args:
            message: The message.

        Raises:
            RefactorError: Pyrefly stopped reading.
        """
        body = message.encode()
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
        server = Pyrefly.from_process(process)
        await server.introduce(root)
        yield server
    finally:
        if process.returncode is None:
            process.kill()
        await process.wait()
