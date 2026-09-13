"""File and path constants for the MIRI linter."""

from typing import Final

from ...constants.files import DistInfoFile

# Standard Python Package Files
METADATA_FILENAME: Final[str] = DistInfoFile.METADATA.value
PKG_INFO_FILENAME: Final[str] = "PKG-INFO"
SETUP_PY_FILENAME: Final[str] = "setup.py"
PYPROJECT_TOML_FILENAME: Final[str] = "pyproject.toml"
