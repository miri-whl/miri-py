"""Write changelog.json, the release history miri's own wheel ships.

`RELEASES`, which `miri changelog` prints, says what each release changed.
The standard's checks also want every public name a release added, changed
or removed since the one before, and 0.14.0 moved 225 of them. This script
puts the two together: the words come from `RELEASES`, and the newest
release's names from comparing its wheel with the last release's. The names
an older release lists stay as they are in the file, because that
comparison can't be made again.

Run through `make changelog`, after `make compare-release` has fetched one
wheel and built the other. Run both again when the public API changes
before the release.
"""

from __future__ import annotations

import argparse
import re
import sys
import tempfile
import zipfile
from collections.abc import Iterable, Mapping, Sequence
from enum import StrEnum
from pathlib import Path
from typing import Final

from packaging.utils import parse_wheel_filename
from packaging.version import Version
from pydantic import BaseModel, ConfigDict, Field

from miri_framework.cli.distribution import Release
from miri_framework.engine.findings import CheckOutcome, OutcomeStatus, SkipReason
from miri_py.constants.metadata import MIRI_CHANGELOG_FILE
from miri_py.features.meta.service.changelog import RELEASES
from miri_py.features.score import get_registry
from miri_py.features.score.engine.context import WheelContext
from miri_py.features.score.engine.implementations import check_uncovered_delta
from scripts.removed_names_audit import ComparisonError

CHANGELOG_FILE: Final[Path] = Path(__file__).parents[1] / "changelog.json"
SCHEMA_URL: Final[str] = "https://miri-whl.github.io/schemas/changelog-v1.json"
SCHEMA_VERSION: Final[str] = "1"
CHANGED_NAME: Final[re.Pattern[str]] = re.compile(
    r"api_index (gained|lost|changed the shape of) '([^']+)'"
)


class Change(StrEnum):
    """What happened to a name, in the comparison's words."""

    GAINED = "gained"
    LOST = "lost"
    RESHAPED = "changed the shape of"


#: The summary of the entry that lists each kind of name.
SUMMARIES: Final[Mapping[Change, str]] = {
    Change.GAINED: "public names added since {previous}",
    Change.RESHAPED: "public names whose signature or members changed since {previous}",
    Change.LOST: "public names removed since {previous}",
}


class Entry(BaseModel):
    """One change.

    Attributes:
        summary: What changed.
        symbols: The public names it concerns.
    """

    model_config = ConfigDict(frozen=True)

    summary: str
    symbols: tuple[str, ...] = ()


class ReleaseEntry(BaseModel):
    """One release, as changelog-v1 writes it.

    Attributes:
        version: The release.
        added: What it added.
        changed: What it changed.
        deprecated: What it deprecated.
        removed: What it removed.
    """

    model_config = ConfigDict(frozen=True)

    version: str
    added: tuple[Entry, ...] = ()
    changed: tuple[Entry, ...] = ()
    deprecated: tuple[Entry, ...] = ()
    removed: tuple[Entry, ...] = ()

    def with_names_of(self, other: ReleaseEntry) -> ReleaseEntry:
        """This release, with the entries of another that list names.

        Args:
            other: The release to take them from.

        Returns:
            The release: its own words first, then the names.
        """
        return self.model_copy(
            update={
                "added": self.added + _naming(other.added),
                "changed": self.changed + _naming(other.changed),
                "removed": self.removed + _naming(other.removed),
            }
        )


class Changelog(BaseModel):
    """The changelog-v1 document, without the stamp the build adds.

    Attributes:
        schema_url: The `$schema` pointer.
        schema_version: The document's shape.
        releases: The releases, newest first.
    """

    model_config = ConfigDict(frozen=True, validate_by_name=True)

    schema_url: str = Field(alias="$schema")
    schema_version: str
    releases: tuple[ReleaseEntry, ...]

    def release(self, version: str) -> ReleaseEntry:
        """One release.

        Args:
            version: Which.

        Returns:
            It, or an empty one when the document has none.
        """
        for release in self.releases:
            if release.version == version:
                return release
        return ReleaseEntry(version=version)

    def text(self) -> str:
        """The document as the file holds it.

        Returns:
            Indented JSON, without the empty lists.
        """
        return self.model_dump_json(by_alias=True, exclude_defaults=True, indent=2)


#: The document before the first run.
EMPTY: Final[Changelog] = Changelog(
    schema_url=SCHEMA_URL, schema_version=SCHEMA_VERSION, releases=()
)


def _naming(entries: Iterable[Entry]) -> tuple[Entry, ...]:
    """The entries that list public names.

    Args:
        entries: One section.

    Returns:
        Those with symbols.
    """
    return tuple(entry for entry in entries if entry.symbols)


def in_words(release: Release) -> ReleaseEntry:
    """What the release record says about one release.

    Args:
        release: The record.

    Returns:
        The release, with one entry for each thing the record says.
    """
    return ReleaseEntry(
        version=release.version,
        added=tuple(Entry(summary=text) for text in release.added),
        changed=tuple(Entry(summary=text) for text in release.changed),
        deprecated=tuple(
            Entry(summary=surface.describe()) for surface in release.deprecations()
        ),
        removed=tuple(Entry(summary=text) for text in release.removed),
    )


def compare(new: Path, previous: Path, check_id: str) -> CheckOutcome:
    """Compare two releases' public names, whatever the changelog says.

    The check reports the names the wheel's changelog leaves out. Once the
    changelog is complete it reports none, so it reads a copy of the wheel
    that ships no changelog.

    Args:
        new: The new release's wheel.
        previous: The last release's wheel.
        check_id: The check's id.

    Returns:
        The check's outcome, with a violation for every name that moved.
    """
    with tempfile.TemporaryDirectory() as folder:
        bare = Path(folder) / new.name
        with zipfile.ZipFile(new) as wheel, zipfile.ZipFile(bare, "w") as copy:
            for member in wheel.infolist():
                if Path(member.filename).name != MIRI_CHANGELOG_FILE:
                    copy.writestr(member, wheel.read(member))
        context = WheelContext(bare, previous_wheel=WheelContext(previous))
        return check_uncovered_delta(context, get_registry().get(check_id))


def names_moved(outcome: CheckOutcome, version: str, previous: str) -> ReleaseEntry:
    """The public names the comparison says a release moved.

    Args:
        outcome: What the comparison found.
        version: The release.
        previous: The release it was compared with.

    Returns:
        The release, with one entry for each kind of change.

    Raises:
        ComparisonError: When the check didn't run, or a finding names
            nothing this script knows how to read.
    """
    if outcome.skip_reason is SkipReason.CONDITION_NOT_APPLICABLE:
        return ReleaseEntry(version=version)
    if outcome.status is OutcomeStatus.SKIPPED:
        raise ComparisonError(
            f"{outcome.check_id} did not compare the releases: {outcome.skip_reason}"
        )
    names: dict[Change, list[str]] = {change: [] for change in Change}
    for violation in outcome.violations:
        match = CHANGED_NAME.search(violation.message)
        if match is None:
            raise ComparisonError(f"no name in this finding: {violation.message}")
        names[Change(match[1])].append(match[2])

    def listed(change: Change) -> tuple[Entry, ...]:
        """The entry for one kind of change.

        Args:
            change: Which.

        Returns:
            It, or nothing when no name changed that way.
        """
        if not names[change]:
            return ()
        summary = SUMMARIES[change].format(previous=previous)
        return (Entry(summary=summary, symbols=tuple(sorted(names[change]))),)

    return ReleaseEntry(
        version=version,
        added=listed(Change.GAINED),
        changed=listed(Change.RESHAPED),
        removed=listed(Change.LOST),
    )


def compose(
    record: Sequence[Release], written: Changelog, newest: ReleaseEntry
) -> Changelog:
    """The whole document.

    Args:
        record: The release record, oldest first.
        written: The document as it is now.
        newest: The names the newest release moved.

    Returns:
        Every release in the record, newest first, with its names.
    """
    releases = tuple(
        in_words(release).with_names_of(
            newest
            if release.version == newest.version
            else written.release(release.version)
        )
        for release in reversed(record)
    )
    return Changelog(
        schema_url=SCHEMA_URL, schema_version=SCHEMA_VERSION, releases=releases
    )


def main() -> int:
    """Write changelog.json from the release record and two wheels.

    Returns:
        1 when the wheels can't be compared, or the record has no
        release after the one compared with; 0 otherwise.
    """
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("new", type=Path, help="the new wheel")
    parser.add_argument("--previous", type=Path, required=True, help="the old wheel")
    parser.add_argument("--check", required=True, help="the check that finds changes")
    parser.add_argument("--changelog", type=Path, default=CHANGELOG_FILE)
    args = parser.parse_args()

    version = RELEASES[-1].version
    try:
        previous = parse_wheel_filename(args.previous.name)[1]
        if Version(version) <= previous:
            raise ComparisonError(
                f"the newest entry in RELEASES is {version}, and {previous} is out; "
                "add the next release there first"
            )
        outcome = compare(args.new, args.previous, args.check)
        newest = names_moved(outcome, version, str(previous))
        written = (
            Changelog.model_validate_json(args.changelog.read_bytes())
            if args.changelog.exists()
            else EMPTY
        )
    except (ComparisonError, OSError, ValueError, zipfile.BadZipFile) as error:
        print(f"  The changelog was not written: {error}", file=sys.stderr)
        return 1

    args.changelog.write_text(compose(RELEASES, written, newest).text() + "\n")
    print(f"  Wrote {args.changelog.name}: {version}, compared with {previous}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
