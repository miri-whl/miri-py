"""The command line records answer questions about themselves.

`DescribeConfig` says what a command or a flag does, an `OsvEvent` what it
does to a version, a `GitHubAsset` whether the token may go to it, and a
`Marked` surface whether it is deprecated and may run bare.
"""

from __future__ import annotations

import pytest
from packaging.version import Version

from miri_framework.cli.describe import UNKNOWN_VERSION, DescribeConfig
from miri_framework.cli.distribution import GitHubAsset, OsvEvent
from miri_framework.cli_checks.surfaces import Marked
from miri_framework.operators.described import (
    DescribedCommand,
    DescribedFlag,
    Lifecycle,
    LifecycleStatus,
)

SAFE = DescribedCommand(
    name="get", mutating=False, destructive=False, open_world=False, uses_model=False
)
DEPRECATED = Lifecycle(status=LifecycleStatus.DEPRECATED, deprecated_since="1.4.0")


def no_version() -> str:
    """A version source that fails.

    Raises:
        RuntimeError: Always.
    """
    raise RuntimeError("no metadata")


@pytest.mark.unit
class TestDescribeConfig:
    """Which list a command or a flag is on."""

    CONFIG = DescribeConfig(
        destructive_flags=frozenset({"--execute"}),
        open_world_flags=frozenset({"--fetch"}),
        destructive_commands=frozenset({"build"}),
        mutating_commands=frozenset({"init"}),
        open_world_commands=frozenset({"check-update"}),
        model_commands=frozenset({"review"}),
        error_codes={"build": frozenset({"BUILD_FAILED"})},
        shared_error_codes=frozenset({"VALIDATION"}),
    )

    def test_a_flag_is_read_from_its_own_lists(self) -> None:
        """Each flag question reads one list and no other."""
        assert self.CONFIG.destroys_with("--execute")
        assert not self.CONFIG.destroys_with("--fetch")
        assert self.CONFIG.reaches_out_with("--fetch")
        assert not self.CONFIG.reaches_out_with("--execute")

    def test_a_command_is_read_from_its_own_lists(self) -> None:
        """Each command question is true for the one command on its list."""
        commands = ("build", "init", "check-update", "review")
        config = self.CONFIG

        assert [name for name in commands if config.destroys(name)] == ["build"]
        assert [name for name in commands if config.writes(name)] == ["init"]
        assert [name for name in commands if config.reaches_out(name)] == [
            "check-update"
        ]
        assert [name for name in commands if config.calls_a_model(name)] == ["review"]

    def test_a_command_raises_its_own_codes_and_the_shared_ones(self) -> None:
        """A command with no codes of its own still raises the shared ones."""
        assert self.CONFIG.codes_of("build") == ["BUILD_FAILED", "VALIDATION"]
        assert self.CONFIG.codes_of("init") == ["VALIDATION"]

    def test_a_version_source_that_fails_reads_as_unknown(self) -> None:
        """The document is still built when the version can't be read."""
        assert DescribeConfig(version_provider=lambda: "1.2").version() == "1.2"
        assert DescribeConfig(version_provider=no_version).version() == UNKNOWN_VERSION


@pytest.mark.unit
class TestOsvEvent:
    """What one event does to a version."""

    @pytest.mark.parametrize(
        ("event", "version", "before", "after"),
        [
            (OsvEvent(introduced="1.0"), "1.0", False, True),
            (OsvEvent(introduced="1.0"), "0.9", False, False),
            (OsvEvent(fixed="1.0"), "1.0", True, False),
            (OsvEvent(fixed="1.0"), "0.9", True, True),
            (OsvEvent(last_affected="1.0"), "1.0", True, True),
            (OsvEvent(last_affected="1.0"), "1.1", True, False),
        ],
    )
    def test_the_bound_belongs_to_the_side_osv_says(
        self, event: OsvEvent, version: str, before: bool, after: bool
    ) -> None:
        """`fixed` excludes its own version and `last_affected` includes it."""
        assert event.leaves_affected(Version(version), before) is after

    def test_an_event_that_names_nothing_sorts_first(self) -> None:
        """An empty event sits at OSV's earliest version."""
        assert OsvEvent().position() == Version("0")
        assert OsvEvent(fixed="1.2").position() == Version("1.2")


@pytest.mark.unit
@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://api.github.com/repos/o/r/releases/assets/1", True),
        ("https://api.github.com.example.com/x", False),
        ("http://api.github.com/x", False),
        ("https://objects.example.com/x", False),
        ("", False),
    ],
)
def test_only_the_api_host_may_have_the_token(url: str, expected: bool) -> None:
    """A host that merely starts like the API's is not the API."""
    assert GitHubAsset(name="f.zip", url=url).served_by_the_api() is expected


@pytest.mark.unit
class TestMarked:
    """What a surface says about itself."""

    def test_a_safe_command_runs_bare_until_a_flag_changes_something(self) -> None:
        """A flag that writes takes the permission away."""
        plain = DescribedFlag(name="--wide")
        writes = DescribedFlag(name="--output", mutating=True)

        assert Marked(("get",), SAFE).runs_bare()
        assert Marked(("get",), SAFE, plain).runs_bare()
        assert not Marked(("get",), SAFE, writes).runs_bare()

    def test_a_command_that_declares_nothing_does_not_run_bare(self) -> None:
        """An unanswered mark is not a no."""
        assert not Marked(("get",), DescribedCommand(name="get")).runs_bare()

    def test_a_flags_own_block_decides(self) -> None:
        """A deprecated flag leaves its command as it was."""
        old = DescribedFlag(name="--old", lifecycle=DEPRECATED)
        flag, command = Marked(("get",), SAFE, old), Marked(("get",), SAFE)

        assert flag.is_deprecated()
        assert flag.deprecated_since == "1.4.0"
        assert not flag.is_command()
        assert command.is_command()
        assert not command.is_deprecated()
        assert command.deprecated_since is None
