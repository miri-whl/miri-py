"""`migration-guide.json` as a wheel ships it, read field by field.

The score engine reads the guide's deprecations (MIRI-PY-028 to 032, and
the previous release's for 030 and 034), its version pair (MIRI-PY-009)
and whether it reports anything at all. A deprecation that isn't an
object is left out, by index; it has no name to check.

The generator's `MigrationGuide` is a writer, and its defaults fill what
an author left out, so it isn't reused here.
"""

from __future__ import annotations

from typing import Final

from pydantic import Field, JsonValue, StrictFloat, StrictInt, StrictStr

from ..foreign import Foreign

#: The guide's deprecations, by their name in the document.
FIELD_DEPRECATIONS: Final[str] = "deprecations"


class ShippedDeprecation(Foreign):
    """One entry of the guide's `deprecations`.

    Attributes:
        deprecated: The interface, as the guide names it.
        replacement: What to use instead.
        removal_version: The release that removes it, as written.
    """

    deprecated: StrictStr | None = None
    replacement: StrictStr | None = None
    removal_version: StrictStr | None = None

    def name(self) -> str:
        """The interface the entry deprecates.

        Returns:
            Its name; empty when the entry gives none.
        """
        return self.deprecated or ""


class ShippedMigrationGuide(Foreign):
    """A `migration-guide.json`, as read out of a wheel.

    Attributes:
        from_version: The release, or release line, it migrates from.
        to_version: The release it migrates to.
        deprecations: The entries that read.
        breaking_changes: The breaking changes, as written.
        summary: The summary counts that are numbers, by name.
    """

    from_version: StrictStr | None = None
    to_version: StrictStr | None = None
    deprecations: tuple[ShippedDeprecation, ...] = ()
    breaking_changes: tuple[JsonValue, ...] = ()
    summary: dict[str, StrictInt | StrictFloat] = Field(default_factory=dict)

    def reports_nothing(self) -> bool:
        """Whether the guide describes no migration at all.

        An all-zeros guide validates against migration-guide-v1.json, so a
        document that says nothing passes presence and schema checks.

        Returns:
            True when both lists are empty and every summary count is zero.
            A deprecation that didn't read still counts as one listed.
        """
        listed = self.deprecations or self.dropped(FIELD_DEPRECATIONS)
        return not (listed or self.breaking_changes or any(self.summary.values()))
