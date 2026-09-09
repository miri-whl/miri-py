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

from collections.abc import Iterable
from pathlib import Path
from typing import Final

from ..constants.files import FILE_PYPROJECT_TOML, ProjectDirectory

# Which directories are never the package is the enum's to say — this
# module spelled the set out as literals, which is the second place the
# same grouping appeared. See `ProjectDirectory.is_never_a_package`.
NON_PACKAGE_DIRECTORIES: Final[frozenset[str]] = (
    ProjectDirectory.names_never_a_package()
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
        for directory in candidates  # type: ignore[attr-defined]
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
    preferred = project_path.name.replace("-", "_")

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


def has_miri_config(project_path: Path) -> bool:
    """Whether the project declares MIRI configuration.

    Was written twice, byte-identically, in `cli/init.py` and
    `core/validator.py` — a duplicate whose copies happened not to have
    diverged yet.

    Args:
        project_path: The project root.

    Returns:
        True when pyproject.toml exists and carries a `[tool.miri]`
        section. An unreadable pyproject.toml answers False: the question
        is whether configuration is declared, and one that cannot be read
        declares nothing.
    """
    pyproject = project_path / FILE_PYPROJECT_TOML
    if not pyproject.exists():
        return False
    try:
        return "[tool.miri]" in pyproject.read_text()
    except OSError:
        return False
