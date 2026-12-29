"""The scan for names nothing uses.

It asks two witnesses. The repo's text says where a name is written at all, and
Pyrefly says which of those places mean this name. A name is unused only when
nothing else writes it. One that is written elsewhere is listed apart, by what
those places are, because templates, settings and patched test paths name code
as text and Pyrefly reads none of them.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import StrEnum
from pathlib import Path
from typing import Final

from house_rules.config import Settings
from house_rules.constants import PYTHON_SUFFIX
from house_rules.refactor.git import repo_files
from house_rules.refactor.glance import Glance
from house_rules.refactor.lineage import Lineage
from house_rules.refactor.mentions import Form, Mention, WordIndex
from house_rules.refactor.names import (
    PROTOCOL,
    Definition,
    Excuse,
    definitions,
    is_test,
)
from house_rules.refactor.server import Pyrefly, running
from house_rules.refactor.source import read
from house_rules.refactor.wire import (
    AtPosition,
    Document,
    Method,
    RefactorError,
    Spot,
    UsesOf,
)


class Standing(StrEnum):
    """What the scan concludes about a name it lists."""

    UNUSED = "unused"
    SAME_NAME = "same-name"
    FOLLOWS = "used-by-unused"
    TESTS = "tests-only"
    EXPORTED = "exported-only"
    TEXT = "named-as-text"
    PASSING = "named-in-passing"

    @property
    def is_dead(self) -> bool:
        """Whether no code uses the name, so what it uses may go too.

        Returns:
            True when none does, not even a test.
        """
        return self in (Standing.UNUSED, Standing.SAME_NAME, Standing.FOLLOWS)

    @property
    def covers_members(self) -> bool:
        """Whether a class with this standing speaks for everything in it.

        Returns:
            True unless something written as text may use a part of it.
        """
        return self.is_dead or self in (Standing.TESTS, Standing.EXPORTED)


#: How a place writes a name that nothing runs.
_PASSING: Final[frozenset[Form]] = frozenset({Form.PROSE, Form.EXCLUDED})


@dataclass(frozen=True)
class Listed:
    """A name the scan lists.

    Attributes:
        definition: The name.
        standing: What the scan concludes.
        mentions: The places that led there, the likeliest use first.
    """

    definition: Definition
    standing: Standing
    mentions: tuple[Mention, ...] = ()

    def covers(self, other: Listed) -> bool:
        """Whether this entry already speaks for another.

        Args:
            other: The other name.

        Returns:
            True for a class and what it holds: that stands or goes with it.
        """
        return self.standing.covers_members and self.definition.owns(other.definition)


@dataclass(frozen=True)
class Scan:
    """What the scan found.

    Attributes:
        listed: The names, by standing, then file and line.
        defined: How many names the files define.
        asked: How many of them Pyrefly was asked about.
        excused: How many were left out, by reason.
        unread: Files that Python can't parse, which were left out.
    """

    listed: tuple[Listed, ...] = ()
    defined: int = 0
    asked: int = 0
    excused: Mapping[Excuse, int] = field(default_factory=dict)
    unread: tuple[Path, ...] = ()


@dataclass(frozen=True)
class _Evidence:
    """What is known about one name.

    Attributes:
        definition: The name.
        uses: Where code uses it, its own body left out.
        imports: Where it is only imported.
        others: The places that write the name and may mean this one: text, and
            code Pyrefly can't follow.
        shares_name: Whether other code has the same name.
    """

    definition: Definition
    uses: frozenset[Spot] = frozenset()
    imports: frozenset[Spot] = frozenset()
    others: tuple[Mention, ...] = ()
    shares_name: bool = False

    def explains(self, spot: Spot) -> bool:
        """Whether a place that writes the name is accounted for.

        Args:
            spot: The place.

        Returns:
            True for a use, an import, and the definition's own lines.
        """
        return spot in self.uses or spot in self.imports or self.definition.holds(spot)

    def uses_outside(self, others: Iterable[Definition]) -> frozenset[Spot]:
        """The uses that some definitions don't hold.

        Args:
            others: The definitions.

        Returns:
            The rest of its uses.
        """
        dead = tuple(others)
        return frozenset(
            spot for spot in self.uses if not any(one.holds(spot) for one in dead)
        )

    def imports_outside(self, files: Collection[Path]) -> frozenset[Spot]:
        """The imports that some files don't hold.

        Args:
            files: The files.

        Returns:
            The rest of its imports.
        """
        return frozenset(spot for spot in self.imports if spot.path not in files)


class _Judge:
    """Weighs the evidence about each name."""

    def __init__(self, index: WordIndex, server: Pyrefly) -> None:
        """Take the two witnesses.

        Args:
            index: Where the repo's text writes each name.
            server: Pyrefly, with every file open that defines a name.
        """
        self._index = index
        self._server = server
        self._meanings: dict[Spot, frozenset[Spot]] = {}

    async def evidence(self, names: Sequence[Definition]) -> list[_Evidence]:
        """Find what uses each name.

        Args:
            names: The names.

        Returns:
            Each name's uses. The other places that write it are there only
            when no code outside the tests uses it.
        """
        places = [(one, position) for one in names for position in one.positions]
        answers = await self._server.ask_all(
            Method.REFERENCES,
            [UsesOf(Document(one.path.as_uri()), position) for one, position in places],
        )
        found: dict[Definition, set[Spot]] = {one: set() for one in names}
        for (one, _), answer in zip(places, answers, strict=True):
            found[one] |= Spot.read_all(answer)
        return [await self._sorted(one, spots) for one, spots in found.items()]

    async def _sorted(self, one: Definition, found: Iterable[Spot]) -> _Evidence:
        """Tell a name's uses from its imports.

        Args:
            one: The name.
            found: Where Pyrefly says it is used.

        Returns:
            The evidence.
        """
        spots = frozenset(s for s in found if not one.holds(s))
        imports = frozenset(spot for spot in spots if self._only_imports(spot, one))
        known = _Evidence(one, spots - imports, imports)
        if not all(map(self._index.is_in_tests, known.uses)):
            return known
        return await self.with_mentions(known)

    async def with_mentions(self, known: _Evidence) -> _Evidence:
        """Look at every other place that writes a name.

        Args:
            known: What Pyrefly's list of uses said.

        Returns:
            The same evidence with the places it doesn't explain, and the uses
            the list left out.
        """
        one = known.definition
        importers = {one.path, *(spot.path for spot in known.imports)}
        rest = [
            mention
            for mention in self._index.mentions(one.word)
            if not known.explains(mention.spot)
        ]
        code = [mention for mention in rest if mention.form is Form.CODE]
        others = [
            mention
            for mention in rest
            if mention.form is not Form.CODE
            and (mention.form is not Form.EXPORT or mention.spot.path in importers)
        ]
        await self._learn([mention.spot for mention in code], one.word)
        own = {Spot(one.path, position) for position in one.positions}
        unclear = [one for one in code if not self._meanings[one.spot]]
        missed = {m.spot for m in code if not own.isdisjoint(self._meanings[m.spot])}
        return replace(
            known,
            uses=known.uses | missed,
            others=(*unclear, *others),
            shares_name=len(rest) > len(unclear) + len(others) + len(missed),
        )

    async def _learn(self, spots: Iterable[Spot], word: str) -> None:
        """Ask what a name stands for at each place, once.

        An import Pyrefly can't resolve comes back as the import itself, which
        tells nothing, so it is kept as no answer.

        Args:
            spots: Where it is written.
            word: The name.
        """
        new = [spot for spot in spots if spot not in self._meanings]
        for path in dict.fromkeys(spot.path for spot in new):
            await self._server.show(path)
        answers = await self._server.ask_all(
            Method.DEFINITION,
            [AtPosition(Document(one.path.as_uri()), one.position) for one in new],
        )
        for spot, answer in zip(new, answers, strict=True):
            code = self._index.code(spot.path)
            self._meanings[spot] = frozenset(
                found
                for found in Spot.read_all(answer)
                if found.path != spot.path or not code.imported(found.position, word)
            )

    def _only_imports(self, spot: Spot, one: Definition) -> bool:
        """Whether a use is an import and nothing more.

        Args:
            spot: The use.
            one: The name.

        Returns:
            True for an import. One that renames it, in a file that goes on to
            use the new name, is a use: Pyrefly lists none after the import.
        """
        found = self._index.code(spot.path).imported(spot.position, one.word)
        return found is not None and not found.is_used_under_another_name

    def is_written_inside(self, one: Definition, others: Iterable[Definition]) -> bool:
        """Whether other definitions write a name.

        Args:
            one: The name.
            others: The definitions.

        Returns:
            True when the text of one of them holds the word.
        """
        return any(
            other.holds(place.spot)
            for other in others
            for place in self._index.placed(other.path, one.word)
        )

    def verdict(
        self, known: _Evidence, ignoring: Iterable[Definition] = ()
    ) -> Listed | None:
        """Conclude what a name's evidence says.

        Args:
            known: The evidence.
            ignoring: Names whose own code doesn't count as a use.

        Returns:
            The name as the scan lists it, or None when something uses it.
        """
        uses = known.uses_outside(ignoring)
        if not all(map(self._index.is_in_tests, uses)):
            return None
        tested = uses | {s for s in known.imports if self._index.is_in_tests(s)}
        emptied = {spot.path for spot in known.uses - uses}
        exports = known.imports_outside(emptied) - tested
        prose = [one for one in known.others if one.form in _PASSING]
        exported = [one for one in known.others if one.form is Form.EXPORT]
        text = [
            one
            for one in known.others
            if one.form in (Form.CODE, Form.BINDING)
            and not (tested and self._index.is_in_tests(one.spot))
        ]
        listed = known.definition
        text.sort(key=lambda one: self._index.is_in_tests(one.spot))
        if text:
            return Listed(listed, Standing.TEXT, (*text, *prose))
        if tested:
            return Listed(listed, Standing.TESTS, _as_code(tested))
        if exports or exported:
            return Listed(listed, Standing.EXPORTED, (*_as_code(exports), *exported))
        if prose:
            return Listed(listed, Standing.PASSING, tuple(prose))
        if known.uses:
            return Listed(listed, Standing.FOLLOWS, _as_code(known.uses))
        if known.shares_name:
            return Listed(listed, Standing.SAME_NAME)
        return Listed(listed, Standing.UNUSED)


def _as_code(spots: Iterable[Spot]) -> tuple[Mention, ...]:
    """Places in the code, sorted.

    Args:
        spots: The places.

    Returns:
        A mention for each.
    """
    return tuple(Mention(Form.CODE, spot) for spot in sorted(spots))


async def find_unused(settings: Settings, paths: Iterable[Path] = ()) -> Scan:
    """Find the functions, methods, classes and constants nothing uses.

    Args:
        settings: The repo's settings, for its root and the files it scans.
        paths: The files and folders whose names to judge; the repo's own
            `paths` when empty. Uses are looked for in the whole repo.

    Returns:
        What it found.

    Raises:
        RefactorError: git or Pyrefly failed.
    """
    given = tuple(paths) or tuple(settings.root / one for one in settings.paths)
    defined = _Defined.read(settings, given)
    judged, excused = defined.judged(), defined.excused()
    if not judged:
        return Scan((), len(defined.names), 0, excused, defined.unread)
    index = WordIndex.build(settings, {PROTOCOL, *(one.word for one in judged)})
    async with running(settings.root) as server:
        first = next((one for one in judged if not one.is_constant), judged[0])
        await server.open(first.landmark)
        for path in sorted({one.path for one in judged}):
            await server.show(path)
        judge, glance = _Judge(index, server), Glance(defined.names, index)
        lineage = Lineage(defined.names, index, server)
        alone = [one for one in judged if one.is_only_defined(index.count(one.word))]
        settled = frozenset(alone)
        shared = [one for one in judged if one not in settled]
        in_use = [one for one in shared if glance.is_used(one)]
        settled |= frozenset(in_use)
        asked = [one for one in shared if one not in settled]
        known = [_Evidence(one) for one in alone]
        known += await judge.evidence(asked)
        listed: list[Listed] = []
        for one in known:
            found = judge.verdict(one)
            if found is None:
                continue
            excuse = await lineage.excuse(one.definition)
            if excuse is None:
                listed.append(found)
                continue
            excused[excuse] += 1
        listed += await _followers(judge, lineage, known, listed, in_use)
    return Scan(
        listed=_without_members(listed),
        defined=len(defined.names),
        asked=len(asked),
        excused=excused,
        unread=defined.unread,
    )


@dataclass(frozen=True)
class _Defined:
    """What some files define.

    Attributes:
        names: The names.
        unread: The files Python can't parse.
    """

    names: tuple[Definition, ...]
    unread: tuple[Path, ...]

    @classmethod
    def read(cls, settings: Settings, given: tuple[Path, ...]) -> _Defined:
        """Read the names some files define.

        Args:
            settings: The repo's settings, for the files it excludes.
            given: The files and folders to read.

        Returns:
            The names, and the files that don't parse.

        Raises:
            RefactorError: git failed.
        """
        found: list[Definition] = []
        unread: list[Path] = []
        for path in repo_files(settings):
            inside = path.relative_to(settings.root)
            if path.suffix != PYTHON_SUFFIX or settings.is_excluded(inside.as_posix()):
                continue
            if not any(path.is_relative_to(one) for one in given):
                continue
            try:
                source = read(path)
                found += definitions(path, source, is_test(inside, source))
            except (RefactorError, ValueError):
                unread.append(path)
        return cls(tuple(found), tuple(unread))

    def judged(self) -> list[Definition]:
        """The names the scan judges.

        Returns:
            Those without an excuse.
        """
        return [one for one in self.names if one.is_judged]

    def excused(self) -> Counter[Excuse]:
        """How many names the scan leaves out.

        Returns:
            The number for each reason.
        """
        return Counter(one.excuse for one in self.names if one.excuse is not None)


async def _followers(
    judge: _Judge,
    lineage: Lineage,
    known: Sequence[_Evidence],
    listed: Sequence[Listed],
    in_use: Sequence[Definition],
) -> list[Listed]:
    """Find what only unused names use, and what only those use in turn.

    Args:
        judge: Weighs the evidence.
        lineage: Knows what a class needs.
        known: The evidence about the names Pyrefly was asked about.
        listed: The names listed already.
        in_use: The names whose use was plain, so nothing was asked. The use
            may be in an unused name.

    Returns:
        The names that nothing would use once the unused ones are gone.
    """
    done = {one.definition for one in listed}
    evidence, waiting = list(known), list(in_use)
    dead = [one.definition for one in listed if one.standing.is_dead]
    found: list[Listed] = []
    fresh = dead
    while fresh:
        doubtful, rest = list[Definition](), list[Definition]()
        for name in waiting:
            inside = judge.is_written_inside(name, fresh)
            (doubtful if inside else rest).append(name)
        waiting = rest
        evidence += await judge.evidence(doubtful)
        fresh = []
        for one in evidence:
            if one.definition in done or judge.verdict(one, dead) is None:
                continue
            done.add(one.definition)
            verdict = judge.verdict(await judge.with_mentions(one), dead)
            if verdict is None or verdict.standing is not Standing.FOLLOWS:
                continue
            if await lineage.excuse(one.definition) is None:
                found.append(verdict)
                fresh.append(one.definition)
        dead = [*dead, *fresh]
    return found


def _without_members(listed: Iterable[Listed]) -> tuple[Listed, ...]:
    """Leave out what a listed class holds: it stands or goes with the class.

    Args:
        listed: The names.

    Returns:
        The rest, by standing, then private names first, then place.
    """
    kept = tuple(listed)
    classes = [one for one in kept if one.definition.is_class]
    order = list(Standing)
    return tuple(
        sorted(
            (one for one in kept if not any(whole.covers(one) for whole in classes)),
            key=lambda one: (
                order.index(one.standing),
                not one.definition.is_private,
                one.definition.path,
                one.definition.line,
            ),
        )
    )
