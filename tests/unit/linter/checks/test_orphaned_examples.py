"""A check may not be satisfied by a file no consumer can open.

`context.example_files` walks every member of the archive, so an example
routed through the PEP 427 `.data` scheme counted the same as one beside
the code. It installs to the environment root, detached from the package,
where `importlib.resources` cannot reach it and nothing will look — and
`MIRI-PY-014`, a MUST worth 5 points for shipping a quickstart, passed on
it.

The cost is not the five points. It is that two wheels built from one
source tree, differing only in that placement, scored identically at the
top line: 28% and 28%, with the defect visible only in the substance rows
several pages down. A summary number exists so two artifacts can be
compared before anything else is read, and one that cannot separate a
working wheel from a broken one has failed at the only job it has.

The breadth is still right for the substance lenses, which measure
teaching value where the files lie so a producer learns both that the
location orphans their work and that the work itself is good. So the
breadth stays, under `example_files`, and the checks moved to
`discoverable_example_files`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Final

import pytest

from miri_py.features.score.engine import CheckRegistry, OutcomeStatus
from miri_py.features.score.engine.context import WheelContext
from miri_py.features.score.engine.runner import run_checks
from tests.unit.linter.checks.test_implementations import (
    VALID_MANIFEST,
    build_wheel,
)

QUICKSTART_CHECK: Final[str] = "MIRI-PY-014"

#: Where the minimal test wheel's own package lives, and where the PEP
#: 427 data scheme puts anything routed through it.
IN_PACKAGE: Final[str] = "example_pkg/examples/quickstart.py"
ORPHANED: Final[str] = "example_pkg-1.2.0.data/data/examples/quickstart.py"

QUICKSTART: Final[str] = '''"""Quickstart."""

import example_pkg

print(example_pkg.greet("world"))
'''


def _made(path: Path) -> Path:
    """A directory that exists, for build_wheel to write into.

    Args:
        path: Where to put it.

    Returns:
        The same path.
    """
    path.mkdir(parents=True, exist_ok=True)
    return path


def _wheel(tmp_path: Path, where: str) -> Path:
    """A wheel whose only quickstart sits at `where`.

    Args:
        tmp_path: The test's directory.
        where: Archive path for the quickstart.

    Returns:
        The built wheel.
    """
    manifest = dict(VALID_MANIFEST)
    overrides = {
        "example_pkg/agent-metadata/sdk-manifest.json": json.dumps(manifest),
        where: QUICKSTART,
    }
    tmp_path.mkdir(parents=True, exist_ok=True)
    return build_wheel(tmp_path, overrides)


@pytest.fixture(name="registry", scope="module")
def _registry() -> CheckRegistry:
    """The vendored registry, loaded once.

    Returns:
        The registry.
    """
    return CheckRegistry.load()


def _quickstart_outcome(wheel: Path, registry: CheckRegistry):
    """The MIRI-PY-014 outcome for one wheel.

    Args:
        wheel: The wheel to score.
        registry: The vendored definitions.

    Returns:
        The outcome.
    """
    outcomes = {o.check_id: o for o in run_checks(wheel, registry)}
    return outcomes[QUICKSTART_CHECK]


@pytest.mark.unit
class TestPlacementDecidesTheVerdict:
    """The same file, two placements, two verdicts."""

    def test_a_quickstart_in_the_package_passes(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """The control. Without this the test below proves nothing."""
        wheel = _wheel(tmp_path / "attached", IN_PACKAGE)

        assert _quickstart_outcome(wheel, registry).status is not OutcomeStatus.FAILED

    def test_an_orphaned_quickstart_does_not(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """The regression. This passed before the checks were scoped.

        The file is in the archive and installs successfully — to
        `<venv>/examples/quickstart.py`, where the package cannot reach
        it. A MUST that accepts that is measuring the zip listing rather
        than the installed artifact.
        """
        wheel = _wheel(tmp_path / "orphaned", ORPHANED)

        assert _quickstart_outcome(wheel, registry).status is OutcomeStatus.FAILED

    def test_the_finding_says_misplaced_rather_than_missing(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """Absent and misplaced need different remedies, so different words.

        The first version of this fix produced the right verdict with the
        wrong diagnosis: it reported "no examples/quickstart.py in the
        package", which is literally true and reads as "you did not write
        one". The fix card then told a producer who HAD written one to
        write another. A review panel caught it by reading the two
        reports side by side.
        """
        wheel = _wheel(tmp_path / "message", ORPHANED)

        message = _quickstart_outcome(wheel, registry).violations[0].message

        assert ORPHANED in message, "name the file that actually shipped"
        assert "move it to" in message, "prescribe the move, not a new file"
        assert IN_PACKAGE in message, "say where it belongs"

    def test_a_genuinely_absent_quickstart_still_reads_as_absent(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """The other branch must not inherit the misplaced wording."""
        wheel = build_wheel(_made(tmp_path / "none"), {})

        message = _quickstart_outcome(wheel, registry).violations[0].message

        assert "move it to" not in message
        assert "no examples/quickstart.py in the package" in message

    def test_the_two_wheels_differ_only_in_placement(self, tmp_path: Path) -> None:
        """The premise, asserted rather than assumed.

        If the two archives ever carried different quickstart bytes the
        comparison above would be meaningless, because the verdicts
        could be explained by the content.
        """
        import zipfile

        attached = _wheel(tmp_path / "a", IN_PACKAGE)
        orphaned = _wheel(tmp_path / "b", ORPHANED)
        with zipfile.ZipFile(attached) as archive:
            left = archive.read(IN_PACKAGE)
        with zipfile.ZipFile(orphaned) as archive:
            right = archive.read(ORPHANED)
        assert left == right


@pytest.mark.unit
class TestTheTwoDiscoveriesStayDistinct:
    """Breadth for the lenses, reachability for the checks."""

    def test_the_broad_property_still_sees_orphaned_examples(
        self, tmp_path: Path
    ) -> None:
        """Substance measures teaching value where the files lie.

        A producer who wrote a good example in the wrong place is owed
        both facts, so this must keep finding it.
        """
        context = WheelContext(_wheel(tmp_path / "broad", ORPHANED))

        assert any(name == ORPHANED for name in context.example_files)

    def test_the_scoped_property_does_not(self, tmp_path: Path) -> None:
        """What a check may count: only what installs attached."""
        context = WheelContext(_wheel(tmp_path / "scoped", ORPHANED))

        assert context.discoverable_example_files == []

    def test_they_agree_when_the_file_is_placed_correctly(self, tmp_path: Path) -> None:
        """The distinction costs nothing for a wheel that is built right."""
        context = WheelContext(_wheel(tmp_path / "agree", IN_PACKAGE))

        assert context.example_files == context.discoverable_example_files
        assert context.discoverable_example_files == [IN_PACKAGE]

    def test_a_wheel_with_no_import_package_discovers_nothing(
        self, tmp_path: Path
    ) -> None:
        """No package means nothing can be attached to it.

        A data-only wheel has no import root, so the scoped property is
        empty rather than falling back to the broad one — the fallback
        would reinstate exactly the bug being fixed.
        """
        dataonly = tmp_path / "dataonly"
        dataonly.mkdir(parents=True, exist_ok=True)
        wheel = build_wheel(
            dataonly,
            {
                "example_pkg/__init__.py": None,
                "example_pkg/agent-metadata/sdk-manifest.json": None,
                "example_pkg/agent-metadata/usage-patterns.json": None,
                ORPHANED: QUICKSTART,
            },
        )
        context = WheelContext(wheel)

        assert context.discoverable_example_files == []
