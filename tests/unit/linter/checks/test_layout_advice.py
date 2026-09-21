"""The layout card must not advise against the report's own verdict.

Both findings here came from the miri-standard maintainers scoring
their definitions wheel with miri-py 0.6.0. Neither was visible from
reading our source — they were read off a report, which is the only
place the contradiction existed.
"""

from pathlib import Path

import pytest

from miri_py.linter.checks.constants import (
    CONDITION_NOT_APPLICABLE,
    CONDITION_UNDETERMINED,
)
from miri_py.linter.checks.substance_layout import _index_slot, _target_slot


@pytest.mark.unit
class TestConditionalDocumentsAreNotOwed:
    """A document the standard excuses must not be reported as owed.

    For a first release the check table said MIRI-PY-009
    `condition_not_applicable` and the layout card said "still owed:
    migration-guide.json", in the same run. A producer acts on the
    advice, not the verdict — and following it manufactures a vacuous
    artifact: a migration guide with empty lists and zero counts
    validates against its schema, which is the exact shape the
    vacuous-conformance round exists to kill.
    """

    def test_a_not_applicable_document_leaves_the_denominator(self) -> None:
        """Its check excludes it from conformance; the card agrees."""
        node = _target_slot(
            "  agent-metadata/",
            present=3,
            missing=["migration-guide.json"],
            note_when_full="core documents shipped",
            conditions={"migration-guide.json": CONDITION_NOT_APPLICABLE},
        )
        assert node.unit == "of 3 core document(s)"
        assert "still owed" not in node.note
        assert "not owed by this release" in node.note

    def test_an_undetermined_document_stays_in_the_denominator(self) -> None:
        """Not knowing is not the same as not owing."""
        node = _target_slot(
            "  agent-metadata/",
            present=3,
            missing=["changelog.json"],
            note_when_full="core documents shipped",
            conditions={"changelog.json": CONDITION_UNDETERMINED},
        )
        assert node.unit == "of 4 core document(s)"
        assert "undetermined this run" in node.note
        assert "still owed" not in node.note

    def test_a_document_with_no_verdict_is_plainly_owed(self) -> None:
        """The excuse is a verdict, not a default."""
        node = _target_slot(
            "  agent-metadata/",
            present=3,
            missing=["usage-patterns.json"],
            note_when_full="core documents shipped",
            conditions={},
        )
        assert node.unit == "of 4 core document(s)"
        assert "still owed: usage-patterns.json" in node.note


@pytest.mark.unit
class TestAMisplacedIndexReadsAsAMove:
    """`AGENT_EXAMPLES.json` at the package root is a move, not a build.

    The card reported it as absent and advised "miri build generates it
    once examples are in-package" — naming a cause that was not the
    producer's and sending them to look at examples that were fine.
    They had written the file; it was just where no consumer reads.
    """

    def test_the_advice_names_the_move(self, tmp_path: Path) -> None:
        """The note points at the stray path, not at the examples."""
        from tests.unit.linter.checks.test_implementations import build_wheel

        wheel = build_wheel(
            tmp_path,
            {"demo/AGENT_EXAMPLES.json": '{"version": "1.0", "examples": []}'},
        )
        from miri_py.linter.checks.context import WheelContext

        context = WheelContext(wheel)
        node = _index_slot(context)

        assert node.status == "misplaced"
        assert "demo/AGENT_EXAMPLES.json" in node.note
        assert "miri build generates it" not in node.note
