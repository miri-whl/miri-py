"""Agent metadata routed through `.data` is metadata nobody receives.

The directory check says it plainly — "No `agent-metadata/` directory
exists under any import package" — and `context.agent_metadata_files`
walked every member of the archive, so a wheel routing the directory
through the PEP 427 `.data` scheme satisfied it. The documents install to
`<venv>/agent-metadata/`, detached from the code, where
`importlib.resources` cannot reach them: the machine consumer the whole
directory exists for sees nothing at all.

The cost compounds, because the identity and lifecycle checks read a
document rather than the archive. On the two `example-whl` arms — one
source tree, two wheels, placement the only difference — the broken one
scored 67% against the working one's 74%, with a single check separating
them. Scoped, it scores 25% and nine checks separate the pair.

This is the same defect as `test_orphaned_examples`, in the same shape,
and it is closed the same way: the breadth stays under
`archive_agent_metadata_files`, because a report has to tell a producer
whose documents are merely misplaced to *move* them rather than to write
what they already wrote, and conformance reads the scoped property.

No check id is spelled anywhere below. A literal couples a test to the
committee's vocabulary by spelling, which is what the CI ratchet exists
to drive down, and every property here is better stated without one: the
checks that matter are the ones that *flip* when placement is the only
thing that changed, and the wording is asserted against what a producer
actually reads.
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path
from typing import Final

import pytest

from miri_py.features.score.engine import CheckRegistry, OutcomeStatus
from miri_py.features.score.engine.runner import run_checks
from tests.unit.linter.checks.test_implementations import (
    VALID_MANIFEST,
    build_wheel,
)

#: The minimal wheel's own package, and where the data scheme puts
#: anything routed through it.
PACKAGE_DIR: Final[str] = "example_pkg/agent-metadata"
ORPHAN_DIR: Final[str] = "example_pkg-1.2.0.data/data/agent-metadata"

IN_PACKAGE: Final[str] = f"{PACKAGE_DIR}/lifecycle.json"
ORPHANED: Final[str] = f"{ORPHAN_DIR}/lifecycle.json"

#: What a report says when the documents were never written. The other
#: branch must never borrow it.
ABSENT_WORDING: Final[str] = "no agent-metadata/ directory"

#: The clause that separates "you put it where nothing can read it"
#: from "you did not write one".
ORPHANED_WORDING: Final[str] = "outside the import package"

#: A lifecycle document that satisfies every check reading it when it is
#: reachable, so the only variable under test is where it sits.
LIFECYCLE: Final[dict] = {
    "$schema": "https://miri-whl.github.io/schemas/lifecycle-v1.json",
    "miri_lifecycle_version": "0.1",
    "generated_at": "2026-08-18T12:00:00Z",
    "identity": {
        "purl": "pkg:pypi/example-pkg@1.2.0",
        "distribution": "open-source",
        "registry": "https://pypi.org/simple/",
        "source_repository": "https://github.com/example/example-pkg",
    },
    "advisory_sources": [
        {
            "type": "osv",
            "ecosystem": "PyPI",
            "url": "https://api.osv.dev/v1/query",
            "authoritative": True,
        }
    ],
    "update_check": {
        "type": "pypi-json",
        "url": "https://pypi.org/pypi/example-pkg/json",
    },
    "support": {"status": "active"},
}


def _wheel(tmp_path: Path, where: str) -> Path:
    """A wheel whose only lifecycle document sits at `where`.

    Its `sdk-manifest.json` stays in the package, so the metadata
    directory remains reachable and only the checks reading the moved
    document can respond.

    Args:
        tmp_path: The test's directory.
        where: Archive path for `lifecycle.json`.

    Returns:
        The built wheel.
    """
    tmp_path.mkdir(parents=True, exist_ok=True)
    return build_wheel(
        tmp_path,
        {
            f"{PACKAGE_DIR}/sdk-manifest.json": json.dumps(dict(VALID_MANIFEST)),
            where: json.dumps(LIFECYCLE),
        },
    )


def _stripped(tmp_path: Path, orphan: bool) -> Path:
    """A wheel with no reachable agent-metadata at all.

    Args:
        tmp_path: The test's directory.
        orphan: True to route every document through the data scheme,
            False to omit them entirely.

    Returns:
        The built wheel.
    """
    tmp_path.mkdir(parents=True, exist_ok=True)
    overrides: dict[str, str | None] = {
        f"{PACKAGE_DIR}/sdk-manifest.json": None,
        f"{PACKAGE_DIR}/usage-patterns.json": None,
    }
    if orphan:
        overrides[f"{ORPHAN_DIR}/sdk-manifest.json"] = json.dumps(dict(VALID_MANIFEST))
        overrides[f"{ORPHAN_DIR}/usage-patterns.json"] = json.dumps({"patterns": []})
    return build_wheel(tmp_path, overrides)


@pytest.fixture(name="registry", scope="module")
def _registry() -> CheckRegistry:
    """The vendored registry, loaded once.

    Returns:
        The registry.
    """
    return CheckRegistry.load()


def _outcomes(wheel: Path, registry: CheckRegistry) -> dict:
    """Every outcome for one wheel, keyed by check id.

    Args:
        wheel: The wheel to score.
        registry: The vendored definitions.

    Returns:
        Check id to outcome.
    """
    return {outcome.check_id: outcome for outcome in run_checks(wheel, registry)}


def _messages(outcomes: dict) -> list[str]:
    """Every violation message a producer would read.

    Args:
        outcomes: Outcomes keyed by check id.

    Returns:
        The messages, in no particular order.
    """
    return [
        violation.message
        for outcome in outcomes.values()
        for violation in outcome.violations
    ]


def _flipped(attached: dict, orphaned: dict) -> set[str]:
    """Checks that hold when the document is reachable and fail when it is not.

    Derived from the two runs rather than listed, so the set names
    itself: whatever the committee gates on `lifecycle.json` today is
    what gets tested, including anything added after this was written.

    Args:
        attached: Outcomes for the wheel that places it in the package.
        orphaned: Outcomes for the wheel that routes it through `.data`.

    Returns:
        The check ids that went from not-failing to failing.
    """
    return {
        check
        for check, outcome in attached.items()
        if outcome.status is not OutcomeStatus.FAILED
        and orphaned[check].status is OutcomeStatus.FAILED
    }


@pytest.mark.unit
class TestPlacementDecidesTheVerdict:
    """The same document, two placements, two verdicts."""

    def test_moving_the_document_out_of_the_package_costs_real_weight(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """The regression. Every one of these passed before the scoping.

        The document is in the archive and installs successfully — to
        `<venv>/agent-metadata/lifecycle.json`, where the package cannot
        reach it. Checks that accept that are reading the zip listing
        rather than the installed artifact, and they were handing out
        eighteen points for a file no consumer can open.
        """
        attached = _outcomes(_wheel(tmp_path / "attached", IN_PACKAGE), registry)
        orphaned = _outcomes(_wheel(tmp_path / "orphaned", ORPHANED), registry)

        flipped = _flipped(attached, orphaned)

        assert flipped, "placement changed nothing, so the scoping is not applied"
        assert sum(registry.get(check).weight for check in flipped) > 0

    def test_nothing_flips_the_other_way(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """The control. Orphaning a document may only ever cost.

        Without this the test above would also pass on a change that
        simply made the linter noisier in both directions.
        """
        attached = _outcomes(_wheel(tmp_path / "a", IN_PACKAGE), registry)
        orphaned = _outcomes(_wheel(tmp_path / "b", ORPHANED), registry)

        assert not _flipped(orphaned, attached)

    def test_the_two_wheels_differ_only_in_placement(self, tmp_path: Path) -> None:
        """The premise, asserted rather than assumed.

        If the archives ever carried different lifecycle bytes the
        comparison above would be meaningless, because the verdicts
        could be explained by the content.
        """
        attached = _wheel(tmp_path / "a", IN_PACKAGE)
        orphaned = _wheel(tmp_path / "b", ORPHANED)

        with zipfile.ZipFile(attached) as first, zipfile.ZipFile(orphaned) as second:
            assert first.read(IN_PACKAGE) == second.read(ORPHANED)


@pytest.mark.unit
class TestTheDirectoryCheckDoesNotOverfire:
    """It asks whether the directory is reachable, not whether it is complete."""

    def test_one_orphaned_document_does_not_condemn_the_directory(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """A reachable directory stays reachable.

        This wheel's `sdk-manifest.json` sits in the package, so the
        directory exists where a consumer looks. Only the checks reading
        the moved document have anything to say, and scoping must not
        spill past them.
        """
        outcomes = _outcomes(_wheel(tmp_path / "partial", ORPHANED), registry)

        assert not any(ORPHANED_WORDING in message for message in _messages(outcomes))

    def test_a_wholly_orphaned_directory_does(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """Route every document out and nothing reachable remains."""
        outcomes = _outcomes(_stripped(tmp_path / "all-out", orphan=True), registry)

        assert any(ORPHANED_WORDING in message for message in _messages(outcomes))


@pytest.mark.unit
class TestOrphanedAndAbsentReadDifferently:
    """Different causes, opposite remedies, so different words."""

    def test_orphaned_names_the_path_it_shipped_at(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """Telling a producer to write what they wrote loses the reader.

        The examples fix shipped the right verdict with the wrong
        diagnosis once already — "no examples/quickstart.py in the
        package" for a file that shipped and was merely misplaced. A
        review panel caught it by reading two reports side by side. The
        same wording must not come back here.
        """
        outcomes = _outcomes(_stripped(tmp_path / "orphan-msg", orphan=True), registry)

        messages = _messages(outcomes)

        assert any(
            ORPHAN_DIR in message and ORPHANED_WORDING in message
            for message in messages
        ), "name the directory that shipped and say why it does not count"
        assert ABSENT_WORDING not in messages, "this producer did write one"

    def test_absent_still_reads_as_absent(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """The other branch must not inherit the orphaned wording."""
        outcomes = _outcomes(_stripped(tmp_path / "absent", orphan=False), registry)

        messages = _messages(outcomes)

        assert ABSENT_WORDING in messages
        assert not any(ORPHANED_WORDING in message for message in messages)
