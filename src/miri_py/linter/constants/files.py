"""File and path constants for the MIRI linter."""

from typing import Final

from ...constants.files import DistInfoFile

# MIRI Standard Files
MIRI_MANIFEST_FILENAME: Final[str] = "sdk-manifest.json"
MIRI_PATTERNS_FILENAME: Final[str] = "usage-patterns.json"
MIRI_MIGRATION_FILENAME: Final[str] = "migration-guide.json"
MIRI_API_GRAPH_FILENAME: Final[str] = "api-graph.json"
MIRI_PROMPT_TEMPLATES_FILENAME: Final[str] = "prompt-templates.md"

# Standard Python Package Files
METADATA_FILENAME: Final[str] = DistInfoFile.METADATA.value
PKG_INFO_FILENAME: Final[str] = "PKG-INFO"
SETUP_PY_FILENAME: Final[str] = "setup.py"
SETUP_CFG_FILENAME: Final[str] = "setup.cfg"
PYPROJECT_TOML_FILENAME: Final[str] = "pyproject.toml"
REQUIREMENTS_TXT_FILENAME: Final[str] = "requirements.txt"
README_MD_FILENAME: Final[str] = "README.md"
README_RST_FILENAME: Final[str] = "README.rst"
LICENSE_FILENAME: Final[str] = "LICENSE"
MANIFEST_IN_FILENAME: Final[str] = "MANIFEST.in"

# Directory Names
DIR_DOCS: Final[str] = "docs"
DIR_METADATA: Final[str] = "metadata"
DIR_SRC: Final[str] = "src"
DIR_TESTS: Final[str] = "tests"
DIR_EXAMPLES: Final[str] = "examples"

# Wheel-specific Files and Directories
WHEEL_METADATA_DIR: Final[str] = DistInfoFile.METADATA.value
WHEEL_RECORD_FILENAME: Final[str] = DistInfoFile.RECORD.value
WHEEL_WHEEL_FILENAME: Final[str] = DistInfoFile.WHEEL.value
WHEEL_TOP_LEVEL_FILENAME: Final[str] = "top_level.txt"

# File Extensions
FILE_EXT_WHL: Final[str] = ".whl"
FILE_EXT_TAR_GZ: Final[str] = ".tar.gz"
FILE_EXT_ZIP: Final[str] = ".zip"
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
PATTERN_MARKDOWN_FILES: Final[str] = "**/*.md"
PATTERN_WHEEL_FILES: Final[str] = "**/*.whl"

# Encoding
DEFAULT_ENCODING: Final[str] = "utf-8"

# Archive Modes
ZIP_READ_MODE: Final[str] = "r"
ZIP_WRITE_MODE: Final[str] = "w"
