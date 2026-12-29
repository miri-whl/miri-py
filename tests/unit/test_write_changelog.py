"""changelog.json holds what the release record says, and the names that moved."""

from __future__ import annotations

import json
from importlib import resources
from pathlib import Path
from typing import Final

import jsonschema
import pytest
from scripts.removed_names_audit import (
    ComparisonError,
    Outcome,
    ScoreReport,
    Violation,
)
from scripts.write_changelog import (
    CHANGELOG_FILE,
    EMPTY,
    Changelog,
    Entry,
    ReleaseEntry,
    compose,
    in_words,
    main,
    names_moved,
)

from miri_framework.cli.distribution import Release
from miri_py.features.meta.service.changelog import RELEASES

pytestmark = pytest.mark.unit

CHECK: Final[str] = "DEMO-DELTA"
FINDINGS: Final[tuple[str, ...]] = (
    "api_index gained 'demo.new' and no changelog entry names it",
    "api_index lost 'demo.old' and no changelog entry names it",
    "api_index changed the shape of 'demo.kept' and no changelog entry names it",
)


def _report(*messages: str, status: str = "fail") -> ScoreReport:
    """A report whose check found these changes.

    Args:
        messages: The findings.
        status: The check's status.

    Returns:
        The report.
    """
    findings = tuple(Violation(message=message) for message in messages)
    outcome = Outcome(id=CHECK, status=status, violation_detail=findings)
    return ScoreReport(outcomes=(outcome,))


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

    def test_each_kind_lands_in_its_own_section(self) -> None:
        """A lost name resolves in the release before, the others in this one."""
        moved = names_moved(_report(*FINDINGS), CHECK, "2.0.0", "1.0.0")

        assert [entry.symbols for entry in moved.added] == [("demo.new",)]
        assert [entry.symbols for entry in moved.changed] == [("demo.kept",)]
        assert [entry.symbols for entry in moved.removed] == [("demo.old",)]
        assert moved.removed[0].summary == "public names removed since 1.0.0"

    def test_no_change_writes_no_entry(self) -> None:
        """An empty list of names is not an entry."""
        moved = names_moved(_report(status="pass"), CHECK, "2.0.0", "1.0.0")
        assert moved == ReleaseEntry(version="2.0.0")

    @pytest.mark.parametrize(
        "report",
        [
            pytest.param(_report(status="skipped"), id="not-compared"),
            pytest.param(_report("something else"), id="unknown-finding"),
            pytest.param(ScoreReport(outcomes=()), id="no-check"),
        ],
    )
    def test_a_report_without_the_comparison_is_refused(
        self, report: ScoreReport
    ) -> None:
        """Reading it as no change would ship a changelog that says so.

        Args:
            report: The report.
        """
        with pytest.raises(ComparisonError):
            names_moved(report, CHECK, "2.0.0", "1.0.0")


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
        moved = names_moved(_report(*FINDINGS), CHECK, "2.0.0", "1.0.0")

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
        ("previous", "status", "code"),
        [
            pytest.param("0.0.1", "fail", 0, id="written"),
            pytest.param("0.0.1", "skipped", 1, id="not-compared"),
            pytest.param(RELEASES[-1].version, "fail", 1, id="already-released"),
        ],
    )
    def test_it_writes_only_after_a_comparison(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        previous: str,
        status: str,
        code: int,
    ) -> None:
        """A refused run leaves no file.

        Args:
            tmp_path: Where the report and the file are.
            monkeypatch: Sets the command line.
            previous: The release compared with.
            status: The check's status.
            code: The exit code expected.
        """
        report = tmp_path / "report.json"
        report.write_text(_report(*FINDINGS, status=status).model_dump_json())
        changelog = tmp_path / "changelog.json"
        wheel = f"demo-{previous}-py3-none-any.whl"
        monkeypatch.setattr(
            "sys.argv",
            [
                "write_changelog",
                str(report),
                "--previous",
                wheel,
                "--check",
                CHECK,
                "--changelog",
                str(changelog),
            ],
        )

        assert main() == code
        assert changelog.exists() is (code == 0)
