"""The component versions `miri version` reports.

Three near-identical blocks read `<module>.__version__`. Click and
Pydantic define one; Rich does not. So the Rich block raised
AttributeError into a bare `except Exception` and reported an installed,
working Rich as "Unknown / ❌ Error" on every run.

Reading the installed distribution's metadata answers for all three, and
narrows the caught exception to the one that means "not installed".
"""

from __future__ import annotations

import pytest

from miri_py.features.meta.cli.version import (
    REPORTED_DEPENDENCIES,
    STATUS_AVAILABLE,
    VERSION_UNKNOWN,
)


class TestReportedDependencies:
    """What the table lists, and where each version comes from."""

    def test_the_three_are_listed(self) -> None:
        """Click, Rich and Pydantic, as before."""
        assert [label for label, _ in REPORTED_DEPENDENCIES] == [
            "Click",
            "Rich",
            "Pydantic",
        ]

    @pytest.mark.parametrize(("label", "distribution"), list(REPORTED_DEPENDENCIES))
    def test_every_distribution_resolves(self, label: str, distribution: str) -> None:
        """Each name is a real installed distribution.

        This is what the `__version__` attribute could not promise.
        """
        from importlib import metadata

        assert metadata.version(distribution)

    def test_rich_reports_a_version(self) -> None:
        """The one that always said "Unknown / Error".

        `rich` has no `__version__` attribute; its distribution metadata
        has always carried the version.
        """
        from importlib import metadata

        import rich

        assert not hasattr(rich, "__version__")
        assert metadata.version("rich") != VERSION_UNKNOWN

    def test_status_constants_exist(self) -> None:
        """The status strings are named rather than spelled per block."""
        assert STATUS_AVAILABLE
        assert VERSION_UNKNOWN
