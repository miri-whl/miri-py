"""Facts read from a project directory: its package, its MIRI config.

One question, asked from four places, previously answered four ways —
and two of the answers had already diverged. `MetadataGenerator` carried
the corrected policy along with a docstring recording the bug it fixed:
a `src/<pkg>.egg-info/` directory left behind by a build defeats a
single-candidate shortcut, and the metadata then lands in
`src/agent-metadata`, a location that never enters the wheel.

`MiriValidator` never received that fix. Worse than the docstring
describes, it returned **`src` itself** for a built src-layout project:
two candidates defeat its `len == 1` check, and `src` is then the only
top-level directory surviving the exclusion list. Everything downstream
was pointed at a directory that is not a package.

Two functions rather than one with a flag, because the questions fail
differently and callers care which: `find_package_directory` asks "which
package does this project contain", `locate_named_package` asks "where is
the package called N".
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import Path
from typing import Final

from ..constants.files import FILE_PYPROJECT_TOML, ProjectDirectory
from ..constants.metadata import (
    AGENT_METADATA_DIR,
    DIST_INFO_SUFFIX,
    SITE_PACKAGES_DIR,
)
from .pyproject import PyprojectDocument

# Which directories are never the package is the enum's to say — this
# module spelled the set out as literals, which is the second place the
# same grouping appeared. See `ProjectDirectory.is_never_a_package`.
NON_PACKAGE_DIRECTORIES: Final[frozenset[str]] = (
    ProjectDirectory.names_never_a_package()
)

#: The header of `[tool.miri]`, or of any table or array of tables under it.
MIRI_TABLE_HEADER: Final[re.Pattern[str]] = re.compile(
    r"\s*\[{1,2}\s*tool\s*\.\s*miri\s*[.\]]"
)


def _importable(candidates: Iterable[Path]) -> list[Path]:
    """The directories among `candidates` that are real packages.

    The `__init__.py` requirement is the whole fix: without it,
    `<pkg>.egg-info/` counts as a candidate and the search goes wrong in
    exactly the way this module's docstring describes.

    Args:
        candidates: An iterable of paths.

    Returns:
        The importable directories, sorted by name.
    """
    return sorted(
        directory
        for directory in candidates
        if directory.is_dir()
        and not directory.name.startswith(".")
        and (directory / "__init__.py").is_file()
    )


def _pick(candidates: list[Path], preferred: str) -> Path | None:
    """Choose among importable candidates.

    Args:
        candidates: The importable directories.
        preferred: The name to prefer when several qualify — normally the
            project directory's own name, underscored.

    Returns:
        The chosen directory, or None when there are no candidates.
    """
    if len(candidates) == 1:
        return candidates[0]
    for candidate in candidates:
        if candidate.name == preferred:
            return candidate
    return candidates[0] if candidates else None


def find_package_directory(project_path: Path) -> Path | None:
    """The package directory this project contains.

    Args:
        project_path: The project root.

    Returns:
        The package directory, or None when no importable candidate
        exists. Never `src` itself: `src` is a layout convention, and
        answering with it sends callers somewhere no wheel contains.
    """
    # A project path that does not exist has no package in it. Reaching
    # `iterdir` raised `FileNotFoundError` from a function documented to
    # answer None, so every caller that trusted the signature — the
    # validator among them — crashed on a mistyped path rather than
    # reporting one.
    if not project_path.is_dir():
        return None

    # Resolve before reading the name: a relative path like `.` has an
    # empty `.name`, so the preference below silently never matched and
    # the pick fell to iteration order — harmless with one package, but
    # the src/miri_framework + src/miri_py layout made "first candidate"
    # the wrong package on a fresh checkout (CI generated metadata into
    # the framework package and the dogfood score step failed).
    preferred = project_path.resolve().name.replace("-", "_")

    source_root = project_path / ProjectDirectory.SRC
    if source_root.exists():
        # Authoritative: src is never itself a package, so there is no
        # flat-layout fallback past it. Falling through is what produced
        # the `src`-as-package answer.
        return _pick(_importable(source_root.iterdir()), preferred)

    return _pick(
        [
            directory
            for directory in _importable(project_path.iterdir())
            if directory.name not in NON_PACKAGE_DIRECTORIES
        ],
        preferred,
    )


def locate_named_package(project_path: Path, package_name: str) -> Path | None:
    """Where the package called `package_name` lives, if it does.

    For callers that already know the name and want that package or
    nothing — distinct from `find_package_directory`, which discovers.

    Args:
        project_path: The project root.
        package_name: The package's directory name.

    Returns:
        The directory under `src/` or at the top level, or None.
    """
    for candidate in (
        project_path / ProjectDirectory.SRC / package_name,
        project_path / package_name,
    ):
        if candidate.is_dir():
            return candidate
    return None


def opens_miri_table(line: str) -> bool:
    """Whether a line of pyproject.toml opens a MIRI table.

    One rule for finding the configuration and for replacing it. `init`
    looked for the text `[tool.miri]` to decide whether a project was set
    up, then dropped every table starting with `[tool.miri`: a project
    with only `[tool.miri.lifecycle]` lost that table without `--force`.

    Args:
        line: The line.

    Returns:
        True for `[tool.miri]` and any table or array of tables under it.
    """
    return MIRI_TABLE_HEADER.match(line) is not None


def has_miri_config(project_path: Path) -> bool:
    """Whether the project declares MIRI configuration.

    Was written twice, byte-identically, in `cli/init.py` and
    `core/validator.py` — a duplicate whose copies happened not to have
    diverged yet.

    Args:
        project_path: The project root.

    Returns:
        True when pyproject.toml exists and carries `[tool.miri]` or a
        table under it, such as `[tool.miri.lifecycle]`. An unreadable
        pyproject.toml answers False: the question is whether
        configuration is declared, and one that cannot be read declares
        nothing.
    """
    pyproject = project_path / FILE_PYPROJECT_TOML
    if not pyproject.exists():
        return False
    try:
        lines = pyproject.read_text().splitlines()
    except OSError:
        return False
    return any(opens_miri_table(line) for line in lines)


def find_metadata_directory(package_dir: Path) -> Path:
    """Where a package's MIRI metadata lives.

    This helper existed three times: twice in `core/templates.py`, where
    the second definition shadowed a byte-identical first, and once as
    `MiriValidator._find_metadata_directory`. The two in `templates.py`
    return `agent-metadata`, the directory the standard requires and the
    one `core/generator.py` writes. The validator's copy returned
    `miri-metadata`, and so did the four other places the validator
    spelled the directory as a literal.

    Nothing caught it, because the validator only ever asked whether
    that directory *exists*. It never does, so `_validate_metadata_files`
    recorded "No agent-metadata directory found" against a project whose
    metadata was sitting in `agent-metadata` all along, and
    `_determine_compliance_level` scored `has_metadata` False for every
    project ever validated — which is why this repository, with all four
    metadata documents generated and committed, graded `partial`.

    The warning text was right the whole time; only the path was wrong.
    And since a missing metadata directory is a warning rather than an
    error, `is_compliant` stayed True and the disagreement never
    surfaced.

    Args:
        package_dir: The package directory to look beside.

    Returns:
        The `.dist-info` directory for an installed package, which is
        where a built wheel carries its metadata, and
        `package_dir/agent-metadata` for a source checkout.
    """
    if package_dir.parent.name == SITE_PACKAGES_DIR:
        site_packages = package_dir.parent
        for name in (package_dir.name, package_dir.name.replace("_", "-")):
            installed = list(site_packages.glob(f"{name}-*{DIST_INFO_SUFFIX}"))
            if installed:
                return installed[0]

    return package_dir / AGENT_METADATA_DIR


def detect_package_name(project_path: Path) -> str | None:
    """The name of the package a project builds.

    Written twice, in `cli/init.py` and `cli/validate.py`, and already
    diverged: `init` looked in `src/` and then at the top level and
    answered None; `validate` looked only in `src/` and answered
    `"unknown_package"`. Neither used `find_package_directory`, which
    had already been given the fix both of them still lacked, so this
    was the third and fourth hand-rolled package search in the package.

    Both copies also carried a `tomli` fallback under
    `except ImportError` around `import tomllib`. This project requires
    Python 3.11, where `tomllib` is in the standard library, so that
    branch cannot execute — and it is what made both copies five levels
    deep.

    Args:
        project_path: The project root.

    Returns:
        The declared `[project] name` with hyphens normalised, else the
        directory name of the package found in the project, else None.
    """
    declared = _declared_project_name(project_path)
    if declared:
        return declared

    package_dir = find_package_directory(project_path)
    return package_dir.name if package_dir else None


def _declared_project_name(project_path: Path) -> str | None:
    """The `[project] name` a project's pyproject.toml declares.

    Args:
        project_path: The project root.

    Returns:
        The name with hyphens normalised to underscores, or None when
        pyproject.toml is absent, unreadable, or declares no name.
    """
    document = PyprojectDocument.read(project_path)
    if document is None:
        return None

    name = document.declared_name()
    return name.replace("-", "_") if name else None
