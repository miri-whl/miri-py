"""Unit tests for the `not_implemented` skip and its required blocker.

An active check the rule set has no implementation for used to report as
`EXECUTION_DISABLED`, whose renderer says "not assessed — re-run with
`--execute`". That instruction is false: no flag makes a linter implement
a check, and a reader following it learns nothing. The three capability
forfeits describe the RUN; this one describes the LINTER, and
`lint-report-v1` has always carried a fifth value for it that we never
sent.

The schema also requires such an outcome to name a `blocker` — "a
missing operator class, an unbuilt fixture, a tool not vendored … so
that an uncovered check is a work item rather than a fog". That makes the
blocker part of the contract rather than a nicety, so it is enforced at
construction.

Nothing in the vendored corpus is currently unimplemented, so none of
this is reachable through a real run today. It becomes reachable the
moment the standard adds a check we have not written yet, which the
unreleased next version does, and a forfeit that misreports its own
cause is worth catching before then rather than after.

The check that will trigger it is deliberately not named here: it does
not exist in the pinned registry, and `check_id_audit.py` refuses an id
that resolves nowhere — correctly, since a forward reference to an id
still marked draft is exactly the dangling literal the audit exists to
stop.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Final

import miri_standard_checks
import pytest

from miri_framework.engine.findings import (
    CheckOutcome,
    OutcomeStatus,
    ScoreDisposition,
    SkipReason,
)
from miri_framework.engine.models import CheckDefinition
from miri_py.features.score.engine import get_registry

#: Any active check serves — the subject here is the outcome, not the
#: check, so this is read off the registry rather than named.
BLOCKER: Final[str] = "no operator class for the signature clause"


@pytest.fixture(name="definition")
def _definition() -> CheckDefinition:
    """Some active check to hang an outcome on.

    Returns:
        The lowest-numbered active definition.
    """
    return sorted(get_registry().active(), key=lambda check: check.id)[0]


@pytest.mark.unit
class TestTheReasonDescribesTheLinter:
    """`not_implemented` must not read as something a flag recovers."""

    def test_it_forfeits_weight_like_the_capability_skips(
        self, definition: CheckDefinition
    ) -> None:
        """Uncovered weight leaves the ratio; it is not free.

        A coverage gap and a capability gap score identically — both
        forfeit — and the standard keeps them apart because they are
        different claims, not different arithmetic.
        """
        outcome = CheckOutcome.unimplemented(definition, blocker=BLOCKER)

        assert outcome.status is OutcomeStatus.SKIPPED
        assert outcome.skip_reason is SkipReason.NOT_IMPLEMENTED
        assert outcome.skip_reason.forfeits_weight is True
        assert outcome.disposition() is ScoreDisposition.FORFEITED
        assert outcome.counts_full_weight is False

    def test_no_flag_claims_to_recover_it(self, definition: CheckDefinition) -> None:
        """The bug being fixed: it advertised `--execute`.

        `EXECUTION_DISABLED` carries a recovery flag, so routing an
        unimplemented check through it told the reader to re-run with
        `--execute` — which would produce the identical outcome.
        """
        outcome = CheckOutcome.unimplemented(definition, blocker=BLOCKER)

        assert outcome.skip_reason.recovery_flag == ""
        assert "--execute" not in outcome.detail()
        assert "re-run" not in outcome.detail()
        assert "this linter" in outcome.detail()

    def test_the_capability_skips_still_advertise_their_flags(
        self, definition: CheckDefinition
    ) -> None:
        """The three run-describing reasons are unchanged."""
        for reason, flag in (
            (SkipReason.NETWORK_UNAVAILABLE, "--network"),
            (SkipReason.EXECUTION_DISABLED, "--execute"),
            (SkipReason.PREVIOUS_RELEASE_UNAVAILABLE, "--previous-release"),
        ):
            outcome = CheckOutcome.skipped(definition, reason)
            assert outcome.skip_reason is not None
            assert outcome.skip_reason.recovery_flag == flag
            assert flag in outcome.detail()


@pytest.mark.unit
class TestTheBlockerIsPartOfTheContract:
    """The schema requires it, so construction requires it."""

    def test_an_unimplemented_outcome_without_a_blocker_is_refused(
        self, definition: CheckDefinition
    ) -> None:
        """A nameless coverage gap is the fog the field exists to stop."""
        with pytest.raises(ValueError, match="must name its blocker"):
            CheckOutcome.skipped(definition, SkipReason.NOT_IMPLEMENTED)

    def test_a_blocker_on_any_other_reason_is_refused(
        self, definition: CheckDefinition
    ) -> None:
        """It means missing coverage, so it cannot ride a capability skip.

        Allowing it elsewhere would let a run-describing skip claim the
        linter was at fault, which is the confusion this whole change
        removes.
        """
        with pytest.raises(ValueError, match="only on a not_implemented"):
            CheckOutcome.skipped(
                definition, SkipReason.NETWORK_UNAVAILABLE, blocker=BLOCKER
            )

    def test_the_blocker_survives_onto_the_outcome(
        self, definition: CheckDefinition
    ) -> None:
        """What the reader is told is what the caller said."""
        outcome = CheckOutcome.unimplemented(definition, blocker=BLOCKER)

        assert outcome.blocker == BLOCKER

    def test_every_other_outcome_carries_no_blocker(
        self, definition: CheckDefinition
    ) -> None:
        """A pass, a failure and a capability skip are about the artifact."""
        assert CheckOutcome.passed(definition).blocker == ""
        assert (
            CheckOutcome.skipped(
                definition, SkipReason.CONDITION_NOT_APPLICABLE
            ).blocker
            == ""
        )


@pytest.mark.unit
class TestTheWireCarriesWhatTheSchemaDemands:
    """`lint-report-v1` conditions on this reason, so a report must pass it."""

    def test_an_unimplemented_check_validates_and_names_its_gap(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The whole path: forfeit, blocker, forfeited flag, schema.

        The schema's second conditional is
        `skip_reason == not_implemented -> required [blocker, forfeited]`
        with `forfeited` const true. Constructing the outcome correctly is
        not enough — the report builder has to publish both, and it did
        not until this change. Hand-checking found it; this keeps it
        found.
        """
        import jsonschema

        import miri_framework.engine.runner as engine
        from miri_framework.engine.registry import CheckRegistry
        from miri_framework.engine.rules import get_rules
        from miri_framework.reporting.report import build_report
        from miri_py.features.score.engine.runner import run_checks
        from tests.unit.linter.checks.test_implementations import build_wheel

        registry = CheckRegistry.load()
        target = sorted(registry.active(), key=lambda check: check.id)[-1].id
        real = get_rules()

        class _NoImplementationFor:
            """The real rule set with one check's implementation removed."""

            def __getattr__(self, name: str) -> object:
                return getattr(real, name)

            def implementation_for(self, check_id: str) -> object | None:
                if check_id == target:
                    return None
                return real.implementation_for(check_id)

        monkeypatch.setattr(engine, "get_rules", _NoImplementationFor)

        wheel = build_wheel(tmp_path)
        document = build_report(
            run_checks(wheel, registry), registry, "example-pkg", "1.0.0"
        )
        document = document if isinstance(document, dict) else document.as_document()

        entry = next(o for o in document["outcomes"] if o["id"] == target)
        assert entry["skip_reason"] == SkipReason.NOT_IMPLEMENTED.value
        assert entry["forfeited"] is True
        assert target in entry["blocker"]

        schema = json.loads(
            (
                Path(miri_standard_checks.__file__).parent
                / "schemas"
                / "lint-report-v1.json"
            ).read_text()
        )
        jsonschema.validate(document, schema)


@pytest.mark.unit
class TestTheCorpusIsFullyImplemented:
    """The state this change is insurance for, asserted rather than assumed."""

    def test_no_active_check_is_currently_unimplemented(self) -> None:
        """Every active check has an implementation today.

        If this starts failing, the vendored corpus gained a check we
        have not written — which is the expected result of re-pinning to
        a standard release that adds one, and the point at which the
        `not_implemented` path above becomes live rather than latent.
        """
        from miri_framework.engine.rules import get_rules

        rule_set = get_rules()
        missing = [
            check.id
            for check in get_registry().active()
            if rule_set.implementation_for(check.id) is None
        ]
        assert not missing, (
            f"no implementation registered for {missing} — these now report "
            "not_implemented and forfeit their weight, which is honest but "
            "is a coverage gap to close, not a state to leave"
        )
