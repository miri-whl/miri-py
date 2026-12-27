"""miri's sandbox profile: what the producer server may read, write and reach.

The profile is the one small document plan decision D8 chose, the same for
miri and its two sister tools: `{schema_version, tool, read, write,
network, programs, env}`. miri adds `read_only`, the places inside a
write grant that stay read-only: the judge (the rules, scoring code and
schemas that decide a score, `core.mcp.workspace.judge_folders`) and the
install it runs from. A gated tool already refuses a plan that writes
there (D10); the sandbox makes that hold even against an agent that holds
the token.

The profile grants:

- read: the project, and the install miri runs from (its interpreter,
  its environment and its packages).
- write: the project, where every plan writes, and the temporary folder.
  Plans take an output folder as an argument, so no list narrower than
  the project holds for every plan.
- network, by command: none for `score`, the package index for `build`
  (it installs the build backend in an isolated environment), and the
  hosts the project's `lifecycle.json` declares for `score --network`.

`sandbox_runtimes` renders it into each runtime's own form. This module
reads the install and the project, and writes and starts nothing.
"""

from __future__ import annotations

import os
import sys
import tempfile
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Final
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from miri_framework.documents.lifecycle import ShippedLifecycle

from ...core.mcp.workspace import (
    JUDGE_PACKAGES,
    PRODUCT_PACKAGE,
    install_folders,
    judge_folders,
    package_folder,
)
from ...core.package_layout import find_metadata_directory, find_package_directory

# The document's own version; D8 keeps it a convention among the three
# tools until it goes to the standard.
PROFILE_SCHEMA_VERSION: Final[str] = "1"
TOOL_NAME: Final[str] = "miri"
# The commands whose network the profile names, as a person types them.
COMMAND_SCORE: Final[str] = "score"
COMMAND_BUILD: Final[str] = "build"
COMMAND_SCORE_NETWORK: Final[str] = "score --network"
# Where `python -m build` installs a build backend from: pip's default
# index and the host it serves files from.
INDEX_HOSTS: Final[tuple[str, ...]] = ("pypi.org", "files.pythonhosted.org")
# The registry the network checks query when a wheel declares none
# (`features/score/engine/implementations/_shared.DEFAULT_REGISTRY_BASE`).
DEFAULT_REGISTRY_HOST: Final[str] = "pypi.org"
LIFECYCLE_FILE: Final[str] = "lifecycle.json"
# The schemes a fetch goes out over; anything else names no host to allow.
WEB_SCHEMES: Final[frozenset[str]] = frozenset({"http", "https"})


@dataclass(frozen=True)
class ServerInstall:
    """Where the running miri lives, as the sandbox must see it.

    Attributes:
        executable: The `miri` a client starts.
        interpreter: The Python it runs on.
        prefix: The environment it runs in.
        base_prefix: The Python installation that environment is made from.
        import_roots: The folders miri's own packages and the standard's
            checks are imported from: an editable install keeps them
            outside the environment.
        judge: The parts of them that decide a score.
        installs: The folders the interpreter installs packages into.
        temp: The temporary folder.
        home: The user's home folder, where credentials live.
        user: The user and group ids, `uid:gid`, where the system has them.
    """

    executable: Path
    interpreter: Path
    prefix: Path
    base_prefix: Path
    import_roots: tuple[Path, ...]
    judge: tuple[Path, ...]
    installs: tuple[Path, ...]
    temp: Path
    home: Path
    user: str | None

    @classmethod
    def current(cls, executable: str) -> ServerInstall:
        """The install this process runs from.

        Args:
            executable: The `miri` the client config starts.

        Returns:
            Its folders, resolved where a link would hide where they are.
        """
        names = (PRODUCT_PACKAGE, *JUDGE_PACKAGES)
        # The folder above each package: Python lists it to find the
        # package, so reading the package alone is not enough.
        roots = {
            folder.parent
            for name in names
            if (folder := package_folder(name)) is not None
        }
        # The interpreter is not resolved: a venv's python is a link to
        # the base interpreter, and the venv is the one that has miri.
        return cls(
            executable=Path(executable).absolute(),
            interpreter=Path(sys.executable).absolute(),
            prefix=Path(sys.prefix).resolve(),
            base_prefix=Path(sys.base_prefix).resolve(),
            import_roots=tuple(sorted(roots)),
            judge=judge_folders(),
            installs=install_folders(),
            temp=Path(tempfile.gettempdir()).resolve(),
            home=Path.home().resolve(),
            user=_user(),
        )

    def readable(self) -> list[str]:
        """What the server reads to run at all.

        Returns:
            The environment, the Python it is made from, and the folders
            miri's packages are imported from.
        """
        return _paths([self.prefix, self.base_prefix, *self.import_roots])

    def read_only(self) -> list[str]:
        """What no run may change: the judge and the install.

        Returns:
            Each place, once, sorted.
        """
        return _paths([*self.judge, *self.installs, self.prefix])


class SandboxProfile(BaseModel):
    """miri's sandbox profile (decision D8), for one project's server.

    Attributes:
        schema_version: The profile format's version.
        tool: The tool it confines.
        read: The paths the server may read.
        write: The paths the server may write.
        read_only: Paths inside `write` that stay read-only.
        network: The hosts each command reaches, by command.
        programs: The programs the server runs.
        env: The variables the server needs passed in, by name.
    """

    model_config = ConfigDict(frozen=True)

    schema_version: str = Field(default=PROFILE_SCHEMA_VERSION)
    tool: str = Field(default=TOOL_NAME)
    read: list[str]
    write: list[str]
    read_only: list[str]
    network: dict[str, list[str]]
    programs: list[str]
    env: list[str] = Field(default_factory=list)

    @classmethod
    def for_server(cls, project: Path, install: ServerInstall) -> SandboxProfile:
        """The profile `miri serve` runs under for one project.

        Args:
            project: The project the server serves.
            install: Where the running miri lives.

        Returns:
            The profile.
        """
        root = project.resolve()
        return cls(
            read=_paths([root, *map(Path, install.readable())]),
            write=_paths([root, install.temp]),
            read_only=install.read_only(),
            network={
                COMMAND_SCORE: [],
                COMMAND_BUILD: list(INDEX_HOSTS),
                COMMAND_SCORE_NETWORK: declared_hosts(root),
            },
            programs=[str(install.executable), str(install.interpreter)],
        )

    def hosts(self) -> list[str]:
        """Every host some command the server serves may reach.

        One server serves every command, so a runtime that grants one
        list for the whole process grants them all.

        Returns:
            Each host, once, sorted.
        """
        return sorted({host for hosts in self.network.values() for host in hosts})


def declared_hosts(project: Path) -> list[str]:
    """The hosts `score --network` fetches from, as the project declares them.

    The network checks fetch the declared registry (pypi.org when none is
    declared), the VEX document and the security policy, each named in
    the package's `lifecycle.json`. The source tree's copy is the one the
    wheel will ship.

    Args:
        project: The project folder, resolved.

    Returns:
        Each host, once, sorted.
    """
    lifecycle = _lifecycle(project)
    urls = [lifecycle.vex, lifecycle.support.security_policy]
    hosts = {host for url in urls if (host := _host(url))}
    hosts.add(_host(lifecycle.identity.registry) or DEFAULT_REGISTRY_HOST)
    return sorted(hosts)


def _lifecycle(project: Path) -> ShippedLifecycle:
    """The project's `lifecycle.json`, or an empty one.

    Args:
        project: The project folder.

    Returns:
        The document as read, field by field; empty when there is none or
        it does not parse.
    """
    package = find_package_directory(project)
    if package is None:
        return ShippedLifecycle()
    path = find_metadata_directory(package) / LIFECYCLE_FILE
    try:
        return ShippedLifecycle.model_validate_json(path.read_bytes())
    except (OSError, ValidationError):
        return ShippedLifecycle()


def _host(url: str) -> str:
    """The host a web URL names.

    Args:
        url: The URL, as declared.

    Returns:
        Its host, or "" when it is not an http or https URL.
    """
    parsed = urlparse(url)
    if parsed.scheme not in WEB_SCHEMES:
        return ""
    return parsed.hostname or ""


def _user() -> str | None:
    """This process's user and group ids, as `docker run --user` takes them.

    Returns:
        `uid:gid`, or None on a system without them.
    """
    try:
        return f"{os.getuid()}:{os.getgid()}"
    except AttributeError:  # Windows has neither
        return None


def _paths(paths: Iterable[Path]) -> list[str]:
    """Paths as a profile lists them: once each, sorted.

    Args:
        paths: The paths.

    Returns:
        Their strings.
    """
    return sorted({str(path) for path in paths})
