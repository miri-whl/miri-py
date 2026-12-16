"""CLI command and option constants."""

from enum import StrEnum
from typing import Final


# Template Types
class InitTemplate(StrEnum):
    """The project templates `miri init` can scaffold.

    These were three `Final[str]` constants used by nothing, while
    `cli/init.py` spelled the values out as literals at five sites — and
    inconsistently, `("advanced", "sdk")` at two and
    `["advanced", "sdk"]` at a third. A constant nothing references does
    not prevent a misspelling; only the type does.

    The "richer than basic" grouping is a property of the templates, so
    it is stated here once rather than re-derived at each call site.
    """

    BASIC = "basic"
    ADVANCED = "advanced"
    SDK = "sdk"

    def scaffolds_extras(self) -> bool:
        """Whether this template lays down the advanced extras.

        Returns:
            True for every template richer than `BASIC`.
        """
        return self is not InitTemplate.BASIC

    @classmethod
    def of(cls, name: str) -> "InitTemplate":
        """The template a name selects, falling back to `BASIC`.

        `init` takes the name as a bare `str` from the CLI, so an
        unrecognised value has to resolve to something. It resolves to
        the least surprising template rather than raising, which is
        what the literal comparisons did implicitly.

        Args:
            name: The `--template` value.

        Returns:
            The matching template, or `BASIC`.
        """
        return next((t for t in cls if t.value == name), cls.BASIC)


# Environment opt-in for the --execute confirmation gate (non-interactive
# runs must consent explicitly; a stderr warning is not consent).
ENV_MIRI_EXECUTE: Final[str] = "MIRI_EXECUTE"
ENV_FLAG_ENABLED: Final[str] = "1"


# The release manifest `--describe` declares under update_check and
# `check-update` reads: this distribution's PyPI JSON document.
PYPI_JSON_URL: Final[str] = "https://pypi.org/pypi/miri-py/json"
