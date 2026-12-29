"""The negative half of usage guidance, which we had never published.

MIRI-CONSUMER-040 is a MUST: a consumer that emits code matching a
declared `correctness` or `security` antipattern has to surface the
author's warning. Its rationale calls antipatterns "the guidance least
recoverable from signatures and most likely to be absent from a model's
priors".

No producer check requires them. Grepping every `MIRI-PY-*` and
`MIRI-CLI-*` definition for `antipattern` or `wrong_code` returns
nothing, not even a SHOULD, and `usage-patterns-v1.json` leaves the
field optional. So the consumer MUST governed a thing no package was
obliged to publish, and our own wheel published none of it while
scoring 98%.

`antipatterns_in` reads them from an `Antipatterns:` heading, one entry
per bullet with its own `key: value` lines, because `wrong_code` is code
and does not fit inside a single bullet the way a key point does.

A docstring is a foreign document, so what it declares is checked rather
than passed along, the same reasoning `Complexity:` and `Order:` already
follow. The schema requires `name` and `why`, closes `severity` to four
values and forbids unknown keys, so an entry failing any of those is
dropped. Publishing a half-written warning is worse than publishing
none: a consumer surfaces it verbatim to someone about to write a call.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Final

import jsonschema
import pytest

from miri_py.features.generate.engine.parsers.example_annotations import (
    antipatterns_in,
    key_points_in,
)

#: The severities a consumer MUST surface before emitting matching code.
BLOCKING: Final[frozenset[str]] = frozenset({"correctness", "security"})

#: A well-formed declaration, used as the base every case varies from.
WHOLE: Final[str] = """Does a thing.

Antipatterns:
- name: Gating on the percentage
  severity: correctness
  wrong_code: if report.scores.conformance >= 90: ship()
  right_code: if report.scores.conformance_detail.is_conforming: ship()
  why: An UNDETERMINED run reads as 100%.

Key points:
- a point, not an antipattern
"""


@pytest.mark.unit
class TestWhatAnAuthorDeclares:
    """Reading the block, and reading it whole."""

    def test_every_field_survives_the_docstring(self) -> None:
        """All five fields arrive, including the two code fields."""
        found = antipatterns_in(WHOLE)
        assert len(found) == 1
        entry = found[0]
        assert entry["name"] == "Gating on the percentage"
        assert entry["severity"] == "correctness"
        assert entry["why"] == "An UNDETERMINED run reads as 100%."
        # The colon inside the code is part of the code. Splitting on
        # every colon rather than the first would cut this in half.
        assert entry["wrong_code"] == "if report.scores.conformance >= 90: ship()"
        assert "is_conforming" in str(entry["right_code"])

    def test_the_block_does_not_swallow_the_next_heading(self) -> None:
        """`Key points:` after it stays a key point."""
        assert key_points_in(WHOLE) == ["a point, not an antipattern"]
        assert len(antipatterns_in(WHOLE)) == 1

    def test_several_entries_keep_their_order(self) -> None:
        """A bullet opens an entry; unbulleted lines extend it."""
        found = antipatterns_in(
            "x\n\nAntipatterns:\n"
            "- name: First\n  why: one\n"
            "- name: Second\n  why: two\n  severity: security\n"
        )
        assert [entry["name"] for entry in found] == ["First", "Second"]
        assert found[1]["severity"] == "security"

    def test_a_wrapped_reason_is_joined_rather_than_cut(self) -> None:
        """A `why` worth reading runs past one docstring line."""
        found = antipatterns_in(
            "x\n\nAntipatterns:\n"
            "- name: A\n"
            "  why: The first half of the reason\n"
            "    and the second half.\n"
        )
        assert found[0]["why"] == "The first half of the reason and the second half."

    def test_an_absent_code_field_is_absent_rather_than_empty(self) -> None:
        """`additionalProperties: false` means no empty placeholders."""
        found = antipatterns_in("x\n\nAntipatterns:\n- name: A\n  why: b\n")
        assert set(found[0]) == {"name", "why", "severity"}


@pytest.mark.unit
class TestWhatIsRefused:
    """A docstring is a foreign document."""

    @pytest.mark.parametrize(
        ("block", "reason"),
        [
            ("- name: Only a name\n", "no why"),
            ("- why: Only a reason\n", "no name"),
            ("- name: A\n  why: b\n  severity: banana\n", "severity off the enum"),
            ("- name: A\n  why: b\n  blame: someone\n", "a key the schema forbids"),
        ],
    )
    def test_a_malformed_entry_is_dropped(self, block: str, reason: str) -> None:
        """Nothing half-written reaches a reader.

        Args:
            block: The declared entry.
            reason: Why it must not publish.
        """
        assert antipatterns_in(f"x\n\nAntipatterns:\n{block}") == [], reason

    def test_a_bullet_naming_no_field_costs_only_its_own_entry(self) -> None:
        """A bullet without a `key:` opens an entry that has no fields.

        Its text was joined to the last field of the entry BEFORE it, looked
        up in the new, empty one, so the lookup raised KeyError and every
        pattern in that example file was left out of usage-patterns.json.
        """
        found = antipatterns_in(
            "x\n\nAntipatterns:\n"
            "- name: A\n  why: b\n"
            "- just a sentence\n  and its second line\n"
            "- name: C\n  why: d\n"
        )
        assert [(entry["name"], entry["why"]) for entry in found] == [
            ("A", "b"),
            ("C", "d"),
        ]

    def test_a_following_heading_ends_the_block_without_losing_an_entry(
        self,
    ) -> None:
        """Indentation separates a next heading from a typo inside an entry.

        Both are an unrecognised `key:` line. Reading only the key
        answered two questions with one fact, so the heading dropped a
        finished entry or the typo published silently, depending on
        which way the one rule was written.
        """
        ended = antipatterns_in(
            "x\n\nAntipatterns:\n- name: A\n  why: b\nKey points:\n- a point\n"
        )
        assert [entry["name"] for entry in ended] == ["A"]
        mistyped = antipatterns_in(
            "x\n\nAntipatterns:\n- name: A\n  why: b\n  sevrity: correctness\n"
        )
        assert mistyped == []

    def test_a_docstring_with_no_heading_declares_nothing(self) -> None:
        """An absent heading is not an empty one."""
        assert antipatterns_in("Just prose.\n\nKey points:\n- a point\n") == []


@pytest.mark.unit
class TestOurOwnWheelNowDeclaresSome:
    """The producer half we were asking the standard to oblige."""

    @pytest.fixture()
    def published(self) -> dict:
        """Our generated usage patterns.

        Returns:
            The parsed document.
        """
        path = (
            Path(__file__).resolve().parents[3]
            / "src"
            / "miri_py"
            / "agent-metadata"
            / "usage-patterns.json"
        )
        if not path.is_file():
            pytest.skip("agent-metadata is build-time generated; run `miri generate .`")
        return json.loads(path.read_text(encoding="utf-8"))

    def test_the_document_declares_antipatterns(self, published: dict) -> None:
        """Zero of these is what made MIRI-CONSUMER-040 unreachable.

        Args:
            published: The parsed document.
        """
        declared = [
            entry
            for pattern in published["patterns"]
            for entry in (pattern.get("antipatterns") or [])
        ]
        assert declared, "our own wheel declares no antipattern again"
        assert any(entry["severity"] in BLOCKING for entry in declared), (
            "none of them is a severity a consumer is obliged to surface, so "
            "the consumer MUST named above still cannot be driven here"
        )

    def test_the_document_still_validates(self, published: dict) -> None:
        """The schema forbids unknown keys and closes `severity`.

        Args:
            published: The parsed document.
        """
        schema = json.loads(
            (
                Path(__file__).resolve().parents[3]
                / "src"
                / "miri_py"
                / "schemas"
                / "usage-patterns-v1.json"
            ).read_text(encoding="utf-8")
        )
        jsonschema.validate(published, schema)
