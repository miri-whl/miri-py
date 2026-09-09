"""Wheel-discovery decisions, owned rather than assembled at call sites.

`MIRILinter.validate` took three parameters that only ever travelled
together — wheel_mode, download_wheel, wheel_cache_dir — and built four
separate decisions from them inline:

    if package_info.is_installed and not wheel_mode.skips_discovery:
        download_enabled = download_wheel or wheel_mode.allows_download
        ...
        if wheel_mode.requires_wheel and (
            not result or not result.wheel_path
        ):

Typing wheel_mode as an enum fixed the vocabulary and left the decisions
outside. A caller still had to know that downloading can be enabled two
independent ways, and that "required but missing" means a null result OR
a result carrying no path.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from miri_py.linter.constants.validation import PackageType, WheelDiscoveryMode
from miri_py.linter.discovery_policy import ProvidedWheel, WheelDiscoveryPolicy
from miri_py.linter.models.results import PackageInfo


def _package(kind: PackageType) -> PackageInfo:
    """A PackageInfo of one kind.

    Args:
        kind: What was detected.

    Returns:
        The info.
    """
    return PackageInfo(
        name="p", version="1.0", path=Path("/x"), package_type=kind, size_bytes=1
    )


class TestWhenDiscoveryRuns:
    """Discovery is for installed distributions, and only some modes."""

    @pytest.mark.unit
    @pytest.mark.parametrize(
        ("kind", "expected"),
        [
            (PackageType.INSTALLED, True),
            (PackageType.WHEEL, False),
            (PackageType.SOURCE, False),
        ],
    )
    def test_only_an_installed_package_needs_a_wheel_found(
        self, kind: PackageType, expected: bool
    ) -> None:
        """A wheel on disk is already the artifact; a source tree has none."""
        assert WheelDiscoveryPolicy().applies_to(_package(kind)) is expected

    @pytest.mark.unit
    def test_skip_declines_even_for_an_installed_package(self) -> None:
        policy = WheelDiscoveryPolicy(mode=WheelDiscoveryMode.SKIP)

        assert policy.applies_to(_package(PackageType.INSTALLED)) is False


class TestTheTwoWaysToEnableDownload:
    """A caller could set either, and had to check both."""

    @pytest.mark.unit
    def test_the_mode_enables_it(self) -> None:
        assert WheelDiscoveryPolicy(mode=WheelDiscoveryMode.DOWNLOAD).allows_download

    @pytest.mark.unit
    def test_the_separate_flag_also_enables_it(self) -> None:
        """The flag is independent of the mode.

        Checking only the mode was a live possibility for any caller
        reading one line and not the other.
        """
        assert WheelDiscoveryPolicy(download_requested=True).allows_download

    @pytest.mark.unit
    def test_neither_means_no(self) -> None:
        assert not WheelDiscoveryPolicy().allows_download


class TestWhenAMissingWheelIsAFailure:
    """Only REQUIRED. Everything else degrades."""

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "mode",
        [WheelDiscoveryMode.AUTO, WheelDiscoveryMode.SKIP, WheelDiscoveryMode.DOWNLOAD],
    )
    def test_other_modes_accept_no_wheel(self, mode: WheelDiscoveryMode) -> None:
        assert WheelDiscoveryPolicy(mode=mode).is_unsatisfied_by(None) is False

    @pytest.mark.unit
    def test_required_rejects_a_null_result(self) -> None:
        policy = WheelDiscoveryPolicy(mode=WheelDiscoveryMode.REQUIRED)

        assert policy.is_unsatisfied_by(None) is True

    @pytest.mark.unit
    def test_required_rejects_a_result_carrying_no_path(self) -> None:
        """The second half of the condition, easy to write only half of."""
        policy = WheelDiscoveryPolicy(mode=WheelDiscoveryMode.REQUIRED)
        empty = ProvidedWheel(wheel_path="")

        assert policy.is_unsatisfied_by(empty) is True

    @pytest.mark.unit
    def test_required_accepts_a_result_with_a_path(self) -> None:
        policy = WheelDiscoveryPolicy(mode=WheelDiscoveryMode.REQUIRED)
        found = ProvidedWheel(wheel_path="/tmp/p-1.0-py3-none-any.whl")

        assert policy.is_unsatisfied_by(found) is False

    @pytest.mark.unit
    def test_a_result_that_explains_itself_is_quoted(self) -> None:
        assert "no index" in WheelDiscoveryPolicy.failure_reason(
            ProvidedWheel(error="no index")
        )

    @pytest.mark.unit
    def test_a_result_that_says_nothing_gets_a_stand_in(self) -> None:
        """Discovery returning None must not produce an empty message."""
        assert WheelDiscoveryPolicy.failure_reason(None)


class TestProvidedWheel:
    """The type that replaced a class built with `type(...)` at runtime."""

    @pytest.mark.unit
    def test_it_describes_the_wheel_it_was_handed(self) -> None:
        provided = ProvidedWheel.at(
            Path("/tmp/p-1.0-py3-none-any.whl"), _package(PackageType.WHEEL)
        )

        assert provided.wheel_path.endswith("p-1.0-py3-none-any.whl")
        assert provided.package_name == "p"
        assert provided.source == "provided"
        assert provided.error is None

    @pytest.mark.unit
    def test_the_summary_is_derived_not_restated(self) -> None:
        """Five of these fields were written out a second time as a dict.

        The same facts spelled three ways in twenty lines, with nothing
        keeping them in step.
        """
        provided = ProvidedWheel.at(
            Path("/tmp/p-1.0-py3-none-any.whl"), _package(PackageType.WHEEL)
        )
        summary = provided.summary()

        assert summary["wheel_path"] == provided.wheel_path
        assert summary["package_name"] == provided.package_name
        assert summary["source"] == provided.source
