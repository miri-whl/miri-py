"""CLI command and option constants."""

from enum import StrEnum
from pathlib import Path
from typing import Final

from .files import ProjectDirectory

#: The folder `init`'s richer templates add for the metadata.
AGENT_METADATA_DIR: Final[str] = "agent-metadata"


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

    def directories(self, package_dir: Path) -> list[Path]:
        """The folders this template lays down in a package, in creation order.

        Args:
            package_dir: The package root.

        Returns:
            The folders: the basic four, then the extras for a richer
            template.
        """
        examples = package_dir / ProjectDirectory.EXAMPLES
        templates = package_dir / ProjectDirectory.TEMPLATES
        folders = [
            examples,
            examples / "use_cases",
            package_dir / ProjectDirectory.DOCS,
            templates,
        ]
        if self.scaffolds_extras():
            folders.extend(
                [
                    package_dir / AGENT_METADATA_DIR,
                    examples / "tutorials",
                    templates / "projects",
                ]
            )
        return folders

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
