"""The project folder a producer server serves, and the paths a tool may name.

The server serves one project, fixed when it starts: the folder `-C`
names, else the one Claude Code names in `CLAUDE_PROJECT_DIR`, else the
current folder. The plugin starts the server with no arguments from
wherever the client was launched, so reading the environment is what puts
it in the project rather than in the client's own folder.

A path an agent names is read against that folder, and anything that
resolves outside it, through `..` or a symbolic link, is refused. So is a
plan that writes outside it: `init`, `generate` and `build` write to paths
they derive, such as `agent-metadata/`, and a link in the project could
lead one of those out while the plan shows it inside. A person at a shell
can already read any file; an agent on the other end of a pipe should
reach only the project it was given.

Inside the project, a plan may still not write into the judge
(`refuse_writes_into_judge`): the installed packages, a virtual
environment, and the parts of miri that decide a score, which lie inside
the project when the project is miri itself. A tool that could rewrite the
rules could pass any wheel.

The check covers what miri writes itself, which is what the plan lists:
generate's plan names the package `__init__.py` it adds imports to. The
build backend and the examples `score_execute` runs are the project's own code:
they write where that code says, which is why the person confirms them.
"""

from __future__ import annotations

import functools
import site
import sysconfig
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from importlib.util import find_spec
from pathlib import Path
from typing import Final

from miri_framework.cli.output import ErrorCode

from ...constants.metadata import SITE_PACKAGES_DIR
from ..service import ServiceError
from .reports import LastReport

# The variable Claude Code sets to the project folder for a server it starts.
PROJECT_DIR_VARIABLE: Final[str] = "CLAUDE_PROJECT_DIR"
# The path a project tool reads when the agent names none: the project itself.
WORKSPACE_ROOT: Final[str] = "."

ERROR_NOT_A_FOLDER: Final[str] = "{path} ({source}) is not a folder"
ERROR_OUTSIDE: Final[str] = (
    "{given!r} is outside the project folder; a tool reads only inside {root}"
)
ERROR_MISSING: Final[str] = "no file or folder {given!r} in the project folder {root}"
ERROR_WRITES_OUTSIDE: Final[str] = (
    "the run would write {path}, which a symbolic link leads to {resolved}, "
    "outside the project folder {root}; nothing was written. Remove the link, "
    "or run the command at a shell"
)
ERROR_WRITES_INTO_JUDGE: Final[str] = (
    "the run would write {path}, inside {place} ({resolved}); a tool never "
    "writes there, so nothing was written. Name an output folder among the "
    "project's own files"
)
FIELD_ARGUMENT: Final[str] = "field"
FIELD_OUTSIDE: Final[str] = "outside"
FIELD_PROTECTED: Final[str] = "protected"

# The packages that judge a project wherever they are installed: the
# engine and its scoring, and the standard's check definitions.
JUDGE_PACKAGES: Final[tuple[str, ...]] = ("miri_framework", "miri_standard_checks")
# The product package, and the parts of it that judge: the rules and the
# code that applies them, the schemas a document is validated against,
# and the wiring. The rest of it, such as its own agent-metadata, is a
# project's files like any other when miri serves itself.
PRODUCT_PACKAGE: Final[str] = "miri_py"
JUDGE_PARTS: Final[tuple[str, ...]] = ("features/score/engine", "schemas", "miri.yaml")
# The file every virtual environment has at its top.
VENV_MARKER: Final[str] = "pyvenv.cfg"
# The folders installers put packages in, by name, for an interpreter
# other than the one running.
INSTALL_FOLDER_NAMES: Final[frozenset[str]] = frozenset(
    {SITE_PACKAGES_DIR, "dist-packages"}
)
# The sysconfig paths an installer writes packages to.
INSTALL_SCHEMES: Final[tuple[str, ...]] = ("purelib", "platlib")


class Protected(StrEnum):
    """A place no gated tool writes into, as a refusal names it."""

    JUDGE = (
        "what decides a score: the standard's checks, or miri's rules, "
        "scoring code, schemas or wiring"
    )
    INSTALLED = "an installed package folder"
    ENVIRONMENT = "a virtual environment"


def package_folder(name: str) -> Path | None:
    """Where a package is installed, without importing it.

    Args:
        name: The top-level package.

    Returns:
        Its folder, resolved, or None when it is not installed.
    """
    spec = find_spec(name)
    if spec is None or not spec.submodule_search_locations:
        return None
    return Path(next(iter(spec.submodule_search_locations))).resolve()


@functools.cache
def judge_folders() -> tuple[Path, ...]:
    """The folders and files that decide a score, wherever they are.

    Returns:
        Each one, resolved.
    """
    folders = [folder for name in JUDGE_PACKAGES if (folder := package_folder(name))]
    product = package_folder(PRODUCT_PACKAGE)
    if product is not None:
        folders.extend(product / part for part in JUDGE_PARTS)
    return tuple(folders)


@functools.cache
def install_folders() -> tuple[Path, ...]:
    """The folders the running interpreter installs packages into.

    Returns:
        Each one, resolved.
    """
    found = {sysconfig.get_paths()[scheme] for scheme in INSTALL_SCHEMES}
    found.update(site.getsitepackages())
    found.add(site.getusersitepackages())
    return tuple(Path(folder).resolve() for folder in sorted(found))


def protected_place(resolved: Path) -> Protected | None:
    """The protected place a path lies in, if any.

    Args:
        resolved: The path, absolute and resolved.

    Returns:
        The place, the judge first, or None.
    """
    if any(resolved.is_relative_to(folder) for folder in judge_folders()):
        return Protected.JUDGE
    if INSTALL_FOLDER_NAMES.intersection(resolved.parts) or any(
        resolved.is_relative_to(folder) for folder in install_folders()
    ):
        return Protected.INSTALLED
    if any((folder / VENV_MARKER).is_file() for folder in resolved.parents):
        return Protected.ENVIRONMENT
    return None


class WorkspaceSource(StrEnum):
    """Where the served folder came from, said when the server starts.

    Attributes:
        because: How the reason is put to a person.
    """

    because: str

    def __new__(cls, value: str, because: str) -> WorkspaceSource:
        """Build a member carrying its reason.

        Args:
            value: The source's name.
            because: How the reason is put to a person.

        Returns:
            The member.
        """
        member = str.__new__(cls, value)
        member._value_ = value
        member.because = because
        return member

    OPTION = ("option", "named with -C")
    ENVIRONMENT = ("environment", f"named by {PROJECT_DIR_VARIABLE}")
    CURRENT = ("current", "the current folder")


@dataclass(frozen=True)
class Workspace:
    """The one project folder a server serves.

    Attributes:
        root: The folder, absolute and resolved.
        source: Where it came from.
        reports: The last score report the server made for it.
    """

    root: Path
    source: WorkspaceSource = WorkspaceSource.CURRENT
    reports: LastReport = field(default_factory=LastReport, compare=False, repr=False)

    @classmethod
    def choose(
        cls, option: Path | None, environ: Mapping[str, str], current: Path
    ) -> Workspace:
        """The folder to serve: `-C`, else `CLAUDE_PROJECT_DIR`, else the current one.

        An empty `CLAUDE_PROJECT_DIR` counts as unset, as a shell treats it.

        Args:
            option: The `-C` path, when one was given.
            environ: The process environment.
            current: The current folder.

        Returns:
            The workspace.

        Raises:
            ServiceError: USAGE_ERROR when the chosen path is not a folder.
        """
        named = environ.get(PROJECT_DIR_VARIABLE, "")
        if option is not None:
            chosen, source = option, WorkspaceSource.OPTION
        elif named:
            chosen, source = Path(named), WorkspaceSource.ENVIRONMENT
        else:
            chosen, source = current, WorkspaceSource.CURRENT
        if not chosen.is_dir():
            raise ServiceError(
                ErrorCode.USAGE_ERROR,
                ERROR_NOT_A_FOLDER.format(source=source.because, path=chosen),
                exit_code=2,
            )
        return cls(root=chosen.resolve(), source=source)

    def path(self, given: str, field: str, *, must_exist: bool = True) -> Path:
        """A path an agent named, checked to lie inside the project and to exist.

        Args:
            given: The path, relative to the project folder or absolute.
            field: The tool argument it came in, named in a refusal.
            must_exist: Whether a missing path is refused. A command that
                warns about a missing file rather than failing (`score
                --compare-to`) passes False, so the tool warns as it does.

        Returns:
            The path, absolute, as the service functions take it.

        Raises:
            ServiceError: USAGE_ERROR when it resolves outside the project,
                INVALID_PACKAGE_PATH when nothing is there and it must be.
        """
        resolved = (self.root / given).resolve()
        if not resolved.is_relative_to(self.root):
            raise ServiceError(
                ErrorCode.USAGE_ERROR,
                ERROR_OUTSIDE.format(given=given, root=self.root),
                details={FIELD_ARGUMENT: field},
            )
        if must_exist and not resolved.exists():
            raise ServiceError(
                ErrorCode.INVALID_PACKAGE_PATH,
                ERROR_MISSING.format(given=given, root=self.root),
                details={FIELD_ARGUMENT: field},
            )
        return resolved

    def relative(self, paths: Iterable[Path]) -> list[str]:
        """Paths inside the project, as an agent names them, each once.

        Args:
            paths: Absolute paths, each inside the project, as `path`
                returns them.

        Returns:
            Each relative to the project, with `/` between parts and `.`
            for the project itself, in the order given.
        """
        named = (path.relative_to(self.root).as_posix() for path in paths)
        return list(dict.fromkeys(named))

    def refuse_writes_outside(self, paths: Iterable[str]) -> None:
        """Refuse a plan that writes anywhere a symbolic link leads out of the project.

        Each path is resolved as the run would reach it: through every link
        on the way, the last one included, even when it points at nothing
        yet. A link that stays inside the project is fine.

        Args:
            paths: What the plan writes, absolute or relative to the project.

        Raises:
            ServiceError: USAGE_ERROR naming the first path that leads out,
                with every such path in its details.
        """
        outside = [
            (path, resolved)
            for path in paths
            if not (resolved := (self.root / path).resolve()).is_relative_to(self.root)
        ]
        if not outside:
            return
        path, resolved = outside[0]
        raise ServiceError(
            ErrorCode.USAGE_ERROR,
            ERROR_WRITES_OUTSIDE.format(path=path, resolved=resolved, root=self.root),
            details={FIELD_OUTSIDE: [str(path) for path, _ in outside]},
        )

    def refuse_writes_into_judge(self, paths: Iterable[str]) -> None:
        """Refuse a plan that writes into the judge or an installed package.

        The judge is what decides a score: miri's rules and the code that
        applies them, its schemas and its wiring, and the standard's check
        definitions. An installed package is anything in the interpreter's
        package folders or in a virtual environment, the project's own
        `.venv` included. Each path is resolved as `refuse_writes_outside`
        resolves it, through every link.

        Args:
            paths: What the plan writes, absolute or relative to the project.

        Raises:
            ServiceError: VALIDATION naming the first path that lands in
                one, with every such path in its details.
        """
        reached = ((path, (self.root / path).resolve()) for path in paths)
        protected = [
            (path, resolved, place)
            for path, resolved in reached
            if (place := protected_place(resolved)) is not None
        ]
        if not protected:
            return
        path, resolved, place = protected[0]
        raise ServiceError(
            ErrorCode.VALIDATION,
            ERROR_WRITES_INTO_JUDGE.format(path=path, place=place, resolved=resolved),
            details={FIELD_PROTECTED: [str(path) for path, _, _ in protected]},
        )
