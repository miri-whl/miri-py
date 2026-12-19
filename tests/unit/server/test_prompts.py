"""The prompts name only real tools and real report fields (M7)."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any, Final

import pytest

from miri_py.app.mcp import TOOLS
from miri_py.app.mcp.prompts import PROMPTS, render
from miri_py.app.mcp.resources import URI_LAST_SCORE, URI_METADATA

SCORE_RECORDING: Final[Path] = (
    Path(__file__).parents[2] / "fixtures" / "json_contract" / "score.json"
)
#: A name in backticks: a tool, or a field of the score report.
BACKTICKED: Final[re.Pattern[str]] = re.compile(r"`([a-z_]+)`")
WHEEL = "dist/sample_pkg-1.0.0-py3-none-any.whl"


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


def _rendered() -> Iterator[tuple[str, str]]:
    """Every prompt, with a wheel named and without one.

    Yields:
        The prompt's name and its text.
    """
    for prompt in PROMPTS:
        yield prompt.name, prompt.answer()
        yield prompt.name, prompt.answer(WHEEL)


@pytest.mark.unit
class TestNaming:
    """What a prompt tells an agent to call exists."""

    def test_every_name_is_a_tool_or_a_report_field(self) -> None:
        """A renamed tool or report field fails here, not in an agent's session."""
        recording = json.loads(SCORE_RECORDING.read_text())["output"]
        known = {spec.name for spec in TOOLS} | set(_keys(recording))
        for name, text in _rendered():
            unknown = set(BACKTICKED.findall(text)) - known
            assert not unknown, f"{name} names {sorted(unknown)}"

    def test_the_loop_is_named(self) -> None:
        """Both prompts score, read first_move, and plan before running."""
        for name, text in _rendered():
            for needed in ("`score`", "`first_move`", "`plan_generate`", "`build`"):
                assert needed in text, f"{name} lacks {needed}"

    def test_every_placeholder_is_filled(self) -> None:
        """No `{tool}` is left for the agent to puzzle over."""
        for name, text in _rendered():
            assert "{" not in text, name

    def test_a_tool_the_server_lacks_fails_to_render(self) -> None:
        """The table, not the prose, decides which tools exist."""
        with pytest.raises(KeyError):
            render("call {publish_to_pypi}", None)

    def test_the_resources_are_named_by_their_uris(self) -> None:
        """The prompt points at what the server really serves."""
        text = dict(_rendered())["make_agent_ready"]
        assert URI_LAST_SCORE in text
        assert URI_METADATA in text


@pytest.mark.unit
class TestTheWheel:
    """The wheel the person named, or how to find one."""

    def test_a_named_wheel_is_used(self) -> None:
        """The agent is not sent looking for one."""
        for prompt in PROMPTS:
            text = prompt.answer(WHEEL)
            assert WHEEL in text
            assert "dist/ for the newest" not in text

    def test_without_one_the_agent_finds_or_builds_it(self) -> None:
        """No wheel yet means a build, behind its plan."""
        for prompt in PROMPTS:
            text = prompt.answer()
            assert "dist/ for the newest" in text
            assert "`plan_build`" in text

    def test_braces_in_a_wheel_name_stay_as_they_are(self) -> None:
        """A name is text, never a template."""
        odd = "dist/{score}.whl"
        assert odd in PROMPTS[0].answer(odd)

    def test_names_are_unique(self) -> None:
        """A client asks for a prompt by name."""
        assert len({prompt.name for prompt in PROMPTS}) == len(PROMPTS)
