"""`miri build --verify` has to FAIL, and these are the ways it did not.

Reported from the field as miri-py #43, against the v0.8.0 release, on
the exact command `docs/guides/check-before-you-push.md` recommends for
a project that does not sit at the repository root.

The suite was green through all of it, and the reason is visible in its
own numbers: at the time this file was written there were 58 assertions
of `exit_code == 0` and one of `exit_code == 1`, and that one was about
`miri score`. A gate whose entire purpose is to fail had no test that
it ever failed. Every build test also used pytest's `tmp_path`, which
is absolute, so a defect that only appears under a RELATIVE argument
could not be reached from this suite at all.

Two distinct defects hid behind that, and both are tested here.

1. The build backend runs with `cwd=project_path` and is handed
   `--outdir`. A relative `--output-dir` was therefore resolved by the
   CHILD against the project rather than by us against the caller's
   directory, so `miri build --project-path p` wrote `p/p/dist` while
   this process looked in `p/dist`.

2. `must_failures` is empty both when every MUST passed and when there
   was no wheel to ask. Only the first is a success. Finding nothing
   and reporting "Wheel verified" is how a non-conforming wheel exited
   0.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

import pytest
from click.testing import CliRunner

from miri_py.cli.main import miri

#: A package with no `agent-metadata/`, so MIRI-PY-006 — a MUST — fails.
#: The point of the fixture is that `--verify` must notice.
PYPROJECT: Final[str] = """[build-system]
requires = ["setuptools>=69"]
build-backend = "setuptools.build_meta"

[project]
name = "badpkg"
version = "1.0.0"
description = "Ships no agent metadata, so a MUST fails."
requires-python = ">=3.11"

[tool.setuptools]
package-dir = {"" = "src"}
packages = ["badpkg"]
"""

SOURCE: Final[str] = '''"""Bad."""


def thing() -> int:
    """Thing.

    Returns:
        One.
    """
    return 1
'''


def _project(root: Path, name: str = "proj") -> Path:
    """Write a buildable package that fails a MUST.

    Args:
        root: Where to put it.
        name: The directory name, which is also what a relative
            `--project-path` would say.

    Returns:
        The project directory.
    """
    project = root / name
    (project / "src" / "badpkg").mkdir(parents=True)
    (project / "pyproject.toml").write_text(PYPROJECT)
    (project / "src" / "badpkg" / "__init__.py").write_text(SOURCE)
    return project


@pytest.mark.unit
@pytest.mark.slow
class TestTheGateFailsOnARelativePath:
    """#43: the recommended hook form, on a wheel that fails a MUST."""

    def test_a_relative_project_path_still_fails_the_build(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The reported defect, end to end.

        Run from the parent with a relative `--project-path`, which is
        what a pre-push hook does when the project is below the repo
        root. This exited 0 and printed "Wheel verified".
        """
        _project(tmp_path)
        monkeypatch.chdir(tmp_path)

        result = CliRunner().invoke(
            miri,
            ["build", "--verify", "--no-generate-metadata", "--project-path", "proj"],
        )

        assert result.exit_code == 1, result.output

    def test_the_wheel_lands_where_the_report_says(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The cause, asserted separately from the symptom.

        `proj/proj/dist` is not a worse place for a wheel; it is a
        place nothing else looks, which is what turned a path bug into
        a silent pass.
        """
        project = _project(tmp_path)
        monkeypatch.chdir(tmp_path)

        CliRunner().invoke(
            miri,
            ["build", "--verify", "--no-generate-metadata", "--project-path", "proj"],
        )

        assert list((project / "dist").glob("*.whl")), "no wheel in proj/dist"
        assert not (project / "proj").exists(), "the output path doubled"

    def test_an_absolute_path_behaves_the_same(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The control, and the reason the defect survived review.

        Absolute paths always worked, and every test in this suite used
        `tmp_path`, which is absolute. The two forms have to agree.
        """
        project = _project(tmp_path)
        monkeypatch.chdir(tmp_path)

        result = CliRunner().invoke(
            miri,
            [
                "build",
                "--verify",
                "--no-generate-metadata",
                "--project-path",
                str(project),
            ],
        )

        assert result.exit_code == 1, result.output


@pytest.mark.unit
@pytest.mark.slow
class TestAGateThatAssessedNothingIsNotAPass:
    """#43's second half, which no path fix on its own would cover."""

    def test_verify_fails_when_no_wheel_was_built(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """`must_failures` is empty for two different reasons.

        Every MUST passing and there being nothing to ask are not the
        same outcome, and only one of them is a success.

        Tested at the seam rather than through a contrived backend. The
        first attempt pointed `--output-dir` somewhere else and proved
        nothing: `--outdir` is honoured, the wheel went there, and the
        run failed for the ordinary reason. What has to be exercised is
        the branch where the wheel set comes back EMPTY, whatever
        emptied it — the path defect in #43 was one cause and a backend
        that writes nothing is another.
        """
        project = _project(tmp_path)
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(
            "miri_py.cli.build._wheels_this_run_built",
            lambda plan, output_dir, started_at: [],
        )

        result = CliRunner().invoke(
            miri,
            [
                "build",
                "--verify",
                "--no-generate-metadata",
                "--project-path",
                str(project),
            ],
        )

        assert result.exit_code == 1, result.output
        assert "nothing was verified" in result.output.lower(), result.output
