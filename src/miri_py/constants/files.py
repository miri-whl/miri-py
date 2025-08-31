"""File paths, extensions, and patterns."""

from typing import Final, List
from pathlib import Path

# File Extensions
FILE_EXT_PY: Final[str] = ".py"
FILE_EXT_JSON: Final[str] = ".json"
FILE_EXT_YAML: Final[str] = ".yaml"
FILE_EXT_YML: Final[str] = ".yml"
FILE_EXT_TOML: Final[str] = ".toml"
FILE_EXT_MD: Final[str] = ".md"
FILE_EXT_TXT: Final[str] = ".txt"
FILE_EXT_RST: Final[str] = ".rst"

# Directory Names
DIR_SRC: Final[str] = "src"
DIR_TESTS: Final[str] = "tests"
DIR_DOCS: Final[str] = "docs"
DIR_EXAMPLES: Final[str] = "examples"
DIR_SCHEMAS: Final[str] = "schemas"
DIR_TEMPLATES: Final[str] = "templates"
DIR_SCRIPTS: Final[str] = "scripts"
DIR_BUILD: Final[str] = "build"
DIR_DIST: Final[str] = "dist"
DIR_VENV: Final[str] = ".venv"
DIR_GIT: Final[str] = ".git"
DIR_PYTEST_CACHE: Final[str] = ".pytest_cache"
DIR_MYPY_CACHE: Final[str] = ".mypy_cache"
DIR_PYCACHE: Final[str] = "__pycache__"

# Standard Files
FILE_PYPROJECT_TOML: Final[str] = "pyproject.toml"
FILE_SETUP_PY: Final[str] = "setup.py"
FILE_SETUP_CFG: Final[str] = "setup.cfg"
FILE_REQUIREMENTS_TXT: Final[str] = "requirements.txt"
FILE_README_MD: Final[str] = "README.md"
FILE_README_RST: Final[str] = "README.rst"
FILE_LICENSE: Final[str] = "LICENSE"
FILE_CHANGELOG_MD: Final[str] = "CHANGELOG.md"
FILE_GITIGNORE: Final[str] = ".gitignore"
FILE_GITATTRIBUTES: Final[str] = ".gitattributes"
FILE_EDITORCONFIG: Final[str] = ".editorconfig"
FILE_PRE_COMMIT_CONFIG: Final[str] = ".pre-commit-config.yaml"
FILE_MAKEFILE: Final[str] = "Makefile"
FILE_DOCKERFILE: Final[str] = "Dockerfile"
FILE_INIT_PY: Final[str] = "__init__.py"

# Path Patterns
PATTERN_PYTHON_FILES: Final[str] = "**/*.py"
PATTERN_JSON_FILES: Final[str] = "**/*.json"
PATTERN_YAML_FILES: Final[str] = "**/*.{yaml,yml}"
PATTERN_TEST_FILES: Final[str] = "**/test_*.py"
PATTERN_INIT_FILES: Final[str] = "**/__init__.py"
PATTERN_EXAMPLE_FILES: Final[str] = "**/example*.py"
PATTERN_SCRIPT_FILES: Final[str] = "**/scripts/*.py"

# Default Paths
DEFAULT_SRC_PATH: Final[Path] = Path(DIR_SRC)
DEFAULT_TESTS_PATH: Final[Path] = Path(DIR_TESTS)
DEFAULT_DOCS_PATH: Final[Path] = Path(DIR_DOCS)
DEFAULT_EXAMPLES_PATH: Final[Path] = Path(DIR_EXAMPLES)
DEFAULT_SCHEMAS_PATH: Final[Path] = Path(DIR_SCHEMAS)
DEFAULT_BUILD_PATH: Final[Path] = Path(DIR_BUILD)
DEFAULT_DIST_PATH: Final[Path] = Path(DIR_DIST)

# Skip Patterns (for file processing)
SKIP_DIRECTORIES: Final[List[str]] = [
    DIR_VENV,
    DIR_GIT,
    DIR_PYTEST_CACHE,
    DIR_MYPY_CACHE,
    DIR_PYCACHE,
    DIR_BUILD,
    DIR_DIST,
    ".tox",
    ".coverage",
    "node_modules",
]

SKIP_FILE_PATTERNS: Final[List[str]] = [
    "*.pyc",
    "*.pyo",
    "*.pyd",
    "*.so",
    "*.egg",
    "*.egg-info",
    ".DS_Store",
    "Thumbs.db",
    "*.tmp",
    "*.temp",
]

# Configuration Files
CONFIG_FILES: Final[List[str]] = [
    FILE_PYPROJECT_TOML,
    FILE_SETUP_PY,
    FILE_SETUP_CFG,
    ".flake8",
    "tox.ini",
    "pytest.ini",
    "mypy.ini",
]
