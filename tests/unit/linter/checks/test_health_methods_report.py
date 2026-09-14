"""Every health method `miri score --help` advertises builds a report.

`HealthDetail.parameters` was declared `dict[str, JsonValue] | None`
while `HealthScore.parameters` carries a `SerializeAsAny[AnnexParameters]`
model — and `build_report` passes that model straight across. So any
method declaring parameters raised a ValidationError while building the
report, and **three of the four `--method` values the CLI advertises
failed**. Only `weighted_linear` worked, because it is the one that
declares none.

The existing tests exercised `health_score()` directly, which is why
this survived: the defect is one layer out, where the result becomes a
report.
"""

from __future__ import annotations

import glob
import json
from pathlib import Path

import jsonschema
import pytest

from miri_py.linter.checks.constants import HEALTH_METHODS
from miri_py.linter.checks.scoring import DEFAULT_ANNEX, AnnexParameters

pytestmark = [pytest.mark.unit, pytest.mark.slow]

# Parametrised off the CLI's own `click.Choice` source, so a fifth
# method is covered the moment it is offered rather than the moment
# someone remembers to add it here.
METHODS = sorted(HEALTH_METHODS)


@pytest.fixture(scope="module")
def wheel() -> Path:
    """This project's own wheel."""
    built = sorted(glob.glob("dist/*.whl"))
    if not built:
        pytest.skip("no wheel built")
    return Path(built[-1])


@pytest.fixture(scope="module")
def schema() -> dict[str, object]:
    """The vendored lint-report schema."""
    return json.loads(Path("src/miri_py/schemas/lint-report-v1.json").read_text())


@pytest.fixture(scope="module")
def outcomes(wheel: Path) -> tuple[object, list[object]]:
    """One run of the checks, reused across every method.

    The methods differ only in how the health score is computed from
    the same outcomes, so running the checks once per method would
    measure nothing extra and cost four wheel reads.
    """
    from miri_py.linter.checks import get_registry
    from miri_py.linter.checks.runner import LinterCapabilities, run_checks

    registry = get_registry()
    return registry, run_checks(
        wheel, registry, LinterCapabilities(execution=False, network=False)
    )


def _report(outcomes: tuple[object, list[object]], method: str) -> dict[str, object]:
    """One report, built through the same call the CLI makes."""
    from miri_py.linter.checks.report import build_report

    registry, checked = outcomes
    return build_report(
        checked,
        registry,
        "miri-py",
        "0.2.0",
        method=method,
    )


class TestEveryAdvertisedMethodBuildsAReport:
    """The CLI offers four; all four must reach a document."""

    def test_the_parametrisation_is_the_cli_s_own_list(self) -> None:
        """These cases come from what `--method` accepts, not a copy.

        `score_cmd` builds its `click.Choice` from `HEALTH_METHODS`, so
        a method can only be offered by appearing here too.
        """
        from miri_py.cli.commands import score_cmd

        source = Path(score_cmd.__file__).read_text()
        assert "click.Choice(list(HEALTH_METHODS))" in source
        assert METHODS

    @pytest.mark.parametrize("method", METHODS)
    def test_the_report_builds(self, outcomes, method: str) -> None:
        """Before the fix, three of these raised a ValidationError."""
        report = _report(outcomes, method)
        scores = report["scores"]
        assert isinstance(scores, dict)
        assert "health" in scores

    @pytest.mark.parametrize("method", METHODS)
    def test_the_report_is_schema_valid(
        self, outcomes, schema: dict[str, object], method: str
    ) -> None:
        """A method that builds must also produce a valid document."""
        jsonschema.validate(_report(outcomes, method), schema)

    @pytest.mark.parametrize("method", METHODS)
    def test_declared_parameters_reach_the_report(self, outcomes, method: str) -> None:
        """An annex score must not travel without its inputs.

        `HealthScore` says so in its own docstring. The report dropped
        them by declaring a dict, which is what made it raise at all.
        """
        scores = _report(outcomes, method)["scores"]
        assert isinstance(scores, dict)
        detail = scores.get("health_detail")
        assert isinstance(detail, dict)
        declared: AnnexParameters | None = DEFAULT_ANNEX.get(method)
        if declared is None:
            assert detail.get("parameters") is None
            return
        assert detail["parameters"] == declared.model_dump(mode="json"), (
            f"{method} published {detail.get('parameters')!r} rather than "
            "the parameters it declares"
        )
