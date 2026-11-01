"""The exit codes are a published contract now.

`docs/guides/check-before-you-push.md` prints them as a table, and
`.pre-commit-hooks.yaml` ships two hooks whose entire behaviour is
"exit 1 when it fails". A change to any of these three codes breaks a
consumer's commit or push, in their repository, where we never see it.

`miri score` already had exit-code tests. `miri validate` and
`miri build --verify` did not, and they are the two the hooks run.

The gate flags are here too, because they are the same contract: the
no-flag default has to keep meaning what every existing invocation,
CI pin and documented example assumes it means.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

import pytest
from click.testing import CliRunner

from miri_py.cli.main import miri
from tests.unit.cli.test_score import silver_wheel

#: Exit codes the guides publish.
OK: Final[int] = 0
FOUND_WANTING: Final[int] = 1
USAGE: Final[int] = 2


def _project(root: Path) -> Path:
    """A minimal importable package, with no MIRI configuration.

    Args:
        root: The directory to build it in.

    Returns:
        The project root.
    """
    package = root / "mypkg"
    package.mkdir(parents=True, exist_ok=True)
    (package / "__init__.py").write_text('"""A package."""\n')
    (root / "pyproject.toml").write_text(
        '[project]\nname = "mypkg"\nversion = "0.1.0"\n' 'requires-python = ">=3.11"\n'
    )
    return root


@pytest.mark.unit
@pytest.mark.cli
class TestValidateExitCodes:
    """`miri-validate` is a published hook; this is what it returns."""

    def test_a_project_without_miri_configuration_exits_one(
        self, tmp_path: Path
    ) -> None:
        """What a reader sees on their first commit after adding the hook."""
        result = CliRunner().invoke(miri, ["validate", str(_project(tmp_path))])

        assert result.exit_code == FOUND_WANTING

    def test_a_path_that_does_not_exist_exits_two(self) -> None:
        """A bad path is a usage error, never a verdict on a package."""
        result = CliRunner().invoke(miri, ["validate", "/nonexistent/project"])

        assert result.exit_code == USAGE

    def test_the_two_codes_are_distinguishable(self, tmp_path: Path) -> None:
        """The property, not the numbers.

        A hook that cannot tell "your package is wrong" from "you typed
        the path wrong" reports the second as the first, and the reader
        goes looking for a defect that is not there.
        """
        wrong_package = CliRunner().invoke(miri, ["validate", str(_project(tmp_path))])
        wrong_path = CliRunner().invoke(miri, ["validate", "/nonexistent/project"])

        assert wrong_package.exit_code != wrong_path.exit_code


@pytest.mark.unit
@pytest.mark.cli
class TestScoreGateDefault:
    """The no-flag default must not move."""

    def test_the_default_gate_is_the_must_gate(self, tmp_path: Path) -> None:
        """Every CI pin and documented example rests on this.

        The fixture fails no MUST and is UNDETERMINED offline, which the
        standard calls the correct answer rather than a defect. Exit 0
        is therefore what "no MUST failed" means, and adding gate flags
        must not have changed it.
        """
        result = CliRunner().invoke(miri, ["score", str(silver_wheel(tmp_path))])

        assert result.exit_code == OK


@pytest.mark.unit
@pytest.mark.cli
class TestFailOn:
    """`--fail-on should` holds a line above the MUST gate."""

    def test_must_is_the_default_and_matches_no_flag(self, tmp_path: Path) -> None:
        """Spelling the default out loud changes nothing."""
        wheel = silver_wheel(tmp_path)

        implicit = CliRunner().invoke(miri, ["score", str(wheel)])
        explicit = CliRunner().invoke(miri, ["score", str(wheel), "--fail-on", "must"])

        assert implicit.exit_code == explicit.exit_code

    def test_an_unknown_level_is_refused(self, tmp_path: Path) -> None:
        """Click rejects it rather than silently gating on nothing."""
        result = CliRunner().invoke(
            miri, ["score", str(silver_wheel(tmp_path)), "--fail-on", "critical"]
        )

        assert result.exit_code == USAGE


@pytest.mark.unit
@pytest.mark.cli
class TestFailUnder:
    """A floor on a score whose denominator moved is not a floor."""

    def test_a_floor_is_refused_on_an_undetermined_verdict(
        self, tmp_path: Path
    ) -> None:
        """The trap the flag exists to avoid.

        Conformance is a percentage of what this run could assess. With
        MUSTs unassessed the denominator shrinks, so a wheel can read
        high while most of the checklist went unmeasured. Refusing is
        the difference between a floor and a flattering number.
        """
        result = CliRunner().invoke(
            miri, ["score", str(silver_wheel(tmp_path)), "--fail-under", "95"]
        )

        assert result.exit_code == USAGE
        assert "UNDETERMINED" in result.output

    def test_the_refusal_names_the_denominator(self, tmp_path: Path) -> None:
        """ "98 is below 95" sends nobody anywhere.

        The message has to say how much went unassessed, because that is
        the thing the reader has to change.
        """
        result = CliRunner().invoke(
            miri, ["score", str(silver_wheel(tmp_path)), "--fail-under", "95"]
        )

        assert "assessed points" in result.output
        assert "--allow-undetermined" in result.output

    def test_the_opt_out_lets_the_floor_run(self, tmp_path: Path) -> None:
        """A floor of zero passes anything that did not fail a MUST."""
        result = CliRunner().invoke(
            miri,
            [
                "score",
                str(silver_wheel(tmp_path)),
                "--fail-under",
                "0",
                "--allow-undetermined",
            ],
        )

        assert result.exit_code == OK

    def test_a_floor_above_the_score_fails(self, tmp_path: Path) -> None:
        """The fixture scores 98 offline, so a floor of 100 is above it.

        Stated rather than assumed: if the fixture ever reaches 100 this
        fails loudly, which is the right outcome for a test whose point
        is that the floor bites.
        """
        result = CliRunner().invoke(
            miri,
            [
                "score",
                str(silver_wheel(tmp_path)),
                "--fail-under",
                "100",
                "--allow-undetermined",
            ],
        )

        assert result.exit_code == FOUND_WANTING

    def test_a_floor_outside_the_scale_is_refused(self, tmp_path: Path) -> None:
        """Conformance is a percentage; 150 is not a floor on one."""
        result = CliRunner().invoke(
            miri, ["score", str(silver_wheel(tmp_path)), "--fail-under", "150"]
        )

        assert result.exit_code == USAGE


@pytest.mark.unit
@pytest.mark.cli
@pytest.mark.slow
class TestBuildVerifyExitCodes:
    """`miri-verify-wheel` is the push hook; this is what it returns.

    Marked slow because it builds a wheel, which is the same reason the
    hook sits on `pre-push` rather than on every commit.
    """

    def test_a_project_failing_musts_exits_one(self, tmp_path: Path) -> None:
        """What blocks the push, and the whole point of the hook."""
        result = CliRunner().invoke(
            miri,
            [
                "build",
                "--verify",
                "--project-path",
                str(_project(tmp_path)),
                "--output-dir",
                str(tmp_path / "dist"),
            ],
        )

        assert result.exit_code == FOUND_WANTING

    def test_the_wheel_is_written_even_when_verification_fails(
        self, tmp_path: Path
    ) -> None:
        """The guide promises this, so a reader can score the artifact.

        Deleting it on failure would leave a maintainer with an exit
        code and nothing to open, and the report recipe in the guide
        would point at a path that is not there.
        """
        dist = tmp_path / "dist"

        CliRunner().invoke(
            miri,
            [
                "build",
                "--verify",
                "--project-path",
                str(_project(tmp_path)),
                "--output-dir",
                str(dist),
            ],
        )

        assert list(dist.glob("*.whl")), "no wheel to inspect after a failed verify"
