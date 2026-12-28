"""The fields every agent-metadata document carries, and documents that aren't one.

MIRI-PY-011 and MIRI-PY-012 read `generated_at` and `sdk_version` off every
JSON document a wheel ships, and MIRI-PY-007 and MIRI-PY-041 judge a whole
document. All four quote what the wheel wrote, and a document that is a
list or a string is reported by the checks that own it, not by these two.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Final

import pytest
from pydantic import JsonValue

from miri_py.features.score.engine import CheckOutcome
from miri_py.features.score.engine.context import WheelContext
from miri_py.features.score.engine.implementations.agent_metadata import (
    check_build_time_generation,
    check_version_coherence,
)
from miri_py.features.score.engine.implementations.freshness import (
    check_changelog_valid,
)
from miri_py.features.score.engine.implementations.tiered import check_manifest_tiered
from tests.unit.linter.checks.test_implementations import build_wheel, definition_of

METADATA: Final[str] = "example_pkg/agent-metadata"
DOCUMENT: Final[str] = "extra.json"


def _context(folder: Path, basename: str, document: JsonValue) -> WheelContext:
    """A wheel shipping one document beside the valid ones.

    Args:
        folder: Where to build the wheel.
        basename: The document's name.
        document: What it holds.

    Returns:
        A context over the wheel.
    """
    member = f"{METADATA}/{basename}"
    return WheelContext(build_wheel(folder, {member: json.dumps(document)}))


def _said(outcome: CheckOutcome, basename: str) -> list[str]:
    """What a check said about one document.

    Args:
        outcome: The check's outcome.
        basename: The document's name.

    Returns:
        The messages, in order.
    """
    return [found.message for found in outcome.violations if found.location == basename]


@pytest.mark.unit
class TestAStampOfTheWrongType:
    """A stamp is quoted as the wheel wrote it."""

    @pytest.mark.parametrize(
        ("document", "problem"),
        [
            ({"sdk_version": "9.9"}, "sdk_version '9.9' != wheel version '1.2.0'"),
            ({"sdk_version": 3}, "sdk_version 3 != wheel version '1.2.0'"),
            ({"sdk_version": False}, "sdk_version False != wheel version '1.2.0'"),
            (
                {"sdk_version": ["1.2.0"]},
                "sdk_version ['1.2.0'] != wheel version '1.2.0'",
            ),
        ],
    )
    def test_another_version_is_quoted_as_written(
        self, tmp_path: Path, document: JsonValue, problem: str
    ) -> None:
        """MIRI-PY-012 names the value, not a string made of it.

        Args:
            tmp_path: Where the wheel is built.
            document: The document.
            problem: What the check says about it.
        """
        outcome = check_version_coherence(
            _context(tmp_path, DOCUMENT, document),
            definition_of(check_version_coherence),
        )

        assert _said(outcome, DOCUMENT) == [problem]

    @pytest.mark.parametrize(
        "document", [{"sdk_version": "1.2.0"}, {"sdk_version": None}, {}, [], "x", None]
    )
    def test_no_version_is_no_disagreement(
        self, tmp_path: Path, document: JsonValue
    ) -> None:
        """An absent version, or a document with no fields, claims nothing.

        Args:
            tmp_path: Where the wheel is built.
            document: The document.
        """
        outcome = check_version_coherence(
            _context(tmp_path, DOCUMENT, document),
            definition_of(check_version_coherence),
        )

        assert _said(outcome, DOCUMENT) == []

    @pytest.mark.parametrize(
        ("document", "problems"),
        [
            ({}, ["generated_at is absent"]),
            ({"generated_at": None}, ["generated_at 'None' is not an ISO timestamp"]),
            ({"generated_at": [1]}, ["generated_at '[1]' is not an ISO timestamp"]),
            ([], []),
            ("x", []),
        ],
    )
    def test_a_null_timestamp_is_not_an_absent_one(
        self, tmp_path: Path, document: JsonValue, problems: list[str]
    ) -> None:
        """MIRI-PY-011 tells a missing key from a value it can't read.

        Args:
            tmp_path: Where the wheel is built.
            document: The document.
            problems: What the check says about it.
        """
        outcome = check_build_time_generation(
            _context(tmp_path, DOCUMENT, document),
            definition_of(check_build_time_generation),
        )

        assert _said(outcome, DOCUMENT) == problems


@pytest.mark.unit
class TestADocumentThatIsNotAnObject:
    """It parses, and there is still no document to judge."""

    @pytest.mark.parametrize("document", [[], "x", 3, None])
    def test_a_manifest_reads_as_missing(
        self, tmp_path: Path, document: JsonValue
    ) -> None:
        """MIRI-PY-007 asks for the manifest.

        Args:
            tmp_path: Where the wheel is built.
            document: What the manifest holds.
        """
        outcome = check_manifest_tiered(
            _context(tmp_path, "sdk-manifest.json", document),
            definition_of(check_manifest_tiered),
        )

        assert [found.message for found in outcome.violations] == [
            "no sdk-manifest.json in agent-metadata/"
        ]

    @pytest.mark.parametrize("document", [[], "x", 3, None])
    def test_a_changelog_reads_as_missing(
        self, tmp_path: Path, document: JsonValue
    ) -> None:
        """MIRI-PY-041 asks for the changelog.

        Args:
            tmp_path: Where the wheel is built.
            document: What the changelog holds.
        """
        context = _context(tmp_path, "changelog.json", document)
        context.previous_wheel = context

        outcome = check_changelog_valid(context, definition_of(check_changelog_valid))

        assert [found.message for found in outcome.violations] == [
            "a previous release exists and agent-metadata/ ships no changelog.json"
        ]
