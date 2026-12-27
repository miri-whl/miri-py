"""miri's sandbox profile in each runtime's own form (`--print-config --sandbox`).

Two runtimes, each with its own way of saying the same profile:

- `srt`, Anthropic's sandbox runtime, reads a settings file
  (`srt --settings <file> <command>`): an allow list of hosts, and read
  and write lists of paths. Reads are open unless denied, so the profile
  denies the home folder, where credentials live, and allows back what
  the server reads. Writes are closed unless allowed; `denyWrite` wins
  over `allowWrite`, which keeps the judge read-only inside the project.
- `docker` takes everything on the `docker run` line. The judge is the
  image's own install, read-only with the rest of the container's root;
  the project is the one folder mounted from the host. docker cannot
  allow single hosts, so the container gets no network at all.

Both are printed with the client config that starts the server inside
them, so a person adds the sandboxed server as they would the plain one.
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from ..._version import package_version
from .clientconfig import EXECUTABLE, ClientConfig, serve_arguments
from .sandbox import COMMAND_BUILD, COMMAND_SCORE_NETWORK, SandboxProfile, ServerInstall

SERVE_COMMAND: Final[str] = "serve"
SRT_PROGRAM: Final[str] = "srt"
SRT_SETTINGS_OPTION: Final[str] = "--settings"
# Where the printed line expects the settings: outside the project, so
# the server can't rewrite its own sandbox, and one file per project.
SRT_SETTINGS_FOLDER: Final[tuple[str, ...]] = (".config", "miri", "sandbox")
SRT_SETTINGS_SUFFIX: Final[str] = ".srt.json"
# pip checks certificates against the system's trust store, which on
# macOS is a service srt keeps the sandbox from reaching (opening it is
# srt's `enableWeakerNetworkIsolation`, which its docs call a way out for
# data). This has `build`'s pip check them against its own bundle
# instead, so the backend install verifies without that opening.
ENV_PROGRAM: Final[str] = "env"
PIP_CERTIFICATES: Final[str] = "PIP_USE_DEPRECATED=legacy-certs"
DOCKER_PROGRAM: Final[str] = "docker"
# The image `docs/guides/drive-miri-from-an-agent.md` says how to build:
# this version of miri, with the mcp extra.
DOCKER_IMAGE: Final[str] = "miri-py:{version}"
# The container's own tmpfs (`--tmpfs`), not a folder on the host.
DOCKER_TEMP: Final[str] = "/tmp"  # noqa: S108  # nosec B108 - the container tmpfs
# A home the container's user can write to, since the image has none
# for a user id from the host.
DOCKER_HOME: Final[str] = "HOME=" + DOCKER_TEMP
DOCKER_NO_NETWORK: Final[str] = "none"
DOCKER_READ_ONLY_MOUNT: Final[str] = "{path}:{path}:ro"
DOCKER_MOUNT: Final[str] = "{path}:{path}"
LIMIT_ONE_HOST_LIST: Final[str] = (
    "srt grants one host list to the whole server, so every command can "
    "reach the hosts {commands} need"
)
LIMIT_NO_NAMES_INSIDE: Final[str] = (
    "srt resolves host names in its proxy, not inside the sandbox, and "
    "miri's fetches resolve each name first to refuse private addresses, "
    "so `score --network` finds no host reachable"
)
LIMIT_READS_OUTSIDE_HOME: Final[str] = (
    "srt denies reads by path: the home folder is denied, and system "
    "folders outside it stay readable"
)
LIMIT_NO_HOST_LIST: Final[str] = (
    "docker cannot allow single hosts, so the container has no network: "
    "{commands} cannot reach {hosts}"
)
LIMIT_IMAGE_IS_THE_JUDGE: Final[str] = (
    "the judge is the image's install, so build {image} from the miri "
    "you mean to run"
)


class SandboxRuntime(StrEnum):
    """A runtime the profile can be printed for."""

    SRT = "srt"
    DOCKER = "docker"


class _SrtSection(BaseModel):
    """A section of srt's settings file, its keys in srt's camelCase."""

    model_config = ConfigDict(
        frozen=True,
        alias_generator=to_camel,
        populate_by_name=True,
        serialize_by_alias=True,
    )


class SrtNetwork(_SrtSection):
    """srt's `network` section.

    Attributes:
        allowed_domains: The hosts the server may reach; empty is none.
        denied_domains: Hosts refused even when allowed; none here.
    """

    allowed_domains: list[str]
    denied_domains: list[str] = Field(default_factory=list)


class SrtFilesystem(_SrtSection):
    """srt's `filesystem` section.

    Attributes:
        deny_read: Folders the server may not read.
        allow_read: Paths read back inside a denied folder.
        allow_write: The only paths the server may write.
        deny_write: Paths inside an allowed one that stay read-only.
    """

    deny_read: list[str]
    allow_read: list[str]
    allow_write: list[str]
    deny_write: list[str]

    @classmethod
    def from_profile(cls, profile: SandboxProfile, home: Path) -> SrtFilesystem:
        """The profile's paths as srt's lists.

        Args:
            profile: The profile.
            home: The home folder, denied apart from what the profile reads.

        Returns:
            The section.
        """
        return cls(
            deny_read=[str(home)],
            allow_read=profile.read,
            allow_write=profile.write,
            deny_write=profile.read_only,
        )


class SrtSettings(_SrtSection):
    """The settings file `srt --settings` reads.

    Attributes:
        network: Which hosts the server may reach.
        filesystem: What it may read and write.
    """

    network: SrtNetwork
    filesystem: SrtFilesystem

    @classmethod
    def of(cls, profile: SandboxProfile, home: Path) -> SrtSettings:
        """The profile as srt's settings.

        Args:
            profile: The profile.
            home: The home folder, denied apart from what the profile reads.

        Returns:
            The settings.
        """
        return cls(
            network=SrtNetwork(allowed_domains=profile.hosts()),
            filesystem=SrtFilesystem.from_profile(profile, home),
        )


class SandboxConfig(BaseModel):
    """The `serve --print-config --sandbox` payload.

    Attributes:
        command: The command that produced it.
        runtime: The runtime it is for.
        profile: The profile, as every runtime shares it (D8).
        client: The config that starts the server inside the runtime.
        settings: srt's settings file; None for docker.
        settings_path: Where the client config expects srt's settings.
        image: The image the docker line runs; None for srt.
        limits: What the runtime cannot say of the profile.
    """

    model_config = ConfigDict(frozen=True)

    command: str = Field(default=SERVE_COMMAND)
    runtime: SandboxRuntime
    profile: SandboxProfile
    client: ClientConfig
    settings: SrtSettings | None = None
    settings_path: str | None = None
    image: str | None = None
    limits: list[str] = Field(default_factory=list)

    @classmethod
    def of(
        cls, runtime: SandboxRuntime, project: Path, install: ServerInstall
    ) -> SandboxConfig:
        """The profile for one project's server, in one runtime's form.

        Args:
            runtime: The runtime.
            project: The project the server serves.
            install: Where the running miri lives.

        Returns:
            The profile, its rendering and the client config.
        """
        profile = SandboxProfile.for_server(project, install)
        if runtime is SandboxRuntime.DOCKER:
            return _for_docker(profile, project, install)
        return _for_srt(profile, project, install)


def _for_srt(
    profile: SandboxProfile, project: Path, install: ServerInstall
) -> SandboxConfig:
    """The srt form: a settings file, and a client line that names it.

    Args:
        profile: The profile.
        project: The project the server serves.
        install: Where the running miri lives.

    Returns:
        The payload.
    """
    root = project.resolve()
    path = install.home.joinpath(*SRT_SETTINGS_FOLDER, root.name + SRT_SETTINGS_SUFFIX)
    argv = [
        SRT_PROGRAM,
        SRT_SETTINGS_OPTION,
        str(path),
        ENV_PROGRAM,
        PIP_CERTIFICATES,
        str(install.executable),
        *serve_arguments(root),
    ]
    return SandboxConfig(
        runtime=SandboxRuntime.SRT,
        profile=profile,
        client=ClientConfig.starting(root, argv),
        settings=SrtSettings.of(profile, install.home),
        settings_path=str(path),
        limits=[
            LIMIT_ONE_HOST_LIST.format(commands=_networked(profile)),
            LIMIT_NO_NAMES_INSIDE,
            LIMIT_READS_OUTSIDE_HOME,
        ],
    )


def _for_docker(
    profile: SandboxProfile, project: Path, install: ServerInstall
) -> SandboxConfig:
    """The docker form: one `docker run` line, which the client runs.

    Args:
        profile: The profile.
        project: The project the server serves.
        install: Where the running miri lives.

    Returns:
        The payload.
    """
    root = project.resolve()
    image = DOCKER_IMAGE.format(version=package_version())
    argv = [
        DOCKER_PROGRAM,
        "run",
        "--interactive",
        "--rm",
        "--read-only",
        "--network",
        DOCKER_NO_NETWORK,
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        *(["--user", install.user] if install.user else []),
        "--env",
        DOCKER_HOME,
        "--tmpfs",
        DOCKER_TEMP,
        "--volume",
        DOCKER_MOUNT.format(path=root),
        *_read_only_mounts(profile, root),
        "--workdir",
        str(root),
        image,
        EXECUTABLE,
        *serve_arguments(root),
    ]
    return SandboxConfig(
        runtime=SandboxRuntime.DOCKER,
        profile=profile,
        client=ClientConfig.starting(root, argv),
        image=image,
        limits=[
            LIMIT_NO_HOST_LIST.format(
                commands=_networked(profile), hosts=", ".join(profile.hosts())
            ),
            LIMIT_IMAGE_IS_THE_JUDGE.format(image=image),
        ],
    )


def _read_only_mounts(profile: SandboxProfile, root: Path) -> list[str]:
    """`--volume` options that keep the project's judge and installs read-only.

    The container's judge is the image's, but a project can hold a judge
    or an environment of its own (miri serving itself, or a `.venv`), and
    the host runs what is in it.

    Args:
        profile: The profile.
        root: The project folder, resolved.

    Returns:
        A `--volume` pair for each read-only path inside the project that
        exists; docker would create one that does not.
    """
    inside = [
        path
        for path in map(Path, profile.read_only)
        if path.is_relative_to(root) and path.exists()
    ]
    return [
        option
        for path in inside
        for option in ("--volume", DOCKER_READ_ONLY_MOUNT.format(path=path))
    ]


def _networked(profile: SandboxProfile) -> str:
    """The commands that need a host, as a limit names them.

    Args:
        profile: The profile.

    Returns:
        Them, joined: `build` and `score --network`.
    """
    named = [
        command
        for command in (COMMAND_BUILD, COMMAND_SCORE_NETWORK)
        if profile.network.get(command)
    ]
    return " and ".join(f"`{command}`" for command in named)
