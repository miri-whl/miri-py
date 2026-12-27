"""`miri serve --print-config --sandbox`: the profile, and each runtime's form of it (X1)."""

from __future__ import annotations

import json
import shlex
from pathlib import Path

import pytest
from click.testing import CliRunner

from miri_framework.json_types import JsonObject
from miri_py._version import package_version
from miri_py.app.cli import miri
from miri_py.app.mcp.clientconfig import SERVER_NAME, ClientEntry
from miri_py.app.mcp.sandbox import (
    COMMAND_BUILD,
    COMMAND_SCORE,
    COMMAND_SCORE_NETWORK,
    DEFAULT_REGISTRY_HOST,
    INDEX_HOSTS,
    SandboxProfile,
    ServerInstall,
    declared_hosts,
)
from miri_py.app.mcp.sandbox_runtimes import (
    PIP_CERTIFICATES,
    SandboxConfig,
    SandboxRuntime,
)

USAGE_EXIT = 2
#: The keys plan decision D8 gives the profile, and the one miri adds.
D8_KEYS = {"schema_version", "tool", "read", "write", "network", "programs", "env"}
ADDED_KEYS = {"read_only"}
VEX_URL = "https://vex.example.org/greet.json"
POLICY_URL = "https://policy.example.net/SECURITY.md"
REGISTRY_URL = "https://index.example.com/simple/"


def _install(root: Path) -> ServerInstall:
    """An install laid out under one folder, so every path is known.

    Args:
        root: The folder to lay it out in.

    Returns:
        The install record.
    """
    venv = root / "env"
    site = venv / "lib" / "site-packages"
    return ServerInstall(
        executable=venv / "bin" / "miri",
        interpreter=venv / "bin" / "python",
        prefix=venv,
        base_prefix=root / "python",
        import_roots=(site,),
        judge=(site / "miri_framework", site / "miri_py" / "schemas"),
        installs=(site,),
        temp=root / "tmp",
        home=root,
        user="501:20",
    )


def _project(root: Path, lifecycle: JsonObject | None = None) -> Path:
    """A project with one package, and its lifecycle.json when given.

    Args:
        root: Where to make it.
        lifecycle: The document to write, or None for none.

    Returns:
        The project folder.
    """
    package = root / "project" / "src" / "greet"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    if lifecycle is not None:
        metadata = package / "agent-metadata"
        metadata.mkdir()
        (metadata / "lifecycle.json").write_text(
            json.dumps(lifecycle), encoding="utf-8"
        )
    return root / "project"


@pytest.mark.unit
class TestTheProfile:
    """The runtime-neutral document D8 chose."""

    def test_it_carries_the_d8_keys(self, tmp_path: Path) -> None:
        """The seven keys the owner chose, plus `read_only`, and nothing else."""
        profile = SandboxProfile.for_server(_project(tmp_path), _install(tmp_path))
        assert set(profile.model_dump()) == D8_KEYS | ADDED_KEYS
        assert profile.tool == "miri"

    def test_it_writes_only_the_project_and_the_temporary_folder(
        self, tmp_path: Path
    ) -> None:
        """Every plan writes inside the project, so nothing wider is granted."""
        project = _project(tmp_path)
        install = _install(tmp_path)
        profile = SandboxProfile.for_server(project, install)
        assert profile.write == sorted([str(project.resolve()), str(install.temp)])

    def test_it_reads_the_project_and_the_install(self, tmp_path: Path) -> None:
        """The server reads what it serves and what it runs from."""
        project = _project(tmp_path)
        install = _install(tmp_path)
        profile = SandboxProfile.for_server(project, install)
        assert str(project.resolve()) in profile.read
        assert set(install.readable()) <= set(profile.read)

    def test_the_judge_and_the_install_stay_read_only(self, tmp_path: Path) -> None:
        """What decides a score, and the environment, are never written."""
        install = _install(tmp_path)
        profile = SandboxProfile.for_server(_project(tmp_path), install)
        for path in (*install.judge, *install.installs, install.prefix):
            assert str(path) in profile.read_only

    def test_score_reaches_no_host(self, tmp_path: Path) -> None:
        """A plain score needs no network; build needs the index."""
        profile = SandboxProfile.for_server(_project(tmp_path), _install(tmp_path))
        assert profile.network[COMMAND_SCORE] == []
        assert profile.network[COMMAND_BUILD] == list(INDEX_HOSTS)

    def test_score_network_reaches_the_declared_hosts(self, tmp_path: Path) -> None:
        """The registry, the VEX document and the security policy, by host."""
        project = _project(
            tmp_path,
            {
                "identity": {"registry": REGISTRY_URL},
                "vex": VEX_URL,
                "support": {"security_policy": POLICY_URL},
            },
        )
        profile = SandboxProfile.for_server(project, _install(tmp_path))
        assert profile.network[COMMAND_SCORE_NETWORK] == [
            "index.example.com",
            "policy.example.net",
            "vex.example.org",
        ]

    def test_with_no_lifecycle_the_registry_is_the_default(
        self, tmp_path: Path
    ) -> None:
        """A project that declares nothing is checked against pypi.org."""
        assert declared_hosts(_project(tmp_path)) == [DEFAULT_REGISTRY_HOST]

    def test_a_url_that_is_not_web_names_no_host(self, tmp_path: Path) -> None:
        """A file URL, or a word, is no host to let through."""
        project = _project(
            tmp_path, {"vex": "file:///etc/passwd", "support": {"security_policy": "x"}}
        )
        assert declared_hosts(project) == [DEFAULT_REGISTRY_HOST]

    def test_the_hosts_are_every_commands(self, tmp_path: Path) -> None:
        """One server serves every command, so one list holds them all."""
        project = _project(tmp_path, {"vex": VEX_URL})
        profile = SandboxProfile.for_server(project, _install(tmp_path))
        assert profile.hosts() == sorted({*INDEX_HOSTS, "vex.example.org"})


@pytest.mark.unit
class TestTheSrtForm:
    """srt's settings file, and the line that starts the server under it."""

    def test_the_settings_use_srts_keys(self, tmp_path: Path) -> None:
        """The file srt reads, with the key names its docs give."""
        config = SandboxConfig.of(
            SandboxRuntime.SRT, _project(tmp_path), _install(tmp_path)
        )
        assert config.settings is not None
        settings = config.settings.model_dump(mode="json")
        assert set(settings) == {"network", "filesystem"}
        assert set(settings["network"]) == {"allowedDomains", "deniedDomains"}
        assert set(settings["filesystem"]) == {
            "denyRead",
            "allowRead",
            "allowWrite",
            "denyWrite",
        }

    def test_the_settings_say_what_the_profile_says(self, tmp_path: Path) -> None:
        """Home denied, the profile's reads back, its writes, its judge kept."""
        install = _install(tmp_path)
        config = SandboxConfig.of(SandboxRuntime.SRT, _project(tmp_path), install)
        assert config.settings is not None
        filesystem = config.settings.filesystem
        assert filesystem.deny_read == [str(install.home)]
        assert filesystem.allow_read == config.profile.read
        assert filesystem.allow_write == config.profile.write
        assert filesystem.deny_write == config.profile.read_only
        assert config.settings.network.allowed_domains == config.profile.hosts()

    def test_the_line_starts_miri_inside_srt(self, tmp_path: Path) -> None:
        """srt, its settings, then the install's own `miri serve -C`."""
        project = _project(tmp_path)
        install = _install(tmp_path)
        config = SandboxConfig.of(SandboxRuntime.SRT, project, install)
        entry = config.client.mcp_servers[SERVER_NAME]
        assert isinstance(entry, ClientEntry)
        assert entry.command == "srt"
        assert entry.args[:2] == ["--settings", config.settings_path]
        assert PIP_CERTIFICATES in entry.args
        assert entry.args[-4:] == [
            str(install.executable),
            "serve",
            "-C",
            str(project.resolve()),
        ]
        words = shlex.split(config.client.claude_code)
        assert words[words.index("--") + 1 :] == [entry.command, *entry.args]

    def test_the_settings_live_outside_the_project(self, tmp_path: Path) -> None:
        """The server can't rewrite the sandbox it starts in next time."""
        project = _project(tmp_path)
        config = SandboxConfig.of(SandboxRuntime.SRT, project, _install(tmp_path))
        assert config.settings_path is not None
        settings = Path(config.settings_path)
        assert not settings.is_relative_to(project.resolve())
        assert not any(settings.is_relative_to(path) for path in config.profile.write)


@pytest.mark.unit
class TestTheDockerForm:
    """One `docker run` line, which the client runs."""

    def _argv(self, config: SandboxConfig) -> list[str]:
        """The docker line's arguments.

        Args:
            config: The docker payload.

        Returns:
            The arguments after `docker`.
        """
        entry = config.client.mcp_servers[SERVER_NAME]
        assert isinstance(entry, ClientEntry)
        assert entry.command == "docker"
        return entry.args

    def test_the_container_is_read_only_and_offline(self, tmp_path: Path) -> None:
        """The image's judge can't be written, and nothing leaves."""
        config = SandboxConfig.of(
            SandboxRuntime.DOCKER, _project(tmp_path), _install(tmp_path)
        )
        argv = self._argv(config)
        assert "--read-only" in argv
        assert argv[argv.index("--network") + 1] == "none"
        assert config.settings is None

    def test_only_the_project_is_mounted(self, tmp_path: Path) -> None:
        """Every mount is the project, or a read-only place inside it."""
        project = _project(tmp_path)
        config = SandboxConfig.of(SandboxRuntime.DOCKER, project, _install(tmp_path))
        argv = self._argv(config)
        mounts = [argv[i + 1] for i, word in enumerate(argv) if word == "--volume"]
        assert mounts == [f"{project.resolve()}:{project.resolve()}"]

    def test_a_venv_inside_the_project_is_mounted_read_only(
        self, tmp_path: Path
    ) -> None:
        """The host runs what is in it, so the container can't change it."""
        project = _project(tmp_path)
        install = _install(project)
        install.prefix.mkdir()
        config = SandboxConfig.of(SandboxRuntime.DOCKER, project, install)
        argv = self._argv(config)
        venv = install.prefix
        assert f"{venv}:{venv}:ro" in argv

    def test_it_runs_this_versions_image(self, tmp_path: Path) -> None:
        """The image is named for the miri that printed the line."""
        project = _project(tmp_path)
        config = SandboxConfig.of(SandboxRuntime.DOCKER, project, _install(tmp_path))
        argv = self._argv(config)
        image = f"miri-py:{package_version()}"
        assert config.image == image
        assert argv[argv.index(image) + 1 :] == [
            "miri",
            "serve",
            "-C",
            str(project.resolve()),
        ]

    def test_it_says_which_commands_lose_their_network(self, tmp_path: Path) -> None:
        """docker can't allow one host, so the limit names what can't run."""
        config = SandboxConfig.of(
            SandboxRuntime.DOCKER, _project(tmp_path), _install(tmp_path)
        )
        assert any(COMMAND_BUILD in limit for limit in config.limits)


@pytest.mark.unit
@pytest.mark.cli
class TestTheFlag:
    """`--sandbox` on `miri serve`."""

    @pytest.mark.parametrize("runtime", [runtime.value for runtime in SandboxRuntime])
    def test_the_json_carries_the_profile(self, runtime: str, tmp_path: Path) -> None:
        """`--json` prints the payload for the runtime asked for.

        Args:
            runtime: The runtime.
            tmp_path: The project.
        """
        result = CliRunner().invoke(
            miri,
            [
                "--json",
                "serve",
                "--print-config",
                "--sandbox",
                runtime,
                "-C",
                str(tmp_path),
            ],
        )
        answer = json.loads(result.stdout)
        assert answer["ok"] is True
        assert answer["runtime"] == runtime
        assert answer["profile"]["tool"] == "miri"
        assert answer["client"]["project"] == str(tmp_path.resolve())

    def test_the_text_says_where_to_save_srts_settings(self, tmp_path: Path) -> None:
        """A person reads the profile, the file to save and the line to run."""
        result = CliRunner().invoke(
            miri, ["serve", "--print-config", "--sandbox", "srt", "-C", str(tmp_path)]
        )
        assert result.exit_code == 0
        assert "Save srt's settings to" in result.stdout
        assert "claude mcp add miri-producer -- srt --settings" in result.stdout

    def test_it_needs_print_config(self, tmp_path: Path) -> None:
        """Serving under a sandbox is the client's to start, not miri's."""
        result = CliRunner().invoke(
            miri, ["--json", "serve", "--sandbox", "srt", "-C", str(tmp_path)]
        )
        assert result.exit_code == USAGE_EXIT
        assert "--print-config" in json.loads(result.stdout)["error"]["message"]

    def test_it_does_not_apply_over_http(self) -> None:
        """The printed config starts a stdio server."""
        result = CliRunner().invoke(
            miri,
            ["--json", "serve", "--http", "--print-config", "--sandbox", "docker"],
        )
        assert result.exit_code == USAGE_EXIT
        assert "--http" in json.loads(result.stdout)["error"]["message"]

    def test_an_unknown_runtime_is_refused(self) -> None:
        """Only the runtimes miri can print a profile for."""
        result = CliRunner().invoke(
            miri, ["--json", "serve", "--print-config", "--sandbox", "firejail"]
        )
        assert result.exit_code == USAGE_EXIT
