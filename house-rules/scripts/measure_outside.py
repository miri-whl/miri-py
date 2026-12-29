"""Measure `house-rules refactor outside` against classes a person has read.

    python house-rules/scripts/measure_outside.py            # the score
    python house-rules/scripts/measure_outside.py --unread   # what has no verdict yet

`outside-verdicts.txt` holds one line for each class that was read: `real` when
logic outside it belongs on it, `fine` when not, and why. The score says how many
of the classes graded A are real, and how many of the real ones are graded A.
"""

from __future__ import annotations

import argparse
import asyncio
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, replace
from enum import StrEnum
from itertools import chain
from pathlib import Path
from typing import Final

from house_rules.config import find_root, load_settings
from house_rules.constants import TEXT_ENCODING
from house_rules.refactor.outside import Outside, find_outside
from house_rules.refactor.spill import Grade, Spill

VERDICTS: Final[Path] = Path(__file__).with_name("outside-verdicts.txt")
#: This package's own source, which the repo's settings leave out. The rules were
#: tuned on the rest, so its score is the better guide to code they never saw.
OWN_SOURCE: Final[str] = "house-rules/src"
_COMMENT: Final[str] = "#"
_PLACES: Final[int] = 6
_WIDTH: Final[int] = 110
_PERCENT: Final[int] = 100


class Truth(StrEnum):
    """What a person concluded about a class."""

    REAL = "real"
    FINE = "fine"


@dataclass(frozen=True)
class Verdict:
    """A class a person has read.

    Attributes:
        truth: What they concluded.
        key: The class, as `path/to/file.py:Name`.
        why: The reason.
    """

    truth: Truth
    key: str
    why: str

    @classmethod
    def read_all(cls, path: Path) -> dict[str, Verdict]:
        """Read the verdicts.

        Args:
            path: The file.

        Returns:
            Each one, by its class.
        """
        found = {}
        for line in path.read_text(encoding=TEXT_ENCODING).splitlines():
            if not line.strip() or line.startswith(_COMMENT):
                continue
            truth, key, why = line.split(maxsplit=2)
            found[key] = cls(Truth(truth), key, why)
        return found


@dataclass(frozen=True)
class Score:
    """How the grades compare with the verdicts.

    Attributes:
        right: Graded A, and real.
        wrong: Graded A, and fine.
        missed: Real, and not graded A.
        unread: Listed, with no verdict yet.
    """

    right: tuple[str, ...]
    wrong: tuple[str, ...]
    missed: tuple[str, ...]
    unread: tuple[str, ...]

    @classmethod
    def of(cls, listed: Mapping[str, Spill], read: Mapping[str, Verdict]) -> Score:
        """Compare a scan with the verdicts.

        Args:
            listed: The classes the scan lists.
            read: The verdicts.

        Returns:
            The score.
        """
        top = {key for key, one in listed.items() if one.grade is Grade.FIX}
        real = {key for key, one in read.items() if one.truth is Truth.REAL}
        return cls(
            right=tuple(sorted(top & real)),
            wrong=tuple(sorted((top & read.keys()) - real)),
            missed=tuple(sorted(real - top)),
            unread=tuple(sorted(listed.keys() - read.keys())),
        )

    def lines(self, read: Mapping[str, Verdict]) -> Iterator[str]:
        """The score in text.

        Args:
            read: The verdicts, for the reasons.

        Yields:
            The lines.
        """
        yield _share("A grades that are real", len(self.right), len(self.wrong))
        yield _share("real classes graded A", len(self.right), len(self.missed))
        yield f"listed, not read yet: {len(self.unread)}"
        for heading, keys in (("False alarms", self.wrong), ("Missed", self.missed)):
            yield ""
            yield f"{heading} ({len(keys)}):"
            yield from (f"  {key}  {read[key].why}" for key in keys)


def _share(what: str, hits: int, others: int) -> str:
    """A count and its percentage.

    Args:
        what: What is counted.
        hits: How many are right.
        others: How many are not.

    Returns:
        The line.
    """
    total = hits + others
    return f"{what}: {hits} of {total} ({hits * _PERCENT // max(total, 1)}%)"


def _by_key(root: Path, found: Outside) -> dict[str, Spill]:
    """Name each listed class as the verdicts do.

    Args:
        root: The repo's root.
        found: The scan.

    Returns:
        The classes, by name.
    """
    return {
        f"{one.owner.region.path.relative_to(root).as_posix()}:{one.owner.name}": one
        for one in found.spills
    }


def _to_read(key: str, spill: Spill) -> Iterator[str]:
    """What a person needs to judge a class.

    Args:
        key: The class.
        spill: Its places.

    Yields:
        The class, then each place with the lines around it.
    """
    yield f"\n{spill.grade} {key} ({spill.owner.kind})"
    places = {(use.path, use.line): use for use in spill.uses}
    for (path, line), use in list(places.items())[:_PLACES]:
        rows = path.read_text(encoding=TEXT_ENCODING).splitlines()
        near = " / ".join(row.strip()[:_WIDTH] for row in rows[line - 2 : line + 1])
        yield f"    {use.function}: {near}"
    if len(places) > _PLACES:
        yield f"    and {len(places) - _PLACES} more"


def main() -> None:
    """Print the score, or the classes still to read."""
    parser = argparse.ArgumentParser(description="Measure `refactor outside`.")
    parser.add_argument("--unread", action="store_true", help="show what to read")
    options = parser.parse_args()
    settings = load_settings(find_root(Path.cwd()))
    verdicts = Verdict.read_all(VERDICTS)
    for paths in (settings.paths, (OWN_SOURCE,)):
        found = asyncio.run(find_outside(replace(settings, paths=paths)))
        listed = _by_key(settings.root, found)
        read = {key: one for key, one in verdicts.items() if key.startswith(paths)}
        score = Score.of(listed, read)
        lines = score.lines(read)
        if options.unread:
            lines = chain.from_iterable(
                _to_read(key, listed[key]) for key in score.unread
            )
        print(f"\n== {', '.join(paths)}")
        for line in lines:
            print(line)


if __name__ == "__main__":
    main()
