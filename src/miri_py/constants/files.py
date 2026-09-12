"""File paths, extensions, and patterns."""

from enum import StrEnum
from pathlib import Path
from typing import Final

# File Extensions
FILE_EXT_PY: Final[str] = ".py"
FILE_EXT_JSON: Final[str] = ".json"
FILE_EXT_YAML: Final[str] = ".yaml"
FILE_EXT_YML: Final[str] = ".yml"
FILE_EXT_TOML: Final[str] = ".toml"
FILE_EXT_MD: Final[str] = ".md"
FILE_EXT_TXT: Final[str] = ".txt"
FILE_EXT_RST: Final[str] = ".rst"

# A directory suffix, not a name: `<dist>.egg-info` varies with the
# distribution, so it is matched rather than compared.
EGG_INFO_SUFFIX: Final[str] = ".egg-info"


class DistInfoFile(StrEnum):
    """The files PEP 427 requires inside a wheel's `.dist-info/`.

    A closed vocabulary fixed by the spec — these three names and no
    others — and it was declared five times: `FILE_METADATA` and its two
    siblings in `linter/checks/constants.py`, `WHEEL_RECORD_FILENAME`
    and its siblings in `linter/constants/files.py`, again in
    `wheel_discovery.py`, again in `wheel_enhancer.py`, and once as a
    bare `["METADATA", "WHEEL"]` list inside a validator.

    Five declarations of three names is five chances to misspell one,
    and a misspelt filename does not raise: the member is simply not
    found and the check reports a missing file that is present.

    `StrEnum` members are strings, so they drop into `dist_info / member`
    and into archive-name comparisons with no conversion.
    """

    METADATA = "METADATA"
    WHEEL = "WHEEL"
    RECORD = "RECORD"

    @classmethod
    def required(cls) -> tuple["DistInfoFile", ...]:
        """The members a conforming wheel must carry.

        Returns:
            METADATA and WHEEL. RECORD is required by PEP 427 too, but
            MIRI-PY-001 checks its *contents* against the archive rather
            than only its presence, so it is verified separately.
        """
        return (cls.METADATA, cls.WHEEL)


class ProjectDirectory(StrEnum):
    """Directory names a Python project lays out by convention.

    These were `Final[str]` constants, and eight of the eleven had zero
    uses anywhere in the package while the literals they name were
    hand-written across `generator.py`, `validator.py`, `type_analyzer.py`
    and `package_layout.py`. That is the failure mode of the middle
    stage: a constant can be bypassed invisibly, because nothing links
    the literal to the declaration. An enum gives the type checker and
    grep one anchor.

    `StrEnum` members are strings, so they drop into `path / member` and
    comparisons with no conversion.

    The classification methods below exist so the grouping is stated
    once. A set of directory names spelled at a call site will eventually
    be spelled differently at another call site — which is exactly what
    happened here: the non-package set was written in `package_layout.py`
    and again, with different members, in `type_analyzer.py`.
    """

    SRC = "src"
    TESTS = "tests"
    DOCS = "docs"
    EXAMPLES = "examples"
    SCHEMAS = "schemas"
    TEMPLATES = "templates"
    SCRIPTS = "scripts"
    BUILD = "build"
    DIST = "dist"
    VENV = ".venv"
    GIT = ".git"
    PYTEST_CACHE = ".pytest_cache"
    MYPY_CACHE = ".mypy_cache"
    PYCACHE = "__pycache__"
    TOX = ".tox"
    EGGS = ".eggs"

    @classmethod
    def scaffolded_as_packages(cls) -> frozenset["ProjectDirectory"]:
        """The scaffold directories that get an `__init__.py`.

        `cli/init.py` asked this twice — once as a tuple and once as a
        list — with the three names written out both times, on lines
        adjacent to `ProjectDirectory.EXAMPLES` and `.DOCS` used
        properly. That is the drift this enum's docstring already warns
        about, reproduced against the enum itself.

        Returns:
            The directories `miri init` makes importable.
        """
        return frozenset({cls.EXAMPLES, cls.DOCS, cls.TEMPLATES})

    def scaffolded_as_package(self) -> bool:
        """Whether `miri init` gives this directory an `__init__.py`.

        Returns:
            True for the importable scaffold directories.
        """
        return self in self.scaffolded_as_packages()

    @classmethod
    def named(cls, name: str) -> "ProjectDirectory | None":
        """The member a directory name belongs to, if any.

        Args:
            name: A directory's basename.

        Returns:
            The member, or None when no member claims that name.
        """
        return next((member for member in cls if member.value == name), None)

    @property
    def is_build_output(self) -> bool:
        """Whether a build produced this directory.

        Returns:
            True for the directories a build writes, which are evidence
            the project has been built and never part of its source.
        """
        return self in _BUILD_OUTPUT

    @property
    def is_never_a_package(self) -> bool:
        """Whether this directory can be ruled out as the package.

        Returns:
            True for directories that sit beside a package in a flat
            layout and are never the package themselves. `SRC` is absent
            deliberately — it is handled before this is consulted,
            because an existing `src/` is authoritative.
        """
        return self in _NEVER_A_PACKAGE

    @property
    def holds_no_source(self) -> bool:
        """Whether this directory is worth skipping when scanning source.

        Broader than `is_never_a_package`: a tool cache holds no source
        AND is not a package, while `docs/` is not a package but is not
        skipped by every scanner. Two groupings, stated once each, rather
        than a set literal per scanner.

        Returns:
            True for build output, VCS and tool caches.
        """
        return self in _NO_SOURCE

    @classmethod
    def names_holding_no_source(cls) -> frozenset[str]:
        """The names a source scan should skip.

        Returns:
            The names, as plain strings.
        """
        return frozenset(member.value for member in _NO_SOURCE)

    @classmethod
    def names_never_a_package(cls) -> frozenset[str]:
        """The non-package directory names, as plain strings.

        Returns:
            The names, for membership tests against arbitrary text.
        """
        return frozenset(member.value for member in _NEVER_A_PACKAGE)


_BUILD_OUTPUT: Final[frozenset[ProjectDirectory]] = frozenset(
    {ProjectDirectory.BUILD, ProjectDirectory.DIST}
)

_NO_SOURCE: Final[frozenset[ProjectDirectory]] = frozenset(
    {
        ProjectDirectory.PYCACHE,
        ProjectDirectory.GIT,
        ProjectDirectory.TOX,
        ProjectDirectory.PYTEST_CACHE,
        ProjectDirectory.MYPY_CACHE,
        ProjectDirectory.BUILD,
        ProjectDirectory.DIST,
        ProjectDirectory.EGGS,
        ProjectDirectory.VENV,
    }
)

_NEVER_A_PACKAGE: Final[frozenset[ProjectDirectory]] = frozenset(
    {
        ProjectDirectory.TESTS,
        ProjectDirectory.DOCS,
        ProjectDirectory.EXAMPLES,
        ProjectDirectory.SCRIPTS,
        ProjectDirectory.BUILD,
        ProjectDirectory.DIST,
    }
)

# Kept so existing imports keep working. New code uses the enum: these
# are the spellings that went unused while their literals spread.
DIR_SRC: Final[str] = ProjectDirectory.SRC
DIR_TESTS: Final[str] = ProjectDirectory.TESTS
DIR_DOCS: Final[str] = ProjectDirectory.DOCS
DIR_EXAMPLES: Final[str] = ProjectDirectory.EXAMPLES
DIR_SCHEMAS: Final[str] = ProjectDirectory.SCHEMAS
DIR_TEMPLATES: Final[str] = ProjectDirectory.TEMPLATES
DIR_SCRIPTS: Final[str] = ProjectDirectory.SCRIPTS
DIR_BUILD: Final[str] = ProjectDirectory.BUILD
DIR_DIST: Final[str] = ProjectDirectory.DIST
DIR_VENV: Final[str] = ProjectDirectory.VENV
DIR_GIT: Final[str] = ProjectDirectory.GIT
DIR_PYTEST_CACHE: Final[str] = ProjectDirectory.PYTEST_CACHE
DIR_MYPY_CACHE: Final[str] = ProjectDirectory.MYPY_CACHE
DIR_PYCACHE: Final[str] = ProjectDirectory.PYCACHE
DIR_TOX: Final[str] = ProjectDirectory.TOX
DIR_EGGS: Final[str] = ProjectDirectory.EGGS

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
SKIP_DIRECTORIES: Final[list[str]] = [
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

SKIP_FILE_PATTERNS: Final[list[str]] = [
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
CONFIG_FILES: Final[list[str]] = [
    FILE_PYPROJECT_TOML,
    FILE_SETUP_PY,
    FILE_SETUP_CFG,
    ".flake8",
    "tox.ini",
    "pytest.ini",
    "mypy.ini",
]
