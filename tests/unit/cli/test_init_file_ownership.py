"""`init` must not report a file it just created as pre-existing.

A fresh `miri init` ended with:

    Left 1 existing file(s) untouched — use --force to replace:
      .../mypkg/examples/__init__.py

Nothing had existed there. Two steps both claimed the path: directory
creation wrote a one-line docstring stub into every scaffold package,
then the template step found a file, declined to overwrite it, and
reported it. So the panel named a file the same run had made, and the
real `examples/__init__.py` — the one re-exporting the quickstart —
never landed. `--dry-run` listed the path twice, once marked
`skipped_if_present` and once not.

`ProjectDirectory.templated_init_packages()` now states the ownership
once and both steps read it.

The control matters as much as the regression: a file the user actually
wrote must still be reported and still be left alone. A fix that simply
stopped reporting things would pass the first two tests and destroy
someone's work, which is the failure `_write_scaffold` exists to prevent.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

import pytest
from click.testing import CliRunner

from miri_py.cli.init import init_command, plan_init
from miri_py.cli.main import miri
from miri_py.core.templates import ProjectTemplates

#: The sentinel the panel prints. Asserting on the phrase rather than on
#: parsed paths keeps the test off Rich's line wrapping.
UNTOUCHED: Final[str] = "existing file(s) untouched"

PACKAGE: Final[str] = "mypkg"
TEMPLATE: Final[str] = "basic"


def _project(root: Path) -> Path:
    """A minimal importable package for `init` to work on.

    Args:
        root: The directory to build it in.

    Returns:
        The project root.
    """
    package = root / PACKAGE
    package.mkdir(parents=True, exist_ok=True)
    (package / "__init__.py").write_text('"""A package."""\n')
    return root


@pytest.mark.unit
class TestTheRunDoesNotReportItsOwnWork:
    """Nothing the run creates may appear under "left untouched"."""

    def test_a_fresh_init_reports_nothing_as_pre_existing(self, tmp_path: Path) -> None:
        """The regression, stated as the user saw it."""
        project = _project(tmp_path / "fresh")

        result = CliRunner().invoke(miri, ["init", str(project)])

        assert UNTOUCHED not in result.output, (
            "a fresh init reported files as pre-existing, but nothing was "
            f"there before it ran:\n{result.output}"
        )

    def test_the_examples_init_holds_its_template_not_a_stub(
        self, tmp_path: Path
    ) -> None:
        """The consequence nobody saw.

        Because the stub won, the template's content was skipped every
        time — so the re-export it exists to provide was never written.
        """
        project = _project(tmp_path / "content")

        init_command(project_path=project, package_name=PACKAGE, quiet=True)

        written = (project / PACKAGE / "examples" / "__init__.py").read_text()
        expected = ProjectTemplates().get_examples_init_template(PACKAGE)

        assert written == expected, (
            "examples/__init__.py holds the directory step's stub, not the "
            "template: the re-export never landed"
        )


@pytest.mark.unit
class TestThePlanMatchesTheRun:
    """A preview that lists a path twice describes work nobody does."""

    def test_no_path_is_planned_twice(self, tmp_path: Path) -> None:
        """Both claimants put the same path in the plan."""
        project = _project(tmp_path / "plan")

        planned = [entry.path for entry in plan_init(project, PACKAGE, TEMPLATE)]
        duplicates = {path for path in planned if planned.count(path) > 1}

        assert not duplicates, f"planned more than once: {sorted(duplicates)}"


@pytest.mark.unit
class TestTheUsersOwnFilesAreStillProtected:
    """The control. Silencing the panel would be a worse bug."""

    def test_a_genuinely_existing_file_is_reported_and_kept(
        self, tmp_path: Path
    ) -> None:
        """Written by the user before init ever ran.

        Without this, deleting the panel outright would satisfy every
        assertion above while overwriting authored work.
        """
        project = _project(tmp_path / "authored")
        authored = project / PACKAGE / "examples" / "__init__.py"
        authored.parent.mkdir(parents=True, exist_ok=True)
        authored.write_text("# authored by the user\n")

        result = CliRunner().invoke(miri, ["init", str(project)])

        assert (
            UNTOUCHED in result.output
        ), "a file the user wrote was not reported as left alone"
        assert (
            authored.read_text() == "# authored by the user\n"
        ), "init overwrote a file it had promised to leave untouched"
