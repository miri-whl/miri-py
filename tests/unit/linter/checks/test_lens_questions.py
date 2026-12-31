"""What the substance lenses answer about themselves."""

from __future__ import annotations

from typing import Final

import pytest

from miri_py.features.score.engine.substance_lenses import (
    PATTERNS_FLOOR,
    DocsLens,
    DocstringAudit,
    ExamplesLens,
    PatternsLens,
    SurfaceLens,
)
from miri_py.features.score.engine.substance_scan import LayoutLens

#: Ten symbols in two subsystems, so the 30% target is three of them.
CORE: Final[frozenset[str]] = frozenset({"alpha", "beta", "gamma"})
REPORTING: Final[frozenset[str]] = frozenset(f"report_{n}" for n in range(7))


def _surface(names: frozenset[str] = CORE | REPORTING) -> SurfaceLens:
    """A declared surface whose headline symbols are `gamma` and `beta`.

    Args:
        names: Its symbols.

    Returns:
        The surface.
    """
    return SurfaceLens(
        names=names,
        label="declared",
        declared=True,
        index_entries=len(names),
        with_purpose=0,
        purpose_fraction=0.0,
        headline_symbols=("gamma", "beta"),
        by_module={"core": CORE, "reporting": REPORTING},
    )


def _examples(
    exercised: int,
    per_file_new: tuple[int, ...] = (),
    discoverable: tuple[str, ...] = (),
    orphaned: tuple[str, ...] = (),
) -> ExamplesLens:
    """Examples that exercise some symbols.

    Args:
        exercised: How many surface symbols they cover.
        per_file_new: What each of them added.
        discoverable: Those inside the package.
        orphaned: Those outside it.

    Returns:
        The lens.
    """
    return ExamplesLens(
        discoverable=discoverable,
        orphaned=orphaned,
        used=frozenset(),
        exercised=exercised,
        details=(),
        per_file_new=per_file_new,
    )


def _docs(teaching_total: int, silent: tuple[str, ...]) -> DocsLens:
    """Teaching docs, some of them without code.

    Args:
        teaching_total: How many files docs/ holds.
        silent: The names of those without a runnable block.

    Returns:
        The lens.
    """
    return DocsLens(
        files=teaching_total,
        total_bytes=0,
        words=frozenset(),
        mentioned=0,
        code_blocks=0,
        teaching_total=teaching_total,
        teaching_without_code=silent,
        self_contained_blocks=0,
        unbound_blocks=0,
        details=(),
    )


def _layout(
    strays: int = 0, payload: int = 0, index_misplaced: bool = False
) -> LayoutLens:
    """A layout with some files out of place.

    Args:
        strays: Misplaced teaching files.
        payload: Detached package data files.
        index_misplaced: Whether the example index is out of place.

    Returns:
        The lens.
    """
    return LayoutLens(
        misplaced={"docs": strays} if strays else {},
        misplaced_bytes=0,
        python=(),
        markdown=(),
        canonical_count=0,
        discoverable_examples=0,
        canonical_docs=0,
        misplaced_total=strays,
        orphaned_payload={"demo.data/data/tables": payload} if payload else {},
        index_misplaced=index_misplaced,
        score=None,
        details=(),
    )


@pytest.mark.unit
class TestTheSurface:
    """Size, overlap and what is left to cover."""

    def test_it_measures_what_is_covered(self) -> None:
        """Only its own symbols count, and a target asks for whole ones."""
        surface = _surface()

        assert surface.size == 10
        assert surface.named_in({"alpha", "unrelated"}) == {"alpha"}
        assert surface.share(3) == 0.3
        assert surface.short_of(0.3, 1) == 2
        assert surface.short_of(0.3, 8) == 0

    def test_an_empty_surface_owes_nothing(self) -> None:
        """Nothing is declared, so nothing is missing."""
        empty = _surface(frozenset())

        assert empty.share(0) == 0.0
        assert empty.short_of(0.3, 0) == 0

    def test_headline_symbols_come_first(self) -> None:
        """The rest follow only once every headline symbol is known."""
        surface = _surface()

        assert surface.to_teach_first({"gamma"}) == ["beta"]
        assert surface.to_teach_first(REPORTING | {"beta", "gamma"}) == ["alpha"]

    def test_untouched_subsystems_are_ranked_by_size(self) -> None:
        """The largest is first, and one used symbol takes a subsystem out."""
        surface = _surface()

        assert surface.untouched_modules(frozenset()) == ["reporting", "core"]
        assert surface.untouched_modules({"report_0"}) == ["core"]


@pytest.mark.unit
class TestTheLenses:
    """What each lens says is owed."""

    @pytest.mark.parametrize(
        ("exercised", "added", "files"),
        [(3, (1,), 0), (0, (), 1), (1, (1,), 2), (0, (2,), 2)],
    )
    def test_examples_owed_follow_the_median(
        self, exercised: int, added: tuple[int, ...], files: int
    ) -> None:
        """The gap to three symbols is priced in this package's own examples.

        Args:
            exercised: How many symbols are covered.
            added: What each example added.
            files: The examples owed.
        """
        assert _examples(exercised, added).files_owed(_surface()) == files

    def test_examples_are_all_orphaned_only_when_some_ship(self) -> None:
        """No example at all is a different problem from a misplaced one."""
        assert _examples(1, orphaned=("a.py",)).all_orphaned()
        assert not _examples(
            1, orphaned=("a.py",), discoverable=("b.py",)
        ).all_orphaned()
        assert not _examples(0).all_orphaned()

    def test_silent_docs_are_named_once_in_order(self) -> None:
        """Two files can share a name, and both still count in the share."""
        docs = _docs(4, ("b.md", "a.md", "b.md"))

        assert docs.silent_files() == ["b.md", "a.md"]
        assert docs.teaching_share() == 0.25
        assert _docs(0, ()).teaching_share() == 1.0

    @pytest.mark.parametrize(
        ("documented", "total", "thin"), [(0, 0, False), (8, 10, True), (9, 10, False)]
    )
    def test_docstrings_are_thin_below_the_target(
        self, documented: int, total: int, thin: bool
    ) -> None:
        """A wheel that defines nothing public owes no docstring.

        Args:
            documented: Definitions with a docstring.
            total: All public definitions.
            thin: Whether docstrings are owed.
        """
        audit = DocstringAudit(
            documented=documented, total=total, public_names=frozenset(), thinnest=()
        )

        assert audit.is_thin() is thin

    def test_patterns_are_thin_below_the_floor(self) -> None:
        """The floor itself is enough."""
        assert PatternsLens(total=PATTERNS_FLOOR - 1, naming_real=0).is_thin()
        assert not PatternsLens(total=PATTERNS_FLOOR, naming_real=0).is_thin()

    def test_the_layout_counts_every_move(self) -> None:
        """A misplaced index is a move, but it doesn't block the other rows."""
        index_only = _layout(index_misplaced=True)

        assert _layout(strays=2, payload=3, index_misplaced=True).files_to_move() == 6
        assert index_only.files_to_move() == 1
        assert not index_only.installs_outside()
        assert _layout(payload=1).installs_outside()
        assert _layout().files_to_move() == 0
