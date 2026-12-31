"""Reading a shell command well enough to say which files it touches."""

from __future__ import annotations

import re
import shlex
from dataclasses import dataclass
from pathlib import PurePath
from typing import Final

from house_rules.constants import PYTHON_SUFFIX

#: A here-document. Its body is text being written, so it is left out.
_HEREDOC: Final[re.Pattern[str]] = re.compile(
    r"<<-?\s*(['\"]?)(\w+)\1(.*?)\n.*?^\s*\2\s*$", flags=re.DOTALL | re.MULTILINE
)
_PIPES: Final[frozenset[str]] = frozenset({"|", "|&"})
_SEPARATORS: Final[frozenset[str]] = _PIPES | {";", "&&", "||", "&", "(", ")"}
_WRITES: Final[frozenset[str]] = frozenset({">", ">>", ">|", "&>", "&>>"})
_REDIRECTIONS: Final[frozenset[str]] = _WRITES | {"<", "<<", "<<<", ">&", "<&"}
_ASSIGNMENT: Final[re.Pattern[str]] = re.compile(r"[A-Za-z_]\w*=")
_IN_PLACE: Final[re.Pattern[str]] = re.compile(r"-[a-zA-Z]*i|--in-place")
_IN_PLACE_EDITORS: Final[frozenset[str]] = frozenset({"sed", "gsed", "perl"})
_COPIER: Final[str] = "tee"
_READERS: Final[frozenset[str]] = frozenset(
    {"cat", "head", "tail", "sed", "awk", "less", "more", "bat"}
)
_SEARCHERS: Final[frozenset[str]] = frozenset(
    {"grep", "rg", "ag", "ack", "fgrep", "egrep", "ugrep", "ug"}
)


@dataclass(frozen=True)
class Invocation:
    """One program run by a command line.

    Attributes:
        words: The program and its arguments, without redirections.
        writes_to: The files its output is redirected to.
        is_piped: Whether it reads another program's output.
    """

    words: tuple[str, ...]
    writes_to: tuple[str, ...] = ()
    is_piped: bool = False

    @property
    def program(self) -> str:
        """The program's name.

        Returns:
            Its base name, or "" when only a redirection was given.
        """
        return PurePath(self.words[0]).name if self.words else ""

    def edited_python(self) -> tuple[str, ...]:
        """The Python files it changes in place or writes over.

        Returns:
            Their paths, as written.
        """
        named = {PurePath(word).name for word in self.words}
        in_place = any(_IN_PLACE.match(word) for word in self.words)
        edits = (in_place and _IN_PLACE_EDITORS & named) or _COPIER in named
        return _python((*self.writes_to, *(self.words if edits else ())))

    def reads_python(self) -> bool:
        """Whether it reads Python files, or searches where they may be.

        Returns:
            True for `cat a.py` and `grep x src`, False for `cat a.log` and for
            a search through another program's output.
        """
        if self.program in _READERS:
            return bool(_python(self.words[1:]))
        if self.program not in _SEARCHERS:
            return False
        operands = [word for word in self.words[1:] if not word.startswith("-")]
        places = operands[1:]
        if not places:
            return not self.is_piped
        return any(PurePath(one).suffix in ("", PYTHON_SUFFIX) for one in places)


def _python(words: tuple[str, ...]) -> tuple[str, ...]:
    """The words that name a Python file.

    Args:
        words: The words.

    Returns:
        Those that end in `.py`.
    """
    return tuple(word for word in words if word.endswith(PYTHON_SUFFIX))


def invocations(command: str) -> tuple[Invocation, ...]:
    """Split a command line into the programs it runs.

    Args:
        command: The command line.

    Returns:
        Each program, in order; none when the quotes don't balance.
    """
    text = _HEREDOC.sub(r"\3", command).replace("\n", " ; ")
    lexer = shlex.shlex(text, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    try:
        tokens = list(lexer)
    except ValueError:
        return ()
    found: list[Invocation] = []
    words: list[str] = []
    writes: list[str] = []
    redirection = ""
    piped = False
    for token in [*tokens, ";"]:
        if token in _SEPARATORS:
            if words or writes:
                found.append(Invocation(tuple(words), tuple(writes), piped))
            words, writes, redirection = [], [], ""
            piped = token in _PIPES
        elif token in _REDIRECTIONS:
            redirection = token
        elif redirection:
            writes += [token] if redirection in _WRITES else []
            redirection = ""
        elif words or not _ASSIGNMENT.match(token):
            words.append(token)
    return tuple(found)
