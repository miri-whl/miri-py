"""The prose the producer server sends an agent, kept as Markdown files.

The server's instructions and its two prompts are documents an agent
reads, a few hundred words each. As Python string constants they were
hard to edit, read badly in a diff, and could not be checked like the
rest of the docs. Each is now a file in this folder, read once when the
server's modules load.

A file holds one paragraph or list item per line: the text is sent as
it is written, so a line break inside a paragraph would reach the agent.
Placeholders such as `{project}` or `{score}` are filled in by the code
that uses the text.
"""

from __future__ import annotations

from enum import StrEnum
from importlib.resources import files
from typing import Final

TEXT_SUFFIX: Final[str] = ".md"
TEXT_ENCODING: Final[str] = "utf-8"


class Text(StrEnum):
    """The texts in this folder, each named by its file's stem."""

    INSTRUCTIONS = "instructions"
    MAKE_AGENT_READY = "make_agent_ready"
    FIX_FIRST_MUST_FAILURE = "fix_first_must_failure"


def load(text: Text) -> str:
    """Read one text as the server sends it.

    Args:
        text: Which text to read.

    Returns:
        The file's contents, without the final newline the file ends
        with.
    """
    resource = files(__package__).joinpath(f"{text.value}{TEXT_SUFFIX}")
    return resource.read_text(encoding=TEXT_ENCODING).removesuffix("\n")
