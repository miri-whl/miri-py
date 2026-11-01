"""Help text must not sell a document the standard withdrew.

`api-graph.json` was withdrawn in 0.7.3 — MIRI-PY-010 is a tombstone and
the Discovery Contract's `graph` operation reads the declared code index
instead. `core/generator.py` absorbed that correctly: a graph left over
from an earlier release is REMOVEd, so its `generated_at` cannot drift
against the rest of the set and trip MIRI-PY-011.

The CLI did not. `miri build --help` listed `miri build --api-graph`
among five recommended examples and described the document as "Optional
in the standard", which had been true until 0.7.3 and was the reason
nobody re-read it. A producer following the help shipped a document that
scores nothing.

This is deliberately not derived from the registry. A withdrawn check
does not imply a withdrawn document: MIRI-PY-016 is withdrawn while
`AGENT_EXAMPLES.json` is very much alive, its both-ways join now carried
by 014's T3. Deriving "withdrawn documents" from withdrawn checks would
flag the examples file and be wrong.

The flag itself stays — consumers that still read a graph can ask for
one — so the control asserts it was not quietly deleted.
"""

from __future__ import annotations

import re
from typing import Final

import pytest
from click.testing import CliRunner

from miri_py.cli.main import miri

#: The withdrawn document and the flag that writes it.
DOCUMENT: Final[str] = "api-graph.json"
FLAG: Final[str] = "--api-graph"

#: An example line offers a command to copy: `miri build --api-graph`.
#: Matched on the invocation rather than the flag alone, so the option's
#: own entry in the table does not count as an endorsement.
EXAMPLE: Final[re.Pattern[str]] = re.compile(r"miri build\s+--api-graph")


def _help() -> str:
    """Rendered `miri build --help`, unwrapped.

    Rich hard-wraps the panel, so a phrase can be split across lines.
    Collapsing whitespace lets an assertion match the sentence a reader
    sees rather than the column the terminal chose.

    Returns:
        The help text with runs of whitespace and box borders collapsed.
    """
    result = CliRunner().invoke(miri, ["build", "--help"])
    stripped = result.output.replace("│", " ").replace("╮", " ").replace("╯", " ")
    return re.sub(r"\s+", " ", stripped)


@pytest.mark.unit
class TestTheWithdrawalIsDisclosed:
    """A reader of the help must learn the document is withdrawn."""

    def test_the_flag_help_names_the_withdrawal(self) -> None:
        """It said "Optional in the standard" — true until 0.7.3."""
        text = _help()

        assert DOCUMENT in text, f"{DOCUMENT} vanished from the help entirely"
        assert "WITHDRAWN" in text or "withdrawn" in text, (
            f"the help describes {DOCUMENT} without saying it was withdrawn: "
            "a producer reading this ships a document that scores nothing"
        )

    def test_no_example_invites_the_reader_to_ship_one(self) -> None:
        """The regression: it sat in the examples beside `--verify`.

        An examples block is a recommendation, not a reference — a flag
        listed there reads as the thing to do.
        """
        offending = EXAMPLE.search(_help())

        assert offending is None, (
            "`miri build --help` offers the withdrawn document as an example "
            "to copy; the flag belongs in the option table only"
        )


@pytest.mark.unit
class TestTheCapabilitySurvives:
    """The control: disclosure, not removal."""

    def test_the_flag_is_still_accepted(self) -> None:
        """Consumers that still read a graph can ask for one.

        Without this, deleting the flag outright would satisfy both
        assertions above while removing a capability nobody retired.
        """
        assert FLAG in _help(), f"{FLAG} was removed rather than documented"
