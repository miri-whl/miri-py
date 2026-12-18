"""The project folder a producer server serves, and the paths a tool may name.

The server serves one project, fixed when it starts: the folder `-C`
names, else the one Claude Code names in `CLAUDE_PROJECT_DIR`, else the
current folder. The plugin starts the server with no arguments from
wherever the client was launched, so reading the environment is what puts
it in the project rather than in the client's own folder.

A path an agent names is read against that folder, and anything that
resolves outside it, through `..` or a symbolic link, is refused. A person
at a shell can already read any file; an agent on the other end of a pipe
should reach only the project it was given.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Final

from miri_framework.cli.output import ErrorCode

from ..core.service import ServiceError

# The variable Claude Code sets to the project folder for a server it starts.
PROJECT_DIR_VARIABLE: Final[str] = "CLAUDE_PROJECT_DIR"
# The path a project tool reads when the agent names none: the project itself.
WORKSPACE_ROOT: Final[str] = "."

ERROR_NOT_A_FOLDER: Final[str] = "{path} ({source}) is not a folder"
ERROR_OUTSIDE: Final[str] = (
    "{given!r} is outside the project folder; a tool reads only inside {root}"
)
ERROR_MISSING: Final[str] = "no file or folder {given!r} in the project folder {root}"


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
    """

    root: Path
    source: WorkspaceSource = WorkspaceSource.CURRENT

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
                details={"field": field},
            )
        if must_exist and not resolved.exists():
            raise ServiceError(
                ErrorCode.INVALID_PACKAGE_PATH,
                ERROR_MISSING.format(given=given, root=self.root),
                details={"field": field},
            )
        return resolved
