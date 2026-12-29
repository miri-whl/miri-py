"""changelog.json holds what the release record says, and the names that moved."""

from __future__ import annotations

import json
from importlib import resources
from pathlib import Path
from typing import Final

import jsonschema
import pytest
from scripts.removed_names_audit import ComparisonError
from scripts.write_changelog import (
    CHANGELOG_FILE,
    EMPTY,
    Changelog,
    Entry,
    ReleaseEntry,
    compare,
    compose,
    in_words,
    main,
    names_moved,
)

from miri_framework.cli.distribution import Release
from miri_framework.engine.findings import CheckOutcome, SkipReason, Violation
from miri_framework.engine.models import CheckDefinition
from miri_framework.json_types import JsonObject
from miri_py.features.meta.service.changelog import RELEASES
from miri_py.features.score.engine.implementations import check_uncovered_delta
from tests.unit.linter.checks.test_implementations import (
    VALID_MANIFEST,
    build_wheel,
    definition_of,
)

pytestmark = pytest.mark.unit

DEFINITION: Final[CheckDefinition] = definition_of(check_uncovered_delta)
SHAPE: Final[JsonObject] = {"type": "function", "returns": "str"}
OLD_INDEX: Final[JsonObject] = {"old": SHAPE, "kept": SHAPE}
NEW_INDEX: Final[JsonObject] = {"new": SHAPE, "kept": SHAPE | {"returns": "int"}}
METADATA: Final[str] = "example_pkg/agent-metadata"


def _outcome(*messages: str, skipped: SkipReason | None = None) -> CheckOutcome:
    """What the comparison found.

    Args:
        messages: Its findings.
        skipped: Why it didn't run, if it didn't.

    Returns:
        The outcome.
    """
    if skipped is not None:
        return CheckOutcome.skipped(DEFINITION, skipped)
    return CheckOutcome.failed(
        DEFINITION, [Violation.for_check(DEFINITION, message) for message in messages]
    )


def _wheel(folder: Path, index: JsonObject, *listed: str) -> Path:
    """A wheel with this API, and a changelog that lists these names.

    Args:
        folder: Where to build it.
        index: The manifest's api_index.
        listed: The names the changelog's newest release lists as changed.

    Returns:
        The wheel.
    """
    folder.mkdir()
    entry = {"summary": "listed", "symbols": list(listed)}
    changelog = {
        "schema_version": "1",
        "releases": [{"version": "1.0.0", "changed": [entry]}],
    }
    return build_wheel(
        folder,
        {
            f"{METADATA}/sdk-manifest.json": json.dumps(
                VALID_MANIFEST | {"api_index": index}
            ),
            f"{METADATA}/changelog.json": json.dumps(changelog),
        },
    )


class TestTheShippedFile:
    """The file in the repository, against what it is made from."""

    def test_it_says_what_the_release_record_says(self) -> None:
        """A release changed in one place only would ship the old words.

        When this fails, run `make compare-release` and `make changelog`.
        """
        written = Changelog.model_validate_json(CHANGELOG_FILE.read_bytes())
        newest = written.release(RELEASES[-1].version)

        assert compose(RELEASES, written, newest) == written

    def test_it_matches_the_schema(self) -> None:
        """The build refuses a source the schema rejects."""
        schema = resources.files("miri_py") / "schemas" / "changelog-v1.json"
        jsonschema.validate(
            json.loads(CHANGELOG_FILE.read_text()), json.loads(schema.read_text())
        )


class TestTheNamesThatMoved:
    """Reading the comparison."""

    @pytest.mark.parametrize("listed", [(), ("old", "new", "kept")])
    def test_every_name_is_found_whatever_the_changelog_lists(
        self, tmp_path: Path, listed: tuple[str, ...]
    ) -> None:
        """A second run found no names, and wrote the file without them.

        The check reports what the wheel's changelog leaves out, and the
        first run had listed every name.

        Args:
            tmp_path: Where the wheels are.
            listed: The names the new wheel's changelog already lists.
        """
        previous = _wheel(tmp_path / "previous", OLD_INDEX)
        new = _wheel(tmp_path / "new", NEW_INDEX, *listed)

        moved = names_moved(compare(new, previous, DEFINITION.id), "2.0.0", "1.0.0")

        assert [entry.symbols for entry in moved.added] == [("new",)]
        assert [entry.symbols for entry in moved.changed] == [("kept",)]
        assert [entry.symbols for entry in moved.removed] == [("old",)]
        assert moved.removed[0].summary == "public names removed since 1.0.0"

    def test_no_change_writes_no_entry(self) -> None:
        """An empty list of names is not an entry."""
        same = _outcome(skipped=SkipReason.CONDITION_NOT_APPLICABLE)
        assert names_moved(same, "2.0.0", "1.0.0") == ReleaseEntry(version="2.0.0")

    @pytest.mark.parametrize(
        "outcome",
        [
            pytest.param(
                _outcome(skipped=SkipReason.COMPARISON_NOT_POSSIBLE), id="not-compared"
            ),
            pytest.param(_outcome("something else"), id="unknown-finding"),
        ],
    )
    def test_a_comparison_it_cannot_read_is_refused(
        self, outcome: CheckOutcome
    ) -> None:
        """Reading it as no change would ship a changelog that says so.

        Args:
            outcome: What the comparison gave.
        """
        with pytest.raises(ComparisonError):
            names_moved(outcome, "2.0.0", "1.0.0")


class TestComposing:
    """Words from the record, names from the comparison or the file."""

    def test_an_older_release_keeps_the_names_it_lists(self) -> None:
        """Its comparison can't be made again, so the file is the record."""
        record = [
            Release(version="1.0.0", added=["greet, reworded"]),
            Release(version="2.0.0", removed=["old"]),
        ]
        names = Entry(summary="public names added", symbols=("demo.greet",))
        written = compose(
            record[:1], EMPTY, ReleaseEntry(version="1.0.0", added=(names,))
        )
        gone = _outcome("api_index lost 'demo.old' and no changelog entry names it")
        moved = names_moved(gone, "2.0.0", "1.0.0")

        newest, oldest = compose(record, written, moved).releases

        assert oldest.added == (Entry(summary="greet, reworded"), names)
        assert newest.removed[0] == Entry(summary="old")
        assert newest.removed[1].symbols == ("demo.old",)

    def test_every_deprecation_is_described(self) -> None:
        """The record holds deprecations as data; the file needs a sentence."""
        release = next(release for release in RELEASES if release.deprecated)
        assert len(in_words(release).deprecated) == len(release.deprecated)


class TestTheCommand:
    """What `make changelog` runs."""

    @pytest.mark.parametrize(
        ("released", "index", "code"),
        [
            pytest.param("0.0.1", OLD_INDEX, 0, id="written"),
            pytest.param("0.0.1", None, 1, id="nothing-to-compare"),
            pytest.param(RELEASES[-1].version, OLD_INDEX, 1, id="already-released"),
        ],
    )
    def test_it_writes_only_after_a_comparison(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        released: str,
        index: JsonObject | None,
        code: int,
    ) -> None:
        """A refused run leaves no file.

        Args:
            tmp_path: Where the wheels and the file are.
            monkeypatch: Sets the command line.
            released: The version of the release compared with.
            index: That release's API; None when its wheel isn't there.
            code: The exit code expected.
        """
        previous = tmp_path / f"example_pkg-{released}-py3-none-any.whl"
        if index is not None:
            _wheel(tmp_path / "previous", index).rename(previous)
        new = _wheel(tmp_path / "new", NEW_INDEX)
        changelog = tmp_path / "changelog.json"
        options = ["--previous", str(previous), "--check", DEFINITION.id]
        monkeypatch.setattr(
            "sys.argv",
            ["write_changelog", str(new), *options, "--changelog", str(changelog)],
        )

        assert main() == code
        assert changelog.exists() is (code == 0)
