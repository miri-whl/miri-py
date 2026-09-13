"""Loading the artifact templates from files rather than from source.

Every document this package generates used to be built from string
literals: a 70-line module template, an import block assembled by
concatenation, and a README written as a 45-line f-string in the middle
of the method that wrote it. Changing any of them meant editing Python,
re-reading escaping rules, and hoping the tests noticed.

They are files under `miri_py/templates/` now. The code opens one, fills
in its placeholders, and writes it out.

Read through `importlib.resources`, not by walking up from `__file__`:
the templates ship inside the wheel, where there is no directory to walk
to. A path built from `__file__` works from a source checkout and fails
once installed — which is the harder failure to notice, because every
test runs from the checkout.
"""

from __future__ import annotations

from enum import StrEnum
from importlib import resources
from string import Template
from typing import Final

TEMPLATE_PACKAGE: Final[str] = "miri_py.templates"


class ArtifactTemplate(StrEnum):
    """Every template this package ships.

    An enum rather than loose filenames: a mistyped template name should
    fail at the call site, not at the open — and the closed set is what
    lets `verify_all_present` check the wheel actually carries them.
    """

    AGENT_README = "agent_readme.md.tmpl"
    DISCOVERY_MODULE = "discovery_module.py.tmpl"
    DISCOVERY_IMPORT_BLOCK = "discovery_import_block.py.tmpl"

    # The `miri init` scaffold. These were f-string bodies inside
    # `core/templates.py` — Python source written as Python strings, so
    # nothing highlighted, linted or type-checked the code being
    # generated, and every brace in it had to be escaped by hand.
    QUICKSTART = "quickstart.py.tmpl"
    EXAMPLES_INIT = "examples_init.py.tmpl"
    DISCOVERY_APIS = "discovery_apis.py.tmpl"
    PACKAGE_INIT = "package_init.py.tmpl"
    AUTHENTICATION = "authentication.py.tmpl"
    API_REFERENCE = "api_reference.md.tmpl"
    TROUBLESHOOTING = "troubleshooting.md.tmpl"

    # The two documents `miri init` writes into pyproject.toml. Same
    # reason as the scaffold above: TOML written as a Python string is
    # TOML nothing parses until a user runs the generated project.
    PYPROJECT_MIRI = "pyproject_miri.toml.tmpl"
    PYPROJECT_MINIMAL = "pyproject_minimal.toml.tmpl"

    def read(self) -> str:
        """This template's raw text.

        Returns:
            The file's contents, placeholders unsubstituted.

        Raises:
            FileNotFoundError: When the template is missing from the
                installed package — which means the wheel was built
                without its package data.
        """
        try:
            return (
                resources.files(TEMPLATE_PACKAGE).joinpath(str(self)).read_text("utf-8")
            )
        except (FileNotFoundError, ModuleNotFoundError) as error:
            raise FileNotFoundError(
                f"template {self} is missing from the installed package. "
                f"The wheel was built without {TEMPLATE_PACKAGE} data; check "
                f"the package-data configuration in pyproject.toml."
            ) from error

    def render(self, **values: str) -> str:
        """This template with its placeholders filled in.

        Uses `Template.substitute`, not `safe_substitute`: a placeholder
        with no value is a template and a caller that disagree, and
        writing `${name}` into a generated document is worse than
        failing here.

        Args:
            **values: One value per `${placeholder}` in the template.

        Returns:
            The rendered text.

        Raises:
            KeyError: When a placeholder has no value.
        """
        return Template(self.read()).substitute(**values)

    def placeholders(self) -> set[str]:
        """The names this template expects to be given.

        Returns:
            Every `${name}` appearing in the template.
        """
        pattern = Template.pattern
        return {
            match.group("named") or match.group("braced")
            for match in pattern.finditer(self.read())
            if match.group("named") or match.group("braced")
        }


def verify_all_present() -> list[ArtifactTemplate]:
    """Which templates are missing from the installed package.

    Returns:
        The templates that cannot be read. Empty when the package is
        installed correctly.
    """
    missing: list[ArtifactTemplate] = []
    for template in ArtifactTemplate:
        try:
            template.read()
        except FileNotFoundError:
            missing.append(template)
    return missing


def discovery_marker() -> str:
    """The line that marks an already-injected discovery import block.

    Derived from the block itself rather than kept as a second constant.
    The two were separate literals, so editing the block's first line
    would have left the marker matching nothing — and the injection is
    guarded by "is the marker already present", so the block would have
    been appended again on every run.

    Returns:
        The block's first non-empty line.
    """
    for line in ArtifactTemplate.DISCOVERY_IMPORT_BLOCK.read().splitlines():
        if line.strip():
            return line
    return ""
