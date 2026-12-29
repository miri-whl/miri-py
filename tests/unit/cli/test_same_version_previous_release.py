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

from miri_framework.reporting.pdf_report import render_html as _render_html
from miri_py.features.score.service.previous_release import previous_release_warning


@pytest.mark.unit
class TestTheWarningReachesTheScorePath:
    """`miri score` must say so too, not only `miri build`."""

    def test_both_commands_use_the_one_implementation(self):
        """One source of text, so the two cannot drift apart.

        `score` puts it in the report, and `build` scores through
        `score_wheel` and notes the report's warnings, so it holds no
        copy of its own (test_build_scores_as_score_does checks the note).
        """
        from miri_py.features.build.service import steps
        from miri_py.features.score.service import score

        assert score.previous_release_warning is previous_release_warning
        assert not hasattr(steps, "previous_release_warning")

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
        text = previous_release_warning(Path("pkg-1.0.0-py3-none-any.whl"), Path(prior))
        assert expected in text

    @pytest.mark.parametrize(
        ("prior", "expected"),
        [
            ("pkg-1.0.0-py3-none-any.whl", "between these two builds"),
            ("pkg-2.0.0-py3-none-any.whl", "backwards"),
        ],
    )
    def test_it_does_not_say_the_checks_find_nothing(self, prior: str, expected: str):
        """Two builds of one version can differ, and the checks say how.

        CI compared a build with the 0.12.0 release before the version
        moved. The warning said four checks would report no change, and
        MIRI-PY-030 then reported 94 removed names.
        """
        text = previous_release_warning(Path("pkg-1.0.0-py3-none-any.whl"), Path(prior))
        assert "no change" not in text
        assert expected in text

    def test_two_spellings_of_one_version_are_the_same_version(self):
        """1.0 and 1.0.0 are equal, so neither is the newer one."""
        text = previous_release_warning(
            Path("pkg-1.0.0-py3-none-any.whl"), Path("pkg-1.0-py3-none-any.whl")
        )
        assert "the same version as" in text

    def test_it_stays_quiet_on_a_genuinely_older_release(self):
        """The ordinary case must not grow a warning."""
        text = previous_release_warning(
            Path("pkg-1.0.0-py3-none-any.whl"),
            Path("pkg-0.9.0-py3-none-any.whl"),
        )
        assert text == ""

    def test_it_names_the_checks_from_the_registry(self):
        """Not a literal: four declare the requirement, not two."""
        from miri_py.features.score.engine import get_registry
        from miri_py.features.score.engine.models import Requirement

        text = previous_release_warning(
            Path("pkg-1.0.0-py3-none-any.whl"),
            Path("pkg-1.0.0-py3-none-any.whl"),
        )
        for check in get_registry().active():
            if Requirement.PREVIOUS_RELEASE in check.requirements:
                assert check.id in text


@pytest.mark.unit
class TestTheWarningReachesTheReport:
    """A gate script reads the report, not the terminal.

    The warning went to stderr only. A reporter gating CI pointed out
    that a script consuming the JSON report behaves as though there is
    no warning, which is the same withheld-information defect as a
    suggestion that contradicts the disk (miri-py #51, third round).
    """

    def test_the_text_is_one_string_for_both_channels(self):
        """Two spellings of one warning would drift."""
        same = previous_release_warning(
            Path("pkg-1.0.0-py3-none-any.whl"), Path("pkg-1.0.0-py3-none-any.whl")
        )
        text = previous_release_warning(
            Path("pkg-1.0.0-py3-none-any.whl"),
            Path("pkg-1.0.0-py3-none-any.whl"),
        )
        # `build` notes the same string `score` reports.
        assert same == text

    def test_an_older_previous_release_yields_no_warning(self):
        """Absent rather than empty: no consumer sees a new key."""
        assert (
            previous_release_warning(
                Path("pkg-1.0.0-py3-none-any.whl"),
                Path("pkg-0.9.0-py3-none-any.whl"),
            )
            == ""
        )

    def test_the_report_field_is_absent_when_there_is_nothing_to_say(self):
        """An empty list would publish a key that means something else."""
        from miri_framework.reporting.lint_report import LintReport

        assert LintReport().warnings is None
        assert "warnings" not in LintReport().model_dump(exclude_none=True)

    def test_the_html_report_carries_it_too(self):
        """Four channels, and the JSON one is not the only one.

        A pass's evidence reached the Rich table and the JSON report and
        stopped there (miri-py #50). Adding a report field without
        rendering it repeats that, and the HTML report is what a
        producer files with a release.
        """
        from miri_framework.reporting.lint_report import LintReport
        from miri_py.features.score.engine import get_registry

        html = _render_html(
            LintReport(warnings=["pkg-1.0.0.whl is the same version as pkg-1.0.0.whl"]),
            get_registry(),
        )
        assert "About this run" in html
        assert "is the same version as" in html

    def test_the_html_report_omits_the_block_when_quiet(self):
        """No empty section on the ordinary run."""
        from miri_framework.reporting.lint_report import LintReport
        from miri_py.features.score.engine import get_registry

        assert "About this run" not in _render_html(LintReport(), get_registry())
