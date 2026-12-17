"""`score --execute` names what it would run, and runs nothing without consent.

The consent gate used to live in the command, so an MCP tool calling the
service would have run the wheel's code unasked. It is in `score_wheel`
now: the CLI opens it with --yes, MIRI_EXECUTE=1 or a terminal yes, and
the server will open it with a confirmation token.
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from click.testing import CliRunner

from miri_framework.cli.output import ErrorCode
from miri_py.cli.main import miri
from miri_py.features.score.service import score as score_service
from miri_py.features.score.service.execution import ExecutionConsent, plan_execution
from miri_py.features.score.service.score import score_wheel
from miri_py.service.core import ServiceError
from tests.unit.cli.test_score import silver_wheel

HOW = "pass the token"
USAGE_EXIT = 2


@pytest.mark.unit
class TestTheGate:
    """Execution is refused in the service, before anything runs."""

    def test_no_consent_is_refused_before_the_checks(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The checks are never reached, and the refusal says how to consent."""
        checks = MagicMock()
        monkeypatch.setattr(score_service, "run_checks", checks)
        with pytest.raises(ServiceError) as raised:
            score_wheel(
                silver_wheel(tmp_path), execute=True, consent=ExecutionConsent(how=HOW)
            )
        assert raised.value.code is ErrorCode.EXECUTE_NOT_CONFIRMED
        assert raised.value.exit_code == USAGE_EXIT
        assert HOW in raised.value.message
        assert not checks.called

    def test_an_absent_consent_is_no_consent(self, tmp_path: Path) -> None:
        """A caller that forgets to pass one does not run code."""
        with pytest.raises(ServiceError):
            score_wheel(silver_wheel(tmp_path), execute=True)

    def test_a_static_score_needs_no_consent(self, tmp_path: Path) -> None:
        """Nothing runs, so nothing is asked."""
        assert score_wheel(silver_wheel(tmp_path)).report


@pytest.mark.unit
class TestThePlan:
    """The plan reads the archive and runs nothing."""

    def test_it_names_the_package_examples_and_checks(self, tmp_path: Path) -> None:
        """Every check it names needs execution, and the examples are sorted."""
        plan = plan_execution(silver_wheel(tmp_path))
        assert plan.dry_run is True
        assert plan.package
        assert plan.examples == sorted(plan.examples)
        assert plan.checks
        assert "RUN CODE" in plan.warning

    def test_the_command_publishes_it(self, tmp_path: Path) -> None:
        """`score --execute --dry-run --json` is the plan's envelope."""
        wheel = silver_wheel(tmp_path)
        result = CliRunner().invoke(
            miri, ["--json", "score", str(wheel), "--execute", "--dry-run"]
        )
        assert result.exit_code == 0, result.output
        payload = json.loads(result.stdout)
        assert payload["dry_run"] is True
        assert payload["checks"] == plan_execution(wheel).checks

    def test_dry_run_without_execute_is_a_usage_error(self, tmp_path: Path) -> None:
        """A static score runs no code, so there is nothing to preview."""
        result = CliRunner().invoke(
            miri, ["score", str(silver_wheel(tmp_path)), "--dry-run"]
        )
        assert result.exit_code == USAGE_EXIT
