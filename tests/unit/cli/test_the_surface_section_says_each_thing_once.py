"""Each notice under the symbol table says its own thing, in reading order.

The section was one function of 336 lines, and five of its branches had
no test here. Each kind of notice is its own function now, so these
tests hold what a reader sees: which notices appear, in what order, and
which of them stay quiet.
"""

from __future__ import annotations

import io

import pytest
from rich.console import Console

from miri_framework.consume.models import ConsumptionBrief, ReachRoot, SymbolFinding
from miri_framework.consume.pointers import DeclaredPointer
from miri_framework.consume.vocabulary import SymbolStatus
from miri_py.features.consume.cli.surface import DISPUTE_SUMMARY_FLOOR, render_symbols

HOSTILE_PATH = "../../etc/passwd"


def _shown(brief: ConsumptionBrief) -> str:
    """Render the surface section on a console too wide to wrap.

    Args:
        brief: The brief to render.

    Returns:
        What a reader would see, as plain text.
    """
    out = io.StringIO()
    render_symbols(Console(file=out, width=1000, no_color=True), brief)
    return out.getvalue()


def _brief(*symbols: SymbolFinding) -> ConsumptionBrief:
    """Build a brief that holds the given symbols and nothing else.

    Args:
        symbols: The findings.

    Returns:
        The brief.
    """
    return ConsumptionBrief(package="sdk", symbols=list(symbols))


def _filed_under(declared: str) -> SymbolFinding:
    """Build a symbol found in another file than the index declared.

    Args:
        declared: The file the index gave.

    Returns:
        The finding.
    """
    return SymbolFinding(
        name="Client",
        status=SymbolStatus.VERIFIED_PRESENT,
        location="client.py:4",
        declared_file=declared,
        pointer=DeclaredPointer.classify(declared),
    )


def _called_differently(name: str) -> SymbolFinding:
    """Build a symbol whose index signature isn't the source's.

    Args:
        name: The symbol's name.

    Returns:
        The finding.
    """
    return SymbolFinding(
        name=name,
        status=SymbolStatus.VERIFIED_PRESENT,
        location="calls.py:1",
        signature=f"{name}(host, port)",
        declared_signature=f"{name}(host)",
    )


@pytest.mark.unit
class TestAnEmptySection:
    """W4: silence reads as "the package has no such symbol"."""

    def test_a_query_that_matched_nothing_is_reported(self) -> None:
        """The reader asked, so they get an answer."""
        brief = ConsumptionBrief(package="sdk", index_was_filtered=True)

        assert "Your query matched no entry in the index" in _shown(brief)

    def test_no_query_prints_nothing(self) -> None:
        """Nobody asked, so there is nothing to report."""
        assert _shown(ConsumptionBrief(package="sdk")) == ""


@pytest.mark.unit
class TestASymbolFoundElsewhere:
    """The index names one file and the source has it in another."""

    def test_the_row_does_not_say_verified(self) -> None:
        """The description may belong to another definition."""
        shown = _shown(_brief(_filed_under("transport.py")))

        assert "found elsewhere" in shown
        assert "verified" not in shown

    def test_a_safe_declared_path_is_named(self) -> None:
        """Both files are given, so the reader can compare them."""
        shown = _shown(_brief(_filed_under("transport.py")))

        assert "under transport.py; a definition of that name was found" in shown

    def test_a_hostile_declared_path_is_withheld(self) -> None:
        """The disagreement is stated without printing the path."""
        shown = _shown(_brief(_filed_under(HOSTILE_PATH)))

        assert "under a path it declared but which was withheld" in shown
        assert HOSTILE_PATH not in shown


@pytest.mark.unit
class TestSignatureDisputes:
    """C7: one cause, reported once per symbol, buried the rest."""

    def test_below_the_floor_each_symbol_has_a_line(self) -> None:
        """With only a couple, naming each one is useful."""
        names = [f"call{n}" for n in range(DISPUTE_SUMMARY_FLOOR - 1)]

        shown = _shown(_brief(*map(_called_differently, names)))

        assert "This index disagrees with the source" not in shown
        for name in names:
            assert f"{name}(host)" in shown

    def test_at_the_floor_one_line_covers_them_all(self) -> None:
        """The summary counts them, names them and drops the detail."""
        names = [f"call{n}" for n in range(DISPUTE_SUMMARY_FLOOR)]

        shown = _shown(_brief(*map(_called_differently, names)))

        assert f"how {DISPUTE_SUMMARY_FLOOR} symbols are called: " in shown
        assert ", ".join(names) in shown
        assert f"{names[0]}(host)" not in shown


@pytest.mark.unit
class TestNearMatches:
    """C21: eight names with no count read as the whole answer."""

    @pytest.mark.parametrize(
        ("total", "expected"),
        [
            pytest.param(2, "These look close: Alert, Alarm.", id="all-shown"),
            pytest.param(
                16,
                "These look close 2 of 16, closest first: Alert, Alarm.",
                id="cut",
            ),
        ],
    )
    def test_a_cut_list_gives_its_total(self, total: int, expected: str) -> None:
        """A full list needs no count, and a cut one does."""
        finding = SymbolFinding(
            name="Alrt",
            evidence="not-in-source",
            near_matches=("Alert", "Alarm"),
            near_matches_total=total,
        )

        assert expected in _shown(_brief(finding))


@pytest.mark.unit
class TestReadingOrder:
    """The notices are a list now, so their order is easy to change."""

    def test_the_notices_keep_their_order(self) -> None:
        """Where it is, how to reach it, then what went unanswered."""
        brief = ConsumptionBrief(
            package="sdk",
            symbols=[
                SymbolFinding(
                    name="missing",
                    evidence="not-in-source",
                    near_matches=("mission",),
                    near_matches_total=1,
                ),
                _called_differently("connect"),
                _filed_under("transport.py"),
            ],
            reach_roots=[ReachRoot(name="Session", signature="Session(url)")],
        )

        shown = _shown(brief)

        places = [
            shown.index(text)
            for text in (
                "How to call them",
                "The index files Client",
                "Session(url)",
                "connect(host)",
                "Nothing is named missing",
            )
        ]
        assert places == sorted(places)
