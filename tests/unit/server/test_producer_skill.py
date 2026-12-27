"""The producer skill names only what the server really has (phase 0.12.0, K1).

A skill is read by an agent that cannot check it: a tool renamed in the
table and not in the skill sends the agent to call something that is not
there. So every name the skill puts in backticks is checked against the
code that defines it: tool names and their arguments from the tool
table, prompt names and resource URIs from theirs, field names from the
score report, the plan documents and the run status, and error codes from
the framework's closed set. The other way round, every tool in the table
is named, so a new tool cannot ship without the skill saying when to use it.
"""

from __future__ import annotations

import inspect
import json
import re
from collections.abc import Iterator
from enum import Enum
from pathlib import Path
from typing import Any, Final

import pytest

from miri_framework.cli.output import ErrorCode
from miri_py.app.mcp import TOOLS
from miri_py.app.mcp.clientconfig import SERVER_NAME
from miri_py.app.mcp.prompts import PROMPTS
from miri_py.app.mcp.resources import RESOURCES
from miri_py.core.mcp.background import RunState, RunStatus
from miri_py.core.mcp.confirm import Confirmation
from miri_py.core.mcp.origin import Author

REPO: Final[Path] = Path(__file__).resolve().parents[3]
SKILL: Final[Path] = REPO / "plugins" / "miri" / "skills" / "miri-producer" / "SKILL.md"
RECORDINGS: Final[Path] = REPO / "tests" / "fixtures" / "json_contract"
#: The documents whose fields the skill may name.
DOCUMENTS: Final[tuple[str, ...]] = (
    "score",
    "init--dry-run",
    "generate--dry-run",
    "build--dry-run",
    "analyze-code--dry-run",
)
#: A name in backticks: lower case is a tool, an argument or a field;
#: upper case is an error code; a `miri://` URI is a resource.
LOWER: Final[re.Pattern[str]] = re.compile(r"`([a-z][a-z_]*)`")
UPPER: Final[re.Pattern[str]] = re.compile(r"`([A-Z][A-Z_]+)`")
URI: Final[re.Pattern[str]] = re.compile(r"`(miri://[^`]+)`")
FRONT_MATTER: Final[re.Pattern[str]] = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)


def _keys(value: Any) -> Iterator[str]:
    """Every key anywhere in a JSON document.

    Args:
        value: The document, or a part of it.

    Yields:
        Each key, at every depth.
    """
    if isinstance(value, dict):
        for key, inner in value.items():
            yield key
            yield from _keys(inner)
    elif isinstance(value, list):
        for inner in value:
            yield from _keys(inner)


def _values(enum: type[Enum]) -> set[str]:
    """An enum's values, as the documents spell them.

    Args:
        enum: The enum.

    Returns:
        Its values.
    """
    return {str(member.value) for member in enum}


def _known() -> set[str]:
    """Every lower-case name the skill may put in backticks.

    Returns:
        Tools, their arguments, prompts, the fields of the documents
        the tools return, and the authors a block's origin marker names.
    """
    known = {spec.name for spec in TOOLS} | {prompt.name for prompt in PROMPTS}
    for spec in TOOLS:
        _, *arguments = inspect.signature(spec.answer).parameters
        known |= set(arguments)
    for name in DOCUMENTS:
        recorded = json.loads((RECORDINGS / f"{name}.json").read_text())
        known |= set(_keys(recorded["output"]))
    known |= set(RunStatus.model_fields) | _values(RunState)
    known |= set(Confirmation.model_fields)
    known |= _values(Author)
    return known


@pytest.fixture(scope="module")
def skill() -> str:
    """The skill's text.

    Returns:
        SKILL.md, as written.
    """
    return SKILL.read_text(encoding="utf-8")


@pytest.mark.unit
class TestTheSkillIsCurrent:
    """What it names exists, and what exists is named."""

    def test_every_name_is_defined_in_the_code(self, skill: str) -> None:
        """A renamed tool, argument or field fails here first."""
        unknown = set(LOWER.findall(skill)) - _known()
        assert not unknown, f"the skill names {sorted(unknown)}, which nothing defines"

    def test_every_error_code_is_in_the_closed_set(self, skill: str) -> None:
        """An agent branches on the code; a wrong one is never matched."""
        named = set(UPPER.findall(skill))
        assert named, "the skill names no error code"
        assert named <= {code.value for code in ErrorCode}

    def test_every_uri_is_served(self, skill: str) -> None:
        """A resource the agent is told to read exists."""
        assert set(URI.findall(skill)) <= {spec.uri for spec in RESOURCES}

    def test_every_tool_is_named(self, skill: str) -> None:
        """A tool added to the table needs a line saying when to use it."""
        missing = {spec.name for spec in TOOLS} - set(LOWER.findall(skill))
        assert not missing, f"the skill never names {sorted(missing)}"

    def test_every_prompt_is_named(self, skill: str) -> None:
        """The person can start the loop from either."""
        assert {prompt.name for prompt in PROMPTS} <= set(LOWER.findall(skill))


@pytest.mark.unit
class TestTheFrontMatter:
    """What decides when the skill loads."""

    def test_the_name_is_the_folder(self, skill: str) -> None:
        """Claude Code lists a skill by its folder; the two agree."""
        front = FRONT_MATTER.match(skill)
        assert front is not None
        assert f"name: {SKILL.parent.name}" in front.group(1).splitlines()

    def test_the_description_names_the_server(self, skill: str) -> None:
        """An agent with the tools loaded matches it to them."""
        front = FRONT_MATTER.match(skill)
        assert front is not None
        description = next(
            line
            for line in front.group(1).splitlines()
            if line.startswith("description:")
        )
        assert SERVER_NAME in description
