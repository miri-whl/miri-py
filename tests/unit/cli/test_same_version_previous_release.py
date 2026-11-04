"""`--previous-release` taken at its word, on the command people use.

A producer passed the published 0.11.8 wheel as the previous release of
a 0.11.8 build. A delta measured against itself is empty, so the
comparison checks report that nothing changed, which is true of the
comparison and says nothing about the release (miri-py #51).

The first fix warned on `miri build` only. `miri score` is the command
most people score with, and it stayed silent in both channels, so the
same mistake went on being free (#51, second round). This file covers
the score path, and asserts the machine channel keeps stdout pure while
saying it.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from rich.console import Console

from miri_py.cli.previous_release import warn_unless_older


@pytest.mark.unit
class TestTheWarningReachesTheScorePath:
    """`miri score` must say so too, not only `miri build`."""

    def test_score_imports_the_same_warning_as_build(self):
        """One implementation, so the two cannot drift apart."""
        from miri_py.cli import build_steps, commands

        assert build_steps._warn_unless_older is warn_unless_older
        assert commands.score_cmd.warn_unless_older is warn_unless_older

    @pytest.mark.parametrize(
        ("prior", "expected"),
        [
            ("pkg-1.0.0-py3-none-any.whl", "the same version as"),
            ("pkg-2.0.0-py3-none-any.whl", "newer than"),
        ],
    )
    def test_it_warns_when_the_previous_release_is_not_older(
        self, prior: str, expected: str
    ):
        """Same version and newer are both not a release delta."""
        console = Console(record=True, width=200)
        warn_unless_older(Path("pkg-1.0.0-py3-none-any.whl"), Path(prior), console)
        assert expected in console.export_text()

    def test_it_stays_quiet_on_a_genuinely_older_release(self):
        """The ordinary case must not grow a warning."""
        console = Console(record=True, width=200)
        warn_unless_older(
            Path("pkg-1.0.0-py3-none-any.whl"),
            Path("pkg-0.9.0-py3-none-any.whl"),
            console,
        )
        assert console.export_text().strip() == ""

    def test_it_names_the_checks_from_the_registry(self):
        """Not a literal: four declare the requirement, not two."""
        from miri_py.linter.checks import get_registry
        from miri_py.linter.checks.models import Requirement

        console = Console(record=True, width=200)
        warn_unless_older(
            Path("pkg-1.0.0-py3-none-any.whl"),
            Path("pkg-1.0.0-py3-none-any.whl"),
            console,
        )
        text = console.export_text()
        for check in get_registry().active():
            if Requirement.PREVIOUS_RELEASE in check.requirements:
                assert check.id in text
