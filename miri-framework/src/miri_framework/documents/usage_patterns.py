"""`usage-patterns.json` as a wheel ships it, read pattern by pattern.

The score engine reads this document in one place: the substance table's
usage-patterns row, which counts the patterns written and how many of
them name a symbol of the package's surface. A pattern that isn't an
object is left out of `patterns` by index (`Foreign`) and still counts as
written. Whether a pattern names a symbol is judged on its JSON text as
written, so a pattern left out is judged on its value too: a bare string
can name a class as well as an object can.

The generator's `UsagePatternsDocument` is a writer, and its defaults
fill what an author left out, so it isn't reused here.
"""

from __future__ import annotations

import json
import re
from typing import Final

from pydantic import Field, StrictStr

from ..foreign import Foreign
from ..json_types import JsonValue

#: The patterns, by their name in the document.
FIELD_PATTERNS: Final[str] = "patterns"
#: A word that could be a Python name, as the surface join reads one.
IDENTIFIER: Final[re.Pattern[str]] = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def _words(value: JsonValue) -> frozenset[str]:
    """The words in a value's JSON text that could be Python names.

    Args:
        value: The value as written.

    Returns:
        Every identifier-shaped word, keys and strings alike.
    """
    return frozenset(IDENTIFIER.findall(json.dumps(value)))


class ShippedPattern(Foreign):
    """One entry of the document's `patterns`.

    Attributes:
        identifier: The pattern's id, as `id` in the document.
        name: What the pattern is called.
        description: What it demonstrates.
        complexity: Its difficulty level, as written; the schema's enum
            is not enforced here, so a check can report a value outside it.
        category: The category it belongs to.
        code: Its runnable example.
    """

    identifier: StrictStr = Field(default="", alias="id")
    name: StrictStr = ""
    description: StrictStr = ""
    complexity: StrictStr = ""
    category: StrictStr = ""
    code: StrictStr = ""

    def words(self) -> frozenset[str]:
        """The words anywhere in the pattern that could be Python names.

        Returns:
            The identifier-shaped words of the pattern as written, every
            field included, read or not.
        """
        return _words(self.as_written())


class ShippedUsagePatterns(Foreign):
    """A `usage-patterns.json`, as read out of a wheel.

    Attributes:
        patterns: The patterns that read, in the document's order.
    """

    patterns: tuple[ShippedPattern, ...] = ()

    def written_count(self) -> int:
        """How many patterns the document lists, read or not.

        Returns:
            The patterns that read plus the ones left out; 0 when
            `patterns` is absent or isn't a list.
        """
        return len(self.patterns) + len(self.dropped(FIELD_PATTERNS))

    def naming(self, names: frozenset[str]) -> int:
        """How many written patterns name at least one of the given names.

        Args:
            names: The symbols to look for, such as a package's surface.

        Returns:
            The patterns whose text holds one of the names as a word. A
            pattern left out is judged on its value as written.
        """
        written = [pattern.words() for pattern in self.patterns]
        written.extend(_words(item.value) for item in self.dropped(FIELD_PATTERNS))
        return sum(1 for words in written if names & words)
