"""Where a finding says it came from, and where it points.from ...linter.layers import ValidationLayer


`_get_source` and `_get_reference` were two chains over one closed set:
the same four rule markers, the same six tool words and the same two
layer names, listed once in each. `_get_source` also returned None
against a declared `str` for any message whose marker did not match its
pattern, and `_get_reference` reached nesting depth 10 — the second
deepest function in the package.

Split out of `lint_cmd`, which the tables pushed further over the
700-line cap.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from ...linter.layers import ValidationLayer

# A finding that names a rule carries its id in brackets. The marker
# selects which pattern applies; the pattern extracts the id.
_MIRI_RULE: Final[re.Pattern[str]] = re.compile(r"\[MIRI-[A-Z]+-\d+\]")
_BRACKETED_RULE: Final[re.Pattern[str]] = re.compile(r"\[([A-Z]+-\d+)\]")
_PEP_RULE: Final[re.Pattern[str]] = re.compile(r"\[PEP(\d+)")
MIRI_MARKER: Final[str] = "[MIRI-"
FILE_MARKER: Final[str] = "[FILE-"
STRUCT_MARKER: Final[str] = "[STRUCT-"
PEP_MARKER: Final[str] = "[PEP"
BRACKETS: Final[str] = "[]"


@dataclass(frozen=True)
class ToolSource:
    """A tool that names itself in a finding message.

    The six of these were listed twice — once in `_get_source` mapping
    a word to a display name, once in `_get_reference` mapping the same
    word to a URL. Two chains over one vocabulary, so a tool could be
    renamed in one and not the other.

    Attributes:
        marker: The word to look for, matched against lowercased text.
        name: What the finding reports as its source.
        reference: Where the tool's documentation lives.
    """

    marker: str
    name: str
    reference: str


@dataclass(frozen=True)
class LayerSource:
    """A validation layer that reports under a name of its own.

    Attributes:
        name: What findings from this layer report as their source.
        reference: Where the layer's rules are documented.
    """

    name: str
    reference: str


TOOLS: Final[tuple[ToolSource, ...]] = (
    ToolSource("bandit", "bandit", "bandit.readthedocs.io"),
    ToolSource("safety", "safety", "pyup.io/safety"),
    ToolSource("mypy", "mypy", "mypy.readthedocs.io"),
    ToolSource("check-wheel", "check-wheel-contents", "peps.python.org/pep-0427"),
    ToolSource("twine", "twine check", "twine.readthedocs.io"),
    ToolSource("pyroma", "pyroma", "github.com/regebro/pyroma"),
    # `lint_cmd._get_tool_type` carried a third copy of this vocabulary
    # — nine markers where this table had six. These three were in that
    # list and not here, so a flake8, black or isort finding was graded
    # "Third-party" while `_get_source` found no tool for it and fell
    # through to the layer name, and `_get_reference` to the default.
    ToolSource("flake8", "flake8", "flake8.pycqa.org"),
    ToolSource("black", "black", "black.readthedocs.io"),
    ToolSource("isort", "isort", "pycqa.github.io/isort"),
)


class ToolFamily(StrEnum):
    """The family a finding's originating tool belongs to.

    These were three bare string literals returned from seven branches
    of one `if/elif` chain.
    """

    MIRI = "MIRI"
    STANDARD = "Standard"
    THIRD_PARTY = "Third-party"


# The layers that report a family of their own. Every other layer's
# findings are third-party, which is what the chain's `else` said.
#
# Keyed by `ValidationLayer` rather than by a display string. It was
# keyed on the terse name, so a caller holding a panel heading —
# "Standard WHL Compliance" rather than "Standard WHL" — matched nothing
# and had its finding attributed to Third-party. Only one caller exists
# and it passes the terse form, so the fault never fired; it was one
# call site away from firing, and the two spellings lived in different
# modules with nothing relating them.
LAYER_FAMILIES: Final[dict[ValidationLayer, ToolFamily]] = {
    ValidationLayer.STANDARD_WHL: ToolFamily.STANDARD,
    ValidationLayer.MIRI_COMPLIANCE: ToolFamily.MIRI,
}


def tool_family(message: str, layer_name: str) -> ToolFamily:
    """Which family a finding's originating tool belongs to.

    Args:
        message: The finding message text.
        layer_name: The validation layer that produced the finding.

    Returns:
        The family, deciding on the message first and falling back to
        the layer that raised the finding.
    """
    if any(marker in message for marker in RULE_MARKERS):
        return ToolFamily.MIRI
    if PEP_MARKER in message:
        return ToolFamily.STANDARD
    if _tool_in(message):
        return ToolFamily.THIRD_PARTY

    # Resolves either spelling, so a caller holding a panel heading and
    # one holding a table label get the same answer.
    layer = ValidationLayer.for_label(layer_name)
    if layer is None:
        return ToolFamily.THIRD_PARTY
    return LAYER_FAMILIES.get(layer, ToolFamily.THIRD_PARTY)


# The layers that cite a standard of their own. Keyed by layer for the
# same reason as LAYER_FAMILIES.
LAYERS: Final[dict[ValidationLayer, LayerSource]] = {
    ValidationLayer.STANDARD_WHL: LayerSource(
        "WHL Standard", "peps.python.org/pep-0427"
    ),
    ValidationLayer.CHANGELOG: LayerSource(
        "MIRI Changelog", "miri-standard.org/changelog"
    ),
}
# Where a finding points when it names a rule, a PEP, or nothing.
MIRI_RULES_REFERENCE: Final[str] = "miri-standard.org/rules"
PEP_INDEX_REFERENCE: Final[str] = "peps.python.org"
PEP_REFERENCE_PREFIX: Final[str] = "peps.python.org/pep-"
DEFAULT_REFERENCE: Final[str] = "miri-standard.org"
# PEP numbers are written to four digits: PEP 427 is pep-0427.
PEP_NUMBER_WIDTH: Final[int] = 4
# The markers that mean a finding names a MIRI rule.
RULE_MARKERS: Final[tuple[str, ...]] = (MIRI_MARKER, FILE_MARKER, STRUCT_MARKER)


def _layer_source(layer_name: str) -> LayerSource | None:
    """The standard a layer cites, if it cites one of its own.

    Args:
        layer_name: Either display name of the layer that raised the
            finding.

    Returns:
        Its source, or None when the layer cites nothing of its own and
        the finding's own text has to answer.
    """
    layer = ValidationLayer.for_label(layer_name)
    return None if layer is None else LAYERS.get(layer)


def _tool_in(message: str) -> ToolSource | None:
    """The tool a finding message names, if it names one.

    Args:
        message: The finding message text.

    Returns:
        The tool, or None when no tool names itself.
    """
    lowered = message.lower()
    for tool in TOOLS:
        if tool.marker in lowered:
            return tool
    return None


def _rule_id_in(message: str) -> str:
    """The rule id a finding message declares, if it declares one.

    Args:
        message: The finding message text.

    Returns:
        The rule id as it should be shown, or "" when the message
        carries no recognisable one.
    """
    if MIRI_MARKER in message:
        match = _MIRI_RULE.search(message)
        if match:
            return match.group(0).strip(BRACKETS)

    if FILE_MARKER in message or STRUCT_MARKER in message:
        match = _BRACKETED_RULE.search(message)
        if match:
            return f"MIRI {match.group(1)}"

    if PEP_MARKER in message:
        match = _PEP_RULE.search(message)
        if match:
            return f"PEP {match.group(1)}"

    return ""


def _get_source(message: str, layer_name: str) -> str:
    """Extract source tool/rule from message.

    The chain this replaces returned a rule id only from inside
    `if match:`, with nothing after it — so a message carrying a marker
    whose pattern did not match fell off the end and returned None,
    despite the declared `str`. `"[MIRI-x]"` and `"[PEP] no digits"`
    both did exactly that.

    Args:
        message: The finding message text.
        layer_name: The validation layer that produced the finding.

    Returns:
        The rule id, the tool name, or the layer's own name.
    """
    rule_id = _rule_id_in(message)
    if rule_id:
        return rule_id

    tool = _tool_in(message)
    if tool is not None:
        return tool.name

    source = _layer_source(layer_name)
    if source is not None:
        return source.name

    return layer_name


def _get_reference(message: str, layer_name: str) -> str:
    """Get reference URL for the issue.

    An eleven-arm if/elif chain at nesting depth 10, restating the
    marker, tool and layer vocabularies that `_get_source` matches on —
    a third copy of one closed set.

    Args:
        message: The finding message text.
        layer_name: The validation layer that produced the finding.

    Returns:
        A documentation URL for the finding's rule or tool.
    """
    if any(marker in message for marker in RULE_MARKERS):
        return MIRI_RULES_REFERENCE

    if PEP_MARKER in message:
        match = _PEP_RULE.search(message)
        if not match:
            return PEP_INDEX_REFERENCE
        return f"{PEP_REFERENCE_PREFIX}{match.group(1).zfill(PEP_NUMBER_WIDTH)}"

    tool = _tool_in(message)
    if tool is not None:
        return tool.reference

    source = _layer_source(layer_name)
    if source is not None:
        return source.reference

    return DEFAULT_REFERENCE
