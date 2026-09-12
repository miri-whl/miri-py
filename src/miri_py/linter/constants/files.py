"""File and path constants for the MIRI linter."""

from typing import Final

from ...constants.files import DistInfoFile

# Standard Python Package Files
METADATA_FILENAME: Final[str] = DistInfoFile.METADATA.value
PKG_INFO_FILENAME: Final[str] = "PKG-INFO"
SETUP_PY_FILENAME: Final[str] = "setup.py"
PYPROJECT_TOML_FILENAME: Final[str] = "pyproject.toml"

# Directory Names
DIR_DOCS: Final[str] = "docs"
DIR_SRC: Final[str] = "src"
DIR_TESTS: Final[str] = "tests"
DIR_EXAMPLES: Final[str] = "examples"

WHEEL_RECORD_FILENAME: Final[str] = DistInfoFile.RECORD.value

FILE_EXT_JSON: Final[str] = ".json"
FILE_EXT_TOML: Final[str] = ".toml"
FILE_EXT_YAML: Final[str] = ".yaml"
FILE_EXT_YML: Final[str] = ".yml"
FILE_EXT_MD: Final[str] = ".md"
FILE_EXT_RST: Final[str] = ".rst"
FILE_EXT_TXT: Final[str] = ".txt"
FILE_EXT_PY: Final[str] = ".py"

# Search Patterns
PATTERN_PYTHON_FILES: Final[str] = "**/*.py"
PATTERN_JSON_FILES: Final[str] = "**/*.json"

# Encoding
DEFAULT_ENCODING: Final[str] = "utf-8"
