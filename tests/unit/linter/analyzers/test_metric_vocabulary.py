"""Producer and consumer must agree on metric names.

An analyzer writes `{"pep8_compliance": …}` in `linter/analyzers/`;
`QualityAssessmentValidator` reads it in `linter/validators/` and feeds
the result into a score weighted at 0.15. Nothing linked the two
spellings. A rename or typo on either side would not fail — it would
yield the `.get(..., 0.0)` fallback and grade the package as though the
check had run and returned the worst possible result.

`AnalyzerMetric` is the shared vocabulary. These tests are what makes it
binding: a member nobody publishes is a reader waiting forever for a
value it will never receive.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from miri_py.linter.constants.metrics import AnalyzerMetric

LINTER_ROOT = Path(__file__).resolve().parents[4] / "src" / "miri_py" / "linter"


def _string_literals(root: Path) -> set[str]:
    """Every string literal appearing under a directory.

    Args:
        root: The directory to scan.

    Returns:
        The literals.
    """
    found: set[str] = set()
    for source in root.rglob("*.py"):
        try:
            tree = ast.parse(source.read_text(encoding="utf-8"))
        except (OSError, SyntaxError, ValueError):
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                found.add(node.value)
    return found


def _document_fields() -> set[str]:
    """Every key the analyzers' metrics documents can publish.

    Returns:
        The union of every document model's field names.
    """
    from miri_py.linter.analyzers.findings import documents

    fields: set[str] = set()
    for name in dir(documents):
        candidate = getattr(documents, name)
        model_fields = getattr(candidate, "model_fields", None)
        if isinstance(model_fields, dict):
            fields |= set(model_fields)
    return fields


class TestTheVocabularyIsHonest:
    """Members mean something on both sides."""

    @pytest.mark.unit
    def test_every_scored_metric_is_published_by_an_analyzer(self) -> None:
        """A scored metric nobody writes is a permanent zero.

        Weighted into the quality score, an unpublished metric does not
        read as missing — it reads as a failed check.
        """
        # Asked of the document models rather than by scanning the
        # analyzers for string literals: the keys are field names now,
        # so the models are both the source of truth and a stronger
        # check than a text scan.
        published = _document_fields()

        missing = [
            metric.value
            for metric in AnalyzerMetric.scored_metrics()
            if metric.value not in published
        ]

        assert missing == [], (
            f"scored metrics no analyzer publishes: {missing} — each is a "
            "guaranteed 0.0 inside a weighted score"
        )

    @pytest.mark.unit
    def test_detail_payloads_are_not_scored(self) -> None:
        """`*_details` carry raw tool output, not a number.

        Averaging one into a score would be a category error, so the two
        groupings are asserted disjoint rather than left to convention.
        """
        details = {m for m in AnalyzerMetric if m.is_detail_payload}

        assert details
        assert details & AnalyzerMetric.scored_metrics() == set()

    @pytest.mark.unit
    def test_members_serialize_as_their_wire_names(self) -> None:
        """The member value IS the key; no `.value` at call sites.

        Pinned because the payloads are JSON-encoded downstream, and a
        member that serialized as `AnalyzerMetric.PEP8_COMPLIANCE` would
        break every consumer.
        """
        import json

        encoded = json.dumps({AnalyzerMetric.PEP8_COMPLIANCE: 91.2})

        assert encoded == '{"pep8_compliance": 91.2}'


class TestTheConsumerReadsThroughTheVocabulary:
    """The guardrail: no retyped metric strings on the reading side."""

    @pytest.mark.unit
    def test_the_quality_validator_uses_no_bare_metric_literals(self) -> None:
        """A retyped key is the failure this vocabulary exists to stop.

        Scoped to the one module that turns metrics into a score, which
        is where a mismatch does damage rather than merely reading oddly.
        """
        source = LINTER_ROOT / "validators" / "quality_assessment.py"
        names = {metric.value for metric in AnalyzerMetric}
        tree = ast.parse(source.read_text(encoding="utf-8"))

        offenders = [
            f"{node.value!r} at line {node.lineno}"
            for node in ast.walk(tree)
            if isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and node.value in names
        ]

        assert offenders == [], (
            "a metric name was retyped as a literal instead of read from "
            f"AnalyzerMetric: {offenders}"
        )
