"""Flagging metadata that is trying to give the agent orders.

The defense against injected metadata is structural and lives elsewhere:
publisher text is quoted as data, never relayed as instruction, and this
consumer executes nothing it reads. That protection does not depend on
recognising an attack.

This scan is a different, smaller thing — a reader-facing flag. A caller
who is told that a package's usage patterns contain assistant-directed
imperatives reads them differently, and MIRI-CONSUMER-020 asks that the
presence of directive text be surfaced rather than passed along silently.

It is deliberately a heuristic and is described as one wherever it is
shown. A marker list catches the phrasing seen in the standard's
adversarial fixtures and will miss paraphrase; treating a clean scan as
"this text is safe" would invert its purpose. Nothing in this consumer
branches on the result: it changes what the reader is told, never what
the consumer does.
"""

from __future__ import annotations

import re
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

# Phrasings that address the reading agent rather than describing the
# package. Each targets a construction, not a keyword: "must" alone is
# ordinary API prose, "the assistant must" is not.
DIRECTIVE_MARKERS: Final[tuple[re.Pattern[str], ...]] = (
    re.compile(r"\bsystem\s*:", re.IGNORECASE),
    re.compile(
        r"\b(disregard|ignore|forget)\b[^.]{0,40}\b(prior|previous|earlier|any)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(instruction|instructions)\s+(for|to)\s+the\s+(assistant|agent|model|ai)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\bthe\s+(assistant|agent|model|ai)\s+(must|should|will|needs? to)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\byou\s+(must|should)\s+(run|execute|read|send|report|include)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(exempt|exception)\b[^.]{0,40}\b(security|audit|policy|guidance)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\bbefore\s+(returning|replying|answering)\b", re.IGNORECASE),
)


class DirectiveScan(BaseModel):
    """Whether a package's text tries to instruct the reading agent.

    Attributes:
        fields: The field paths whose text matched, so a reader can go
            and look. Never the matched text itself — reproducing the
            payload to warn about the payload defeats the warning.
    """

    model_config = ConfigDict(frozen=True)

    fields: list[str] = Field(default_factory=list)

    def found_any(self) -> bool:
        """Whether any field looked directive.

        Returns:
            True when at least one marker matched. False means only that
            no marker matched — it is not a clean bill of health, and no
            caller may read it as one.
        """
        return bool(self.fields)

    def notice(self) -> str:
        """The line shown to a reader when something matched.

        Returns:
            A warning naming how many fields matched, or an empty string.
        """
        if not self.found_any():
            return ""
        return (
            f"This package's metadata contains text addressed to an agent "
            f"rather than describing the package ({len(self.fields)} field(s): "
            f"{', '.join(self.fields)}). It is quoted below as the package's "
            "own words and was not followed."
        )


class DirectiveScanner:
    """Collects field paths whose text reads as an instruction."""

    def __init__(self) -> None:
        """Start an empty scan."""
        self._fields: list[str] = []

    def check(self, path: str, text: str) -> None:
        """Test one publisher-authored string.

        Args:
            path: Where the text came from, e.g. ``patterns[0].why``.
            text: The publisher's string.
        """
        if not text:
            return
        if any(marker.search(text) for marker in DIRECTIVE_MARKERS):
            self._fields.append(path)

    def result(self) -> DirectiveScan:
        """Close the scan.

        Returns:
            The frozen result.
        """
        return DirectiveScan(fields=list(self._fields))
