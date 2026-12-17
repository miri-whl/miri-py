"""File paths, extensions, and patterns."""

# Postponed evaluation, so a self-referencing annotation inside a class
# body needs no quotes. The three that did — `tuple[DistInfoFile, ...]`
# and two `frozenset[ProjectDirectory]` — each read to the
# index-literal audit as a string in subscript position, which is what
# it exists to catch. They were forward references, not lookup keys, but
# a ceiling that counts them teaches the wrong lesson either way.
from __future__ import annotations

from enum import StrEnum
from typing import Final

# File Extensions
#: This package's import name, for locating its bundled data by package
#: rather than by where the reading module happens to sit: a module that
#: moves keeps finding `schemas/`.
PACKAGE_IMPORT_NAME: Final[str] = "miri_py"

FILE_EXT_PY: Final[str] = ".py"
FILE_EXT_JSON: Final[str] = ".json"
FILE_EXT_TOML: Final[str] = ".toml"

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
    def required(cls) -> tuple[DistInfoFile, ...]:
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
    def scaffolded_as_packages(cls) -> frozenset[ProjectDirectory]:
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
    def templated_init_packages(cls) -> frozenset[ProjectDirectory]:
        """Scaffold directories whose `__init__.py` comes from a template.

        The rest get a one-line docstring stub written while directories
        are made. `examples/` does not: its `__init__.py` re-exports the
        quickstart, so `cli/init.py` writes it from a template alongside
        the other initial files.

        Both steps claimed it. The directory step created the stub, then
        the template step found a file there, declined to overwrite it
        and reported it under "Left 1 existing file(s) untouched" — a
        file the same run had made moments earlier. The real template
        never landed, and `--dry-run` listed the path twice, once
        `skipped_if_present` and once not.

        Returns:
            The directories whose `__init__.py` a template owns.
        """
        return frozenset({cls.EXAMPLES})

    def has_templated_init(self) -> bool:
        """Whether a template owns this directory's `__init__.py`.

        Returns:
            True when the directory step must leave the file alone.
        """
        return self in self.templated_init_packages()

    @classmethod
    def named(cls, name: str) -> ProjectDirectory | None:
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

DIR_DOCS: Final[str] = ProjectDirectory.DOCS
DIR_EXAMPLES: Final[str] = ProjectDirectory.EXAMPLES
DIR_TEMPLATES: Final[str] = ProjectDirectory.TEMPLATES

# Standard Files
FILE_PYPROJECT_TOML: Final[str] = "pyproject.toml"

#: The module whose definitions belong to the package rather than
#: to a submodule of it. Named because the dotted module path a
#: file installs as drops it, and a literal in that comparison is
#: the kind that fails silently.
FILE_PACKAGE_INIT: Final[str] = "__init__.py"
