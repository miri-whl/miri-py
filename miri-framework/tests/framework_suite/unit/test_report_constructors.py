"""Each report record is copied from its source once, by a `from_*` constructor.

The lint report and the PDF's rows were built field by field at the call
that assembled them, so the same copy was written out inline and nothing
tested it apart from the whole report. Each copy now lives on the record
it builds, and each is tested here against the source it reads.
"""

from __future__ import annotations

from typing import Final

import pytest

from miri_framework.engine import CheckOutcome, SkipReason, Violation
from miri_framework.engine.models import (
    CheckDefinition,
    CheckProvenance,
    CheckReference,
)
from miri_framework.engine.registry import CheckRegistry
from miri_framework.reporting.lint_report import (
    ConformanceDetail,
    HealthDetail,
    LintReport,
    ReportChecklist,
    ReportComparison,
    ReportOutcome,
    ReportScores,
    ReportSection,
    RowDelta,
    RunRecord,
    SubstanceDocument,
    SubstanceMetrics,
    WireStatus,
)
from miri_framework.reporting.presentation import (
    REFERENCE_EXTERNAL,
    Authority,
    CheckRow,
    FailureCard,
    SectionBar,
    SectionTier,
)
from miri_framework.reporting.report import docs_url_of
from miri_framework.scoring import (
    ConformanceScore,
    ExponentialDecayParameters,
    GradeBand,
    HealthScore,
    TwoScoreResult,
)
from miri_framework.sections import SectionScore

#: A check whose definition cites an external authority (PEP 770) and a
#: spec reference, which `test_pdf_report` already relies on.
CITING_CHECK: Final[str] = "MIRI-PY-024"
FAILED_MUST: Final[str] = "MIRI-PY-001"
FORFEITED_MUST: Final[str] = "MIRI-PY-002"
EXCLUDED_CHECK: Final[str] = "MIRI-PY-003"
COMMIT_SHA: Final[str] = "0123abc"
CHECKLIST_VERSION: Final[str] = "0.2-draft"


@pytest.fixture(scope="module")
def registry() -> CheckRegistry:
    """Load the vendored registry once per module.

    Returns:
        The registry the checks and the report are built from.
    """
    return CheckRegistry.load()


@pytest.fixture
def conformance() -> ConformanceScore:
    """A conformance result carrying every list the detail copies.

    Returns:
        A capped, non-conforming score with a fractional numerator.
    """
    return ConformanceScore(
        score=74,
        earned=40.5,
        effective_denominator=60.0,
        is_conforming=False,
        band=GradeBand.NON_CONFORMING,
        must_failures=[FAILED_MUST],
        excluded=[EXCLUDED_CHECK],
        forfeited=[FORFEITED_MUST],
        undetermined=[FORFEITED_MUST],
    )


@pytest.fixture
def health() -> HealthScore:
    """A health result from an annex method, so it carries parameters.

    Returns:
        An exponential-decay health score.
    """
    return HealthScore(
        score=81.25,
        method="exponential_decay",
        profile="balanced@1",
        violation_count=3,
        parameters=ExponentialDecayParameters(sensitivity_factor=0.1),
    )


def _definition(registry: CheckRegistry, *, gated: bool = False) -> CheckDefinition:
    """The first active check that is, or is not, a gate.

    Args:
        registry: The vendored registry.
        gated: Whether to pick a gate.

    Returns:
        The definition.
    """
    return next(
        definition
        for definition in registry.active()
        if bool(definition.gates) is gated
    )


@pytest.mark.unit
class TestScoreBlocks:
    """The score half copies the scorer's results without changing them."""

    def test_conformance_detail_copies_every_field(
        self, conformance: ConformanceScore
    ) -> None:
        """Every field arrives, and the lists are copies, not the source's.

        Args:
            conformance: The scorer's conformance result.
        """
        detail = ConformanceDetail.from_conformance(conformance)

        assert detail.score == 74
        assert detail.raw_score == conformance.raw_score
        assert detail.is_conforming is False
        assert detail.band == GradeBand.NON_CONFORMING.value
        assert detail.must_failures == [FAILED_MUST]
        assert detail.excluded == [EXCLUDED_CHECK]
        assert detail.forfeited == [FORFEITED_MUST]
        assert detail.undetermined == [FORFEITED_MUST]
        assert detail.earned == 40.5
        assert detail.effective_denominator == 60.0
        assert detail.must_failures is not conformance.must_failures

    def test_health_detail_keeps_the_method_parameters(
        self, health: HealthScore
    ) -> None:
        """An annex method's parameters reach the published document.

        Args:
            health: The scorer's health result.
        """
        detail = HealthDetail.from_health(health)

        assert (detail.score, detail.method, detail.profile) == (
            81.25,
            "exponential_decay",
            "balanced@1",
        )
        assert detail.violation_count == 3
        assert detail.as_document()["parameters"] == {"sensitivity_factor": 0.1}

    def test_scores_flatten_both_results(
        self, conformance: ConformanceScore, health: HealthScore
    ) -> None:
        """The flat keys count the lists, and the details ride along.

        Args:
            conformance: The scorer's conformance result.
            health: The scorer's health result.
        """
        result = TwoScoreResult(
            conformance=conformance,
            health=health,
            checklist_version=CHECKLIST_VERSION,
            checks_commit_sha=COMMIT_SHA,
        )

        scores = ReportScores.from_result(result, None, core_conforming=True)

        assert scores.conformance == 74
        assert (scores.excluded, scores.forfeited, scores.undetermined) == (1, 1, 1)
        assert scores.health == 81.25
        assert scores.grade == GradeBand.NON_CONFORMING.value
        assert scores.core_conforming is True
        assert scores.substance is None
        assert scores.conformance_detail == ConformanceDetail.from_conformance(
            conformance
        )
        assert scores.health_detail == HealthDetail.from_health(health)

    def test_section_drops_only_the_excluded_count(self) -> None:
        """The section entry has never carried `excluded`."""
        section = SectionScore(
            category="Packaging",
            earned=8,
            possible=10,
            passed=2,
            failed=1,
            skipped=1,
            excluded=3,
        )

        entry = ReportSection.from_section(section)

        assert entry.as_document() == {
            "category": "Packaging",
            "earned": 8,
            "possible": 10,
            "passed": 2,
            "failed": 1,
            "skipped": 1,
        }


@pytest.mark.unit
class TestProvenanceAndOutcomes:
    """The checklist block and the per-check entries."""

    def test_checklist_reads_both_sources(self) -> None:
        """The standard release and hash come from the provenance, the
        checklist stamp and commit from the scorer's result."""
        provenance = CheckProvenance(
            upstream_repo="miri-whl/miri-standard",
            upstream_path="checks",
            commit_sha="ignored",
            standard_version="0.12.0",
            checklist_version="ignored",
            synced_at="2026-01-01T00:00:00Z",
            content_sha256="feed",
            check_count=45,
        )
        result = TwoScoreResult(
            conformance=ConformanceScore(
                score=100,
                earned=1.0,
                effective_denominator=1.0,
                is_conforming=True,
                band=GradeBand.GOLD,
                must_failures=[],
            ),
            health=HealthScore(
                score=100.0, method="weighted_linear", profile="p", violation_count=0
            ),
            checklist_version=CHECKLIST_VERSION,
            checks_commit_sha=COMMIT_SHA,
        )

        checklist = ReportChecklist.from_provenance(provenance, result)

        assert checklist.standard_version == "0.12.0"
        assert checklist.content_sha256 == "feed"
        assert checklist.checklist_version == CHECKLIST_VERSION
        assert checklist.checks_commit_sha == COMMIT_SHA
        assert checklist.docs_base_url

    def test_a_failure_publishes_its_violations_and_density(
        self, registry: CheckRegistry
    ) -> None:
        """Three violations over seven units round to four places.

        Args:
            registry: The vendored registry.
        """
        definition = _definition(registry)
        violations = [
            Violation.for_check(definition, f"finding {index}") for index in range(3)
        ]
        outcome = CheckOutcome.failed(definition, violations, population=7)

        entry = ReportOutcome.from_outcome(outcome, definition)

        assert entry.status is WireStatus.FAIL
        assert entry.id == entry.check_id == definition.id
        assert entry.violations == 3
        assert entry.violation_detail is not None
        assert [item.message for item in entry.violation_detail] == [
            "finding 0",
            "finding 1",
            "finding 2",
        ]
        assert entry.population == 7
        assert entry.violation_density == 0.4286
        assert entry.earned is None
        assert entry.forfeited is None

    def test_a_pass_publishes_the_weight_it_contributes(
        self, registry: CheckRegistry
    ) -> None:
        """A scored pass carries its weight; the optional keys stay absent.

        Args:
            registry: The vendored registry.
        """
        definition = _definition(registry)

        entry = ReportOutcome.from_outcome(CheckOutcome.passed(definition), definition)

        assert entry.status is WireStatus.PASS
        assert entry.earned == definition.weight
        assert set(entry.as_document()) == {"id", "check_id", "status", "earned"}

    def test_a_forfeit_says_its_weight_was_lost(self, registry: CheckRegistry) -> None:
        """A capability skip is marked forfeited and earns nothing.

        Args:
            registry: The vendored registry.
        """
        definition = _definition(registry)
        reason = next(reason for reason in SkipReason if reason.forfeits_weight)

        entry = ReportOutcome.from_outcome(
            CheckOutcome.skipped(definition, reason), definition
        )

        assert entry.status is WireStatus.SKIPPED
        assert entry.skip_reason is reason
        assert entry.forfeited is True
        assert entry.earned is None


def _report(
    conformance: int, documents: list[SubstanceDocument], run: RunRecord
) -> LintReport:
    """A report holding only what a comparison reads.

    Args:
        conformance: Its conformance score.
        documents: Its substance rows.
        run: What its run could see.

    Returns:
        The report.
    """
    return LintReport(
        generated_at="2026-12-01T00:00:00Z",
        run=run,
        scores=ReportScores(
            conformance=conformance,
            effective_denominator=58,
            substance=SubstanceMetrics(documents=documents),
        ),
    )


@pytest.mark.unit
class TestComparison:
    """What moved since an earlier report."""

    def test_movement_and_owed_fixes_are_reported(self) -> None:
        """A moved row is listed, a cleared fix and a new one are named."""
        earlier = _report(
            60,
            [
                SubstanceDocument(name="examples", score=40.0, fix="add examples"),
                SubstanceDocument(name="docs", score=90.0),
                SubstanceDocument(name="patterns", score=None),
            ],
            RunRecord(execution=False),
        )
        now = SubstanceMetrics(
            documents=[
                SubstanceDocument(name="examples", score=80.0),
                SubstanceDocument(name="docs", score=90.0, fix="add docs"),
                SubstanceDocument(name="patterns", score=None),
            ]
        )

        comparison = ReportComparison.from_earlier(
            earlier, now, RunRecord(execution=False)
        )

        assert comparison.against == earlier.generated_at
        assert comparison.against_run == earlier.run
        assert comparison.comparable is True
        assert comparison.conformance_before == 60
        assert comparison.denominator_before == 58
        assert [(row.name, row.before, row.after) for row in comparison.rows] == [
            ("examples", 40.0, 80.0)
        ]
        assert comparison.cleared == ["examples"]
        assert comparison.newly_owed == ["docs"]

    def test_capability_drift_is_not_comparable(self) -> None:
        """A run that executed examples is not compared as like for like."""
        earlier = _report(60, [], RunRecord(execution=False))

        comparison = ReportComparison.from_earlier(
            earlier, None, RunRecord(execution=True)
        )

        assert comparison.comparable is False
        assert comparison.rows == []
        assert not comparison.moved_anything()

    def test_the_biggest_rise_is_first(self) -> None:
        """Rows are listed from the biggest rise to the biggest fall."""
        earlier = _report(
            60,
            [
                SubstanceDocument(name="fell", score=0.9),
                SubstanceDocument(name="same", score=0.5),
                SubstanceDocument(name="rose", score=0.1),
            ],
            RunRecord(),
        )
        now = SubstanceMetrics(
            documents=[
                SubstanceDocument(name="fell", score=0.4),
                SubstanceDocument(name="same", score=0.5),
                SubstanceDocument(name="rose", score=0.8),
            ]
        )

        rows = ReportComparison.from_earlier(earlier, now, RunRecord()).rows

        assert [(row.name, row.rose()) for row in rows] == [
            ("rose", True),
            ("fell", False),
        ]


@pytest.mark.unit
class TestSubstanceAnswers:
    """What the terminal, the HTML and the PDF all ask the lenses."""

    def test_a_row_without_a_score_prints_as_such(self) -> None:
        """An unscored row is not a row that scored zero."""
        missing = SubstanceDocument(name="docs")
        scored = SubstanceDocument(name="docs", score=0.0)

        moved = RowDelta.between(missing, scored)

        assert (missing.printed_score(), scored.printed_score()) == ("n/a", "0")
        assert (moved.printed_before(), moved.printed_after()) == ("n/a", "0")
        assert moved.rose()

    def test_no_public_definitions_is_not_a_division(self) -> None:
        """A wheel with nothing to document covers nothing, and prints a dash."""
        empty = SubstanceMetrics()
        half = SubstanceMetrics(docstrings_documented=1, docstrings_total=2)

        assert (empty.docstring_coverage(), empty.printed_docstrings()) == (0.0, "-")
        assert (half.docstring_coverage(), half.printed_docstrings()) == (0.5, "1/2")

    def test_patterns_stop_counting_at_the_target(self) -> None:
        """Extra patterns don't push the bar past full."""
        assert SubstanceMetrics(patterns_naming_real=9).patterns_progress() == 1.0
        assert SubstanceMetrics().patterns_progress() == 0.0

    def test_detached_package_data_is_drift_on_its_own(self) -> None:
        """Either kind of misplaced file is enough."""
        assert SubstanceMetrics(layout_orphaned_payload=1).layout_drifted()
        assert SubstanceMetrics(layout_misplaced_files=1).layout_drifted()
        assert not SubstanceMetrics().layout_drifted()


@pytest.mark.unit
class TestPresentationRows:
    """The rows the PDF and HTML templates render."""

    def test_authority_copies_title_and_url(self) -> None:
        """The reference's type is left behind: the card filters on it."""
        reference = CheckReference(
            title="PEP 770",
            url="https://peps.python.org/pep-0770/",
            type=REFERENCE_EXTERNAL,
        )

        assert Authority.from_reference(reference) == Authority(
            title="PEP 770", url="https://peps.python.org/pep-0770/"
        )

    def test_section_bar_rounds_for_display_and_tiers_on_the_exact_value(
        self,
    ) -> None:
        """Two of three points is 66.7 on the bar."""
        section = ReportSection(category="Packaging", earned=2, possible=3, skipped=1)

        bar = SectionBar.from_section(section)

        assert bar.category == "Packaging"
        assert (bar.earned, bar.possible, bar.skipped) == (2, 3, 1)
        assert bar.percent == 66.7
        assert bar.tier is SectionTier.for_percent(section.percent)

    def test_check_row_reads_the_definition(self, registry: CheckRegistry) -> None:
        """Name, level and weight come from the definition, status from
        the outcome, and the two renderer inputs pass through.

        Args:
            registry: The vendored registry.
        """
        definition = _definition(registry)
        entry = ReportOutcome.from_outcome(CheckOutcome.passed(definition), definition)

        row = CheckRow.from_definition(definition, entry, detail="ok", core=True)

        assert row.check_id == definition.id
        assert row.name == definition.name
        assert row.level == definition.level.initial
        assert row.weight == definition.weight
        assert row.status is WireStatus.PASS
        assert (row.detail, row.core) == ("ok", True)
        assert row.docs_url == docs_url_of(definition)

    def test_failure_card_carries_only_external_authorities(
        self, registry: CheckRegistry
    ) -> None:
        """Spec references stay with the docs link; the PEP reaches the card.

        Args:
            registry: The vendored registry.
        """
        definition = registry.get(CITING_CHECK)
        violation = Violation.for_check(definition, "no SBOM shipped")
        outcome = CheckOutcome.failed(definition, [violation])
        entry = ReportOutcome.from_outcome(outcome, definition)

        card = FailureCard.from_definition(
            definition, entry, suggested_fix="fix it", compliant="{}"
        )

        assert card.check_id == CITING_CHECK
        assert card.level == definition.level.value
        assert card.severity == definition.severity.default.value
        assert [item.message for item in card.violations] == ["no SBOM shipped"]
        assert card.why == definition.long_description
        assert (card.suggested_fix, card.compliant) == ("fix it", "{}")
        assert card.docs_url == docs_url_of(definition)
        assert card.blocked_by == ""
        assert card.authorities == [
            Authority.from_reference(reference)
            for reference in definition.references
            if reference.type == REFERENCE_EXTERNAL
        ]
        assert card.authorities
