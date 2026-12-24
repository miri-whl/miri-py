"""`AGENT_EXAMPLES.json` as a wheel ships it, read entry by entry.

The examples index sits in the wheel's dist-info and lists the example
files the package ships, each with the imports it needs beyond the
package's own dependencies. Three readers in the score engine walked it,
each with its own idea of an entry: MIRI-PY-016's coherence rung, the
dependency clause of MIRI-PY-015, and the substance table's pointer
row. This model is the one idea they share.

The schema (`agent-examples-v1`) asks for objects carrying both `file`
and `path`. Publishers in the field also write `filename`, or the path
as a bare string; both read, the string as a `path`. An entry that is
neither an object nor a string is left out by index (`Foreign`), and
still counts as written.

The build feature writes this document from its own model
(`ExamplesIndex`), which has one entry shape and isn't reused here.
"""

from __future__ import annotations

from typing import Final

from pydantic import StrictStr, field_validator

from ..foreign import Foreign
from ..json_types import JsonValue

#: The entries, by their name in the document.
FIELD_EXAMPLES: Final[str] = "examples"
#: The key a bare-string entry reads under.
FIELD_PATH: Final[str] = "path"
#: What separates the directories of an archive path.
PATH_SEPARATOR: Final[str] = "/"


class ShippedExample(Foreign):
    """One entry of the index.

    Attributes:
        file: The file's name, as the schema has it.
        path: Its archive path, relative to the package.
        filename: The name, as some publishers write it.
        dependencies: Import names it needs that no `Requires-Dist`
            line provides by the same name.
    """

    file: StrictStr = ""
    path: StrictStr = ""
    filename: StrictStr = ""
    dependencies: tuple[StrictStr, ...] = ()

    def pointer(self) -> str:
        """Where the entry says the file is.

        Returns:
            The first of `path`, `file` and `filename` that isn't empty,
            as written; "" when it gives none.
        """
        return self.path or self.file or self.filename

    def basename(self) -> str:
        """The name of the file the entry lists.

        Returns:
            The first of `file`, `path` and `filename` that isn't empty,
            without its directories; "" when it gives none.
        """
        named = self.file or self.path or self.filename
        return named.rsplit(PATH_SEPARATOR, 1)[-1]


class ShippedExampleIndex(Foreign):
    """An `AGENT_EXAMPLES.json`, as read out of a wheel's dist-info.

    Attributes:
        examples: The entries that read, in the document's order.
    """

    examples: tuple[ShippedExample, ...] = ()

    @field_validator(FIELD_EXAMPLES, mode="before")
    @classmethod
    def _bare_paths(cls, value: JsonValue) -> JsonValue:
        """Read a bare-string entry as an entry giving only its `path`.

        Args:
            value: `examples` as written.

        Returns:
            The list with each string entry made an object, or the value
            unchanged when it isn't a list.
        """
        if not isinstance(value, list):
            return value
        return [{FIELD_PATH: item} if isinstance(item, str) else item for item in value]

    def lists_examples(self) -> bool:
        """Whether `examples` is there and is a list.

        Returns:
            False when it is absent, or written as something else.
        """
        return self.gave(FIELD_EXAMPLES) and not self.misread(FIELD_EXAMPLES)

    def written_count(self) -> int:
        """How many entries the document lists, read or not.

        Returns:
            The entries that read plus the ones left out.
        """
        return len(self.examples) + len(self.dropped(FIELD_EXAMPLES))

    def basenames(self) -> list[str]:
        """The file names the entries list.

        Returns:
            Each entry's basename, skipping entries that name no file.
        """
        return [name for entry in self.examples if (name := entry.basename())]

    def pointers(self) -> list[str]:
        """Where the entries say their files are.

        Returns:
            Each entry's pointer, skipping entries that give none.
        """
        return [pointer for entry in self.examples if (pointer := entry.pointer())]

    def dependencies(self) -> dict[str, frozenset[str]]:
        """What each listed file says it needs.

        Returns:
            Basename to the import names its entry declares; an entry
            that names no file is skipped.
        """
        return {
            name: frozenset(entry.dependencies)
            for entry in self.examples
            if (name := entry.basename())
        }
