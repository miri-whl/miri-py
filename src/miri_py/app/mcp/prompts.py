"""The prompts the producer server offers, in one table (phase 0.12.0, M7).

A prompt is a ready-made request a person picks in their client, which
the client sends to the agent as the first message of a task. Both
prompts here walk the loop the tools exist for: score the wheel, read
`first_move`, plan the fix, show the plan, run it on the person's word,
and score again.

Every tool a prompt names is filled in from the tool table, by name: a
prompt that named a tool the server does not serve fails to render, and
the tests render every prompt. Nothing here imports the MCP SDK.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Final, TypeAlias

from pydantic import Field

from .resources import URI_LAST_SCORE, URI_METADATA
from .texts import Text, load
from .tools import TOOLS

__all__ = ["PROMPTS", "PromptSpec", "render"]

#: What a prompt's body returns: the message the client sends.
PromptAnswer: TypeAlias = Callable[..., str]

#: What a prompt's text may name: every tool, by its own name, and the
#: two resources it points at.
NAMES: Final[dict[str, str]] = {spec.name: f"`{spec.name}`" for spec in TOOLS} | {
    "last_report": URI_LAST_SCORE,
    "metadata": URI_METADATA,
}

Wheel = Annotated[
    str | None,
    Field(
        description="The wheel to work on, relative to the project folder; "
        "when omitted, the newest wheel in dist/, built first if there is none."
    ),
]

FIND_THE_WHEEL: Final[str] = (
    "Look in dist/ for the newest wheel. If there is none, call {plan_build}, "
    "show the person the plan, and call {build} with its token only when they "
    "agree; follow the run with {run_status} until it ends."
)
GIVEN_WHEEL: Final[str] = "Work on the wheel {wheel}."

#: The two prompts' texts, naming each tool as `{tool}` (`texts/*.md`).
MAKE_AGENT_READY: Final[str] = load(Text.MAKE_AGENT_READY)
FIX_FIRST_MUST_FAILURE: Final[str] = load(Text.FIX_FIRST_MUST_FAILURE)


@dataclass(frozen=True)
class PromptSpec:
    """One prompt: its name and title, and the function that writes it.

    Attributes:
        name: The prompt's name.
        title: A short human title.
        answer: The function that writes the message; its parameters
            are the prompt's arguments, and its docstring's summary is
            the prompt's description.
    """

    name: str
    title: str
    answer: PromptAnswer


def render(template: str, wheel: str | None) -> str:
    """A prompt's text, with the tools, the resources and the wheel filled in.

    Args:
        template: The prompt's text, naming each tool as `{tool}`.
        wheel: The wheel the person named, or None.

    Returns:
        The message.

    Raises:
        KeyError: When the text names a tool the server does not serve.
    """
    find = GIVEN_WHEEL if wheel else FIND_THE_WHEEL
    names = NAMES | {"wheel": wheel or ""}
    return template.format_map(names | {"find_the_wheel": find.format_map(names)})


def make_agent_ready(wheel: Wheel = None) -> str:
    """Score the wheel, then fix its MUST failures root cause by root cause.

    Args:
        wheel: The wheel, or None for the newest in dist/.

    Returns:
        The message.
    """
    return render(MAKE_AGENT_READY, wheel)


def fix_first_must_failure(wheel: Wheel = None) -> str:
    """Fix the first failing MUST check the score names, and stop.

    Args:
        wheel: The wheel, or None for the newest in dist/.

    Returns:
        The message.
    """
    return render(FIX_FIRST_MUST_FAILURE, wheel)


PROMPTS: tuple[PromptSpec, ...] = (
    PromptSpec(
        name="make_agent_ready",
        title="Make this wheel agent-ready",
        answer=make_agent_ready,
    ),
    PromptSpec(
        name="fix_first_must_failure",
        title="Fix the first MUST failure",
        answer=fix_first_must_failure,
    ),
)
