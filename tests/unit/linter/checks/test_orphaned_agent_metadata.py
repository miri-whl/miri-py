"""Agent metadata routed through `.data` is metadata nobody receives.

`MIRI-PY-006` says it plainly — "No `agent-metadata/` directory exists
under any import package" — and `context.agent_metadata_files` walked
every member of the archive, so a wheel routing the directory through the
PEP 427 `.data` scheme satisfied it. The documents install to
`<venv>/agent-metadata/`, detached from the code, where
`importlib.resources` cannot reach them: the machine consumer the whole
directory exists for sees nothing at all.

The cost compounds, because nearly every identity and lifecycle check
reads a document rather than the archive. One orphaned `lifecycle.json`
was worth twenty points across eight checks it could not honestly earn —
enough that a wheel whose metadata no consumer can open scored 67% where
the same wheel built correctly scored 74%. Measured on the two
`example-whl` arms, closing it moved the broken one to 25% and took the
checks separating the pair from one to nine.

This is the same defect as `test_orphaned_examples`, in the same shape,
and it is closed the same way: the breadth stays under
`archive_agent_metadata_files`, because a report has to tell a producer
whose documents are merely misplaced to *move* them rather than to write
what they already wrote, and conformance reads the scoped property.
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path
from typing import Final

import pytest

from miri_py.linter.checks import CheckRegistry, OutcomeStatus
from miri_py.linter.checks.runner import run_checks
from tests.unit.linter.checks.test_implementations import (
    VALID_MANIFEST,
    build_wheel,
)

DIRECTORY_CHECK: Final[str] = "MIRI-PY-006"

#: The checks that read `lifecycle.json`. Every one of them passed on an
#: orphaned copy before the scoping, which is where the twenty points
#: went.
LIFECYCLE_CHECKS: Final[tuple[str, ...]] = (
    "MIRI-PY-018",
    "MIRI-PY-019",
    "MIRI-PY-020",
    "MIRI-PY-021",
    "MIRI-PY-022",
    "MIRI-PY-023",
    "MIRI-PY-033",
)

#: The minimal wheel's own package, and where the data scheme puts
#: anything routed through it.
PACKAGE_DIR: Final[str] = "example_pkg/agent-metadata"
ORPHAN_DIR: Final[str] = "example_pkg-1.2.0.data/data/agent-metadata"

IN_PACKAGE: Final[str] = f"{PACKAGE_DIR}/lifecycle.json"
ORPHANED: Final[str] = f"{ORPHAN_DIR}/lifecycle.json"

#: A lifecycle document that satisfies all seven checks when it is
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


@pytest.mark.unit
class TestPlacementDecidesTheVerdict:
    """The same document, two placements, two verdicts."""

    def test_a_reachable_lifecycle_passes_every_check_that_reads_it(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """The control. Without this the test below proves nothing."""
        outcomes = _outcomes(_wheel(tmp_path / "attached", IN_PACKAGE), registry)

        failed = [
            check
            for check in LIFECYCLE_CHECKS
            if outcomes[check].status is OutcomeStatus.FAILED
        ]

        assert not failed, f"a reachable lifecycle.json should satisfy these: {failed}"

    def test_an_orphaned_lifecycle_satisfies_none_of_them(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """The regression. All seven passed before the scoping.

        The document is in the archive and installs successfully — to
        `<venv>/agent-metadata/lifecycle.json`, where the package cannot
        reach it. Checks that accept that are reading the zip listing
        rather than the installed artifact.
        """
        outcomes = _outcomes(_wheel(tmp_path / "orphaned", ORPHANED), registry)

        passed = [
            check
            for check in LIFECYCLE_CHECKS
            if outcomes[check].status is not OutcomeStatus.FAILED
        ]

        assert not passed, f"unreachable lifecycle.json still satisfied: {passed}"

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
    """`MIRI-PY-006` asks whether the directory is reachable, not perfect."""

    def test_one_orphaned_document_does_not_condemn_the_directory(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """A reachable directory stays reachable.

        The wheel's `sdk-manifest.json` sits in the package, so the
        directory exists where a consumer looks. Only the checks that
        read the orphaned document have anything to say, and scoping
        must not spill past them.
        """
        outcomes = _outcomes(_wheel(tmp_path / "partial", ORPHANED), registry)

        assert outcomes[DIRECTORY_CHECK].status is not OutcomeStatus.FAILED

    def test_a_wholly_orphaned_directory_fails(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """Route every document out and nothing reachable remains."""
        outcomes = _outcomes(_stripped(tmp_path / "all-out", orphan=True), registry)

        assert outcomes[DIRECTORY_CHECK].status is OutcomeStatus.FAILED


@pytest.mark.unit
class TestOrphanedAndAbsentReadDifferently:
    """Different causes, opposite remedies, so different words."""

    def test_orphaned_names_the_path_and_the_reason(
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

        message = outcomes[DIRECTORY_CHECK].violations[0].message

        assert ORPHAN_DIR in message, "name the directory that actually shipped"
        assert "outside the import package" in message, "say why it does not count"
        assert message != "no agent-metadata/ directory", "this producer wrote one"

    def test_absent_still_reads_as_absent(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """The other branch must not inherit the orphaned wording."""
        outcomes = _outcomes(_stripped(tmp_path / "absent", orphan=False), registry)

        message = outcomes[DIRECTORY_CHECK].violations[0].message

        assert message == "no agent-metadata/ directory"
