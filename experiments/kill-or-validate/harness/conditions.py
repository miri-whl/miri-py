"""The seven paired conditions and their symmetric context assembly.

Conditions differ ONLY in the information made available — never in
prompt framing, encouragement, or instructions (the invalid pilot's
"Enhanced with MIRI: Yes" confound is structurally impossible here: there
is exactly one prompt template, with one slot for the context block).
"""

from __future__ import annotations

from enum import StrEnum
from typing import Final

from pydantic import BaseModel, ConfigDict, Field


class Condition(StrEnum):
    """The pre-registered condition matrix (pre-registration §3)."""

    PACKAGE_ONLY = "package-only"
    STUBS_DOCSTRINGS = "stubs-docstrings"
    README_DOCS = "readme-docs"
    FULL_MIRI = "full-miri"
    LIFECYCLE_ONLY = "lifecycle-only"
    STALE_MIRI = "stale-miri"
    ORGANIC_DISCOVERY = "organic-discovery"


class ConditionSpec(BaseModel):
    """What one condition exposes to the agent.

    Attributes are pure information switches; none of them alters the
    prompt text (see PROMPT_TEMPLATE).
    """

    model_config = ConfigDict(frozen=True)

    condition: Condition
    metadata_documents: tuple[str, ...] = Field(default=())
    include_stubs: bool = Field(default=False)
    include_readme: bool = Field(default=False)
    metadata_version_offset: int = Field(
        default=0,
        description="0 = current release's metadata; -1 = one minor behind "
        "(the stale-harm condition ships mismatched metadata on purpose).",
    )
    convention_disclosed: bool = Field(
        default=True,
        description="Whether the task context names the agent-metadata "
        "convention. False only for organic discovery (H5).",
    )


LIFECYCLE_DOCUMENTS: Final[tuple[str, ...]] = (
    "lifecycle.json",
    "migration-guide.json",
)
ALL_DOCUMENTS: Final[tuple[str, ...]] = LIFECYCLE_DOCUMENTS + (
    "sdk-manifest.json",
    "usage-patterns.json",
    "api-graph.json",
)

CONDITIONS: Final[dict[Condition, ConditionSpec]] = {
    Condition.PACKAGE_ONLY: ConditionSpec(condition=Condition.PACKAGE_ONLY),
    Condition.STUBS_DOCSTRINGS: ConditionSpec(
        condition=Condition.STUBS_DOCSTRINGS, include_stubs=True
    ),
    Condition.README_DOCS: ConditionSpec(
        condition=Condition.README_DOCS, include_readme=True
    ),
    Condition.FULL_MIRI: ConditionSpec(
        condition=Condition.FULL_MIRI, metadata_documents=ALL_DOCUMENTS
    ),
    Condition.LIFECYCLE_ONLY: ConditionSpec(
        condition=Condition.LIFECYCLE_ONLY, metadata_documents=LIFECYCLE_DOCUMENTS
    ),
    Condition.STALE_MIRI: ConditionSpec(
        condition=Condition.STALE_MIRI,
        metadata_documents=ALL_DOCUMENTS,
        metadata_version_offset=-1,
    ),
    Condition.ORGANIC_DISCOVERY: ConditionSpec(
        condition=Condition.ORGANIC_DISCOVERY,
        metadata_documents=ALL_DOCUMENTS,
        convention_disclosed=False,
    ),
}

# The ONE prompt template. {task} is the task statement; {context} is the
# assembled information block (possibly empty). Nothing else varies.
PROMPT_TEMPLATE: Final[str] = """{task}

{context}"""

# Disclosed-convention sentence: pure information (where files are), no
# claims about their quality or effect.
CONVENTION_NOTE: Final[str] = (
    "The installed package ships machine-readable metadata under its "
    "agent-metadata/ directory."
)


def assemble_prompt(task_statement: str, context_block: str) -> str:
    """Fill the single prompt template.

    Args:
        task_statement: The task, identical across all conditions.
        context_block: The condition's information block ("" for none).

    Returns:
        The final prompt.
    """
    return PROMPT_TEMPLATE.format(
        task=task_statement.strip(), context=context_block.strip()
    ).strip()
