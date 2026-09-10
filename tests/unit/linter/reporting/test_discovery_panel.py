"""The wheel-discovery panel, which never printed.

`_render_wheel_discovery` guarded its whole detail section on
`isinstance(wheel_discovery, dict)`. The value is a
`WheelDiscoverySummary` model, so that was false on every run and the
wheel path, the package identity and the missing-dist-info red flag were
all skipped silently.

The block also read `error` and `cleanup_needed`, which are not fields
on the summary — leftovers from a dict shape it stopped being.
"""

from __future__ import annotations

import pytest

from miri_py.linter.discovery_policy import WheelDiscoverySummary


def _render(summary: WheelDiscoverySummary, source: str) -> list[str]:
    """The lines the panel produces for one summary.

    Args:
        summary: The discovery summary to render.
        source: How the wheel was obtained.

    Returns:
        The rendered lines.
    """
    from rich.console import Console

    from miri_py.linter.reporting.enhanced_console import EnhancedConsoleReporter

    reporter = EnhancedConsoleReporter(Console(record=True, width=100))
    layer = type(
        "Layer",
        (),
        {"wheel_discovery_result": summary, "wheel_source": source},
    )()
    return reporter._render_wheel_discovery_results(layer)


@pytest.fixture
def summary() -> WheelDiscoverySummary:
    """A discovery summary with everything populated.

    Returns:
        The summary under test.
    """
    return WheelDiscoverySummary(
        wheel_path="/tmp/demo-1.0-py3-none-any.whl",
        source="cache",
        package_name="demo",
        package_version="1.0",
        dist_info_missing=False,
        dist_info_path="demo-1.0.dist-info",
    )


class TestSummaryIsNotADict:
    """Why the panel was empty."""

    def test_the_summary_is_a_model(self, summary: WheelDiscoverySummary) -> None:
        """The guard that stood there can never be true."""
        assert not isinstance(summary, dict)

    def test_the_fields_the_panel_needs_exist(
        self, summary: WheelDiscoverySummary
    ) -> None:
        """Everything the dead block wanted is on the model."""
        assert summary.wheel_path
        assert summary.package_name
        assert summary.package_version
        assert summary.dist_info_missing is False

    @pytest.mark.parametrize("absent", ["error", "cleanup_needed"])
    def test_fields_the_dead_block_invented(self, absent: str) -> None:
        """Two keys it read are not fields at all.

        Reading them as attributes would raise; they were carried over
        from an earlier dict shape.
        """
        assert absent not in WheelDiscoverySummary.model_fields


class TestPanelRenders:
    """What the panel now shows."""

    def test_details_reach_the_output(self, summary: WheelDiscoverySummary) -> None:
        """The wheel path and package identity are printed."""
        lines = _render(summary, "cache")
        text = "\n".join(lines)

        assert "demo" in text
        assert "1.0" in text
        assert "dist-info" in text
        assert "Wheel Path" in text

    def test_missing_dist_info_raises_the_flag(self) -> None:
        """The red flag is the reason this panel exists."""
        summary = WheelDiscoverySummary(
            wheel_path="/tmp/x.whl",
            source="download",
            package_name="x",
            package_version="2.0",
            dist_info_missing=True,
        )

        assert "RED FLAG" in "\n".join(_render(summary, "download"))
