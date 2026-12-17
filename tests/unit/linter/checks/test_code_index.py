"""A precomputed index nobody can discover is an index nobody has.

`MIRI-PY-045` arrived in standard 0.7.4 alongside the withdrawal of
`api-graph.json`, and the schema says why in its own words: adopting
SCIP "rather than maintaining its own graph is the whole point". The
index is large — a full one measured 62% of a 1.87 MB wheel — so the
format and the reduction are what a consumer needs *before* opening it,
to decide whether it can read the thing at all or should fall back to
`api_index`.

That makes the check bidirectional, the same shape as `MIRI-PY-038` over
`TEMPLATES.json`. A pointer with no file is a promise the consumer
cannot keep. A file with no pointer is an artifact the consumer cannot
discover, and is the condition a producer is least likely to notice,
because the file *is* there and everything looks done.

Both directions are tested here, and so is the quiet one in between: a
file that ships and is declared but never reaches `RECORD`, which no
installer will write and no verifier will check.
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

CHECK: Final[str] = "MIRI-PY-045"

MANIFEST_PATH: Final[str] = "example_pkg/agent-metadata/sdk-manifest.json"
DIST_INFO: Final[str] = "example_pkg-1.2.0.dist-info"
INDEX_PATH: Final[str] = f"{DIST_INFO}/index.scip"

#: Not a real SCIP payload. The check reads the manifest and the archive
#: listing; it never decodes the index, and a test that shipped a valid
#: protobuf would be asserting something this check does not claim.
INDEX_BYTES: Final[str] = "not-a-real-scip-payload"

#: Index formats a producer realistically ships, stated independently of
#: `CODE_INDEX_SUFFIXES` so that narrowing the constant fails a test
#: rather than silently removing a case. SCIP is the only format the
#: `code_index.format` enum admits; LSIF appears because shipping one
#: undeclared is the discoverability failure the check's fourth clause
#: describes, whatever its format.
MUST_BE_DETECTED: Final[tuple[str, ...]] = (
    ".scip",
    ".scip.gz",
    ".scip.zst",
    ".lsif",
    ".lsif.gz",
    ".lsif.json",
)


def _wheel(
    tmp_path: Path,
    *,
    declare: dict | None,
    ship: bool,
    in_record: bool = True,
) -> Path:
    """A wheel with any combination of pointer and file.

    Args:
        tmp_path: The test's directory.
        declare: The `code_index` object to put in the manifest, or None
            to declare nothing.
        ship: Whether to carry an index file under `.dist-info/`.
        in_record: Whether the shipped file reaches RECORD.

    Returns:
        The built wheel.
    """
    tmp_path.mkdir(parents=True, exist_ok=True)
    manifest = dict(VALID_MANIFEST)
    if declare is not None:
        manifest["code_index"] = declare
    overrides: dict[str, str | None] = {MANIFEST_PATH: json.dumps(manifest)}
    if ship:
        overrides[INDEX_PATH] = INDEX_BYTES
    wheel = build_wheel(tmp_path, overrides)
    if ship and not in_record:
        _drop_from_record(wheel)
    return wheel


def _drop_from_record(wheel: Path) -> None:
    """Rewrite the wheel with the index absent from RECORD.

    Args:
        wheel: The wheel to rewrite in place.
    """
    with zipfile.ZipFile(wheel) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    record_name = next(n for n in members if n.endswith("/RECORD"))
    kept = [
        line
        for line in members[record_name].decode().splitlines()
        if not line.startswith(f"{INDEX_PATH},")
    ]
    members[record_name] = ("\n".join(kept) + "\n").encode()
    with zipfile.ZipFile(wheel, "w") as archive:
        for name, payload in members.items():
            archive.writestr(name, payload)


@pytest.fixture(name="registry", scope="module")
def _registry() -> CheckRegistry:
    """The vendored registry, loaded once.

    Returns:
        The registry.
    """
    return CheckRegistry.load()


def _outcome(wheel: Path, registry: CheckRegistry):
    """The MIRI-PY-045 outcome for one wheel.

    Args:
        wheel: The wheel to score.
        registry: The vendored definitions.

    Returns:
        The outcome.
    """
    return {o.check_id: o for o in run_checks(wheel, registry)}[CHECK]


def _message(wheel: Path, registry: CheckRegistry) -> str:
    """The first violation message, for asserting on wording.

    Args:
        wheel: The wheel to score.
        registry: The vendored definitions.

    Returns:
        The message, or "" when the check did not fail.
    """
    outcome = _outcome(wheel, registry)
    return outcome.violations[0].message if outcome.violations else ""


@pytest.mark.unit
class TestBothSidesPresent:
    """The only passing shape: a file, and a pointer that finds it."""

    def test_a_declared_and_shipped_index_passes(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """The control. Without this every assertion below proves nothing."""
        wheel = _wheel(
            tmp_path / "ok",
            declare={"path": INDEX_PATH, "format": "scip"},
            ship=True,
        )

        assert _outcome(wheel, registry).status is OutcomeStatus.PASSED


@pytest.mark.unit
class TestEitherSideMissing:
    """A pointer with no file, and a file with no pointer."""

    def test_neither_shipped_nor_declared_fails(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """The common case, and the one the SHOULD exists to move."""
        wheel = _wheel(tmp_path / "neither", declare=None, ship=False)

        assert _outcome(wheel, registry).status is OutcomeStatus.FAILED

    def test_a_pointer_to_nothing_fails_and_names_the_path(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """A promise the consumer cannot keep.

        The path is named because the producer's next question is
        always "which one", and a report that withholds it sends them
        back to the manifest to find out.
        """
        wheel = _wheel(
            tmp_path / "pointer-only",
            declare={"path": f"{DIST_INFO}/absent.scip", "format": "scip"},
            ship=False,
        )

        message = _message(wheel, registry)

        assert "absent.scip" in message
        assert "does not carry" in message

    def test_a_file_nobody_declares_fails(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """The direction a producer is least likely to notice.

        The file is there, the build looks finished, and no consumer
        can discover it or learn what format it is in.
        """
        wheel = _wheel(tmp_path / "file-only", declare=None, ship=True)

        message = _message(wheel, registry)

        assert INDEX_PATH in message
        assert "discover" in message

    def test_an_undeclared_second_index_fails(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """Declaring one index does not excuse shipping another.

        Without this, the file-with-no-pointer rule would be satisfied
        by any pointer at all, and a wheel could carry an undiscoverable
        index behind a valid declaration of a different one.
        """
        tmp = tmp_path / "two"
        tmp.mkdir(parents=True, exist_ok=True)
        manifest = dict(VALID_MANIFEST)
        manifest["code_index"] = {"path": INDEX_PATH, "format": "scip"}
        wheel = build_wheel(
            tmp,
            {
                MANIFEST_PATH: json.dumps(manifest),
                INDEX_PATH: INDEX_BYTES,
                f"{DIST_INFO}/stowaway.scip": INDEX_BYTES,
            },
        )

        message = _message(wheel, registry)

        assert "stowaway.scip" in message

    @pytest.mark.parametrize("suffix", MUST_BE_DETECTED)
    def test_every_recognised_suffix_is_detected(
        self, tmp_path: Path, registry: CheckRegistry, suffix: str
    ) -> None:
        """Parametrized over this file's own list, deliberately.

        `.scip` and `.scip.gz` were the whole constant, so a wheel
        shipping `index.scip.zst` or `index.lsif` beside a correctly
        declared index passed outright — the orphan clause was a
        statement about the extensions this project emits, not about
        index files.

        Reading `CODE_INDEX_SUFFIXES` for the parametrization made this
        test unable to fail: narrowing the constant narrowed the cases,
        so the regression it exists to catch passed. The list below is
        stated here so shrinking the constant fails here.
        """
        tmp = tmp_path / f"suffix{suffix.replace('.', '_')}"
        tmp.mkdir(parents=True, exist_ok=True)
        manifest = dict(VALID_MANIFEST)
        manifest["code_index"] = {"path": INDEX_PATH, "format": "scip"}
        wheel = build_wheel(
            tmp,
            {
                MANIFEST_PATH: json.dumps(manifest),
                INDEX_PATH: INDEX_BYTES,
                f"{DIST_INFO}/stowaway{suffix}": INDEX_BYTES,
            },
        )

        message = _message(wheel, registry)

        assert f"stowaway{suffix}" in message, (
            f"an undeclared stowaway{suffix} under .dist-info/ was not "
            "reported, so a consumer cannot discover it"
        )

    def test_an_ordinary_file_is_not_mistaken_for_an_index(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """The control, and the reason this is a list at all.

        Widening the set until everything matches would turn every
        stray file under `.dist-info/` into an undeclared index. A
        README is not one.
        """
        tmp = tmp_path / "ordinary"
        tmp.mkdir(parents=True, exist_ok=True)
        manifest = dict(VALID_MANIFEST)
        manifest["code_index"] = {"path": INDEX_PATH, "format": "scip"}
        wheel = build_wheel(
            tmp,
            {
                MANIFEST_PATH: json.dumps(manifest),
                INDEX_PATH: INDEX_BYTES,
                f"{DIST_INFO}/NOTES.txt": "just a note",
            },
        )

        outcome = _outcome(wheel, registry)

        assert (
            outcome.status is OutcomeStatus.PASSED
        ), "an ordinary .dist-info/ file was treated as an undeclared index"


@pytest.mark.unit
class TestTheDeclarationItself:
    """What the pointer has to say, beyond pointing."""

    def test_a_format_outside_the_closed_set_fails(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """The set is one entry wide, deliberately.

        A consumer decides whether it can read the index from this
        field alone, so an unrecognised value is worse than none: it
        invites a parse that will fail.
        """
        wheel = _wheel(
            tmp_path / "format",
            declare={"path": INDEX_PATH, "format": "lsif"},
            ship=True,
        )

        message = _message(wheel, registry)

        assert "lsif" in message
        assert "closed set" in message

    def test_a_shipped_index_absent_from_record_fails(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """The quiet one between the two directions.

        The file is in the archive and the manifest finds it, but an
        installer writes what RECORD lists, so the index never reaches
        the installed package and nothing verifies its bytes.
        """
        wheel = _wheel(
            tmp_path / "record",
            declare={"path": INDEX_PATH, "format": "scip"},
            ship=True,
            in_record=False,
        )

        message = _message(wheel, registry)

        assert "RECORD" in message
