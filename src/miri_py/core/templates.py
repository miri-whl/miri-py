"""Project templates for MIRI Standard initialization.

Every template here was an f-string body inside this module — Python
source written as Python strings, so nothing highlighted, linted or
type-checked the code being generated, and each brace in it had to be
escaped by hand. They are files under `miri_py/templates/` now, loaded
through `ArtifactTemplate`, which is the mechanism this package already
used for the three artifacts it generates at build time.

What remains here is the naming: a scaffold refers to its package in
four forms, and deriving them once is what keeps them consistent.
"""

from typing import Final

from .generation.templates import ArtifactTemplate
from .package_layout import find_metadata_directory

# The forms a scaffold refers to its package by. `my_pkg` appears as
# itself, as `my-pkg` in a pip command, as `My Pkg` in a heading, and as
# `MY_PKG_API_KEY` in an environment variable. Derived in one place
# because a template that spells one of them differently is a scaffold
# that tells a reader two names for one package.
PACKAGE_NAME_KEY: Final[str] = "package_name"
PACKAGE_SLUG_KEY: Final[str] = "package_slug"
PACKAGE_TITLE_KEY: Final[str] = "package_title"
PACKAGE_ENV_KEY: Final[str] = "package_env"


def _name_forms(package_name: str) -> dict[str, str]:
    """Every spelling a scaffold needs of one package name.

    Args:
        package_name: The package being scaffolded.

    Returns:
        One entry per placeholder the scaffold templates declare.
    """
    return {
        PACKAGE_NAME_KEY: package_name,
        PACKAGE_SLUG_KEY: package_name.replace("_", "-"),
        PACKAGE_TITLE_KEY: package_name.replace("_", " ").title(),
        PACKAGE_ENV_KEY: package_name.upper(),
    }


# Both definitions this module carried are now one function in
# `package_layout`, beside the other questions asked of a project
# directory. Re-exported under the private name because
# `tests/unit/core/test_metadata_directory_detection.py` imports it
# from here.
_find_metadata_directory = find_metadata_directory


class ProjectTemplates:
    """Templates for MIRI Standard project initialization."""

    def __init__(self) -> None:
        """Initialize project templates."""
        pass

    def get_quickstart_template(self, package_name: str) -> str:
        """The quickstart.py this package scaffolds.

        Args:
            package_name: Name of the package being scaffolded.

        Returns:
            The rendered template.
        """
        return ArtifactTemplate.QUICKSTART.render(**_name_forms(package_name))

    def get_examples_init_template(self, package_name: str) -> str:
        """The examples/__init__.py this package scaffolds.

        Args:
            package_name: Name of the package being scaffolded.

        Returns:
            The rendered template.
        """
        return ArtifactTemplate.EXAMPLES_INIT.render(**_name_forms(package_name))

    def get_discovery_apis_template(self, package_name: str) -> str:
        """The discovery API module this package scaffolds.

        Args:
            package_name: Name of the package being scaffolded.

        Returns:
            The rendered template.
        """
        return ArtifactTemplate.DISCOVERY_APIS.render(**_name_forms(package_name))

    def get_package_init_template(self, package_name: str) -> str:
        """The the package __init__.py this package scaffolds.

        Args:
            package_name: Name of the package being scaffolded.

        Returns:
            The rendered template.
        """
        return ArtifactTemplate.PACKAGE_INIT.render(**_name_forms(package_name))

    def get_authentication_template(self, package_name: str) -> str:
        """The the authentication example this package scaffolds.

        Args:
            package_name: Name of the package being scaffolded.

        Returns:
            The rendered template.
        """
        return ArtifactTemplate.AUTHENTICATION.render(**_name_forms(package_name))

    def get_api_reference_template(self, package_name: str) -> str:
        """The docs/api_reference.md this package scaffolds.

        Args:
            package_name: Name of the package being scaffolded.

        Returns:
            The rendered template.
        """
        return ArtifactTemplate.API_REFERENCE.render(**_name_forms(package_name))

    def get_troubleshooting_template(self, package_name: str) -> str:
        """The docs/troubleshooting.md this package scaffolds.

        MIRI-PY-037 requires it alongside the API reference.

        Args:
            package_name: Name of the package being scaffolded.

        Returns:
            The rendered template.
        """
        return ArtifactTemplate.TROUBLESHOOTING.render(**_name_forms(package_name))

    def get_pyproject_miri_section(self) -> str:
        """The `[tool.miri]` block `miri init` appends to pyproject.toml.

        Takes no name forms: the block is the same for every project.

        Returns:
            The block, leading blank line included so it appends cleanly.
        """
        return ArtifactTemplate.PYPROJECT_MIRI.read()

    def get_pyproject_template(self, package_name: str) -> str:
        """A whole minimal pyproject.toml, MIRI section included.

        Args:
            package_name: Name of the package being scaffolded.

        Returns:
            The rendered template. No trailing newline: the MIRI block it
            ends with has none either, so appending to an existing file
            and writing a fresh one produce the same last line.
        """
        return ArtifactTemplate.PYPROJECT_MINIMAL.render(
            **_name_forms(package_name),
            miri_config=self.get_pyproject_miri_section(),
        )
