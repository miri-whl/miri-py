"""`build` plans everything it does, and settles its verdict after the wheel exists.

The plan used to leave out --api-graph, --verify and --attest, the last of
which rewrites the wheel in place, and the run re-planned generation
instead of executing what the plan showed. The verdict is computed on the
finished run, so the wheel is kept to inspect whatever the verdict says.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from miri_framework.cli.output import ErrorCode
from miri_py.core.service import ServiceError
from miri_py.features.build.service import (
    BuildJob,
    BuildPlan,
    BuildRun,
    FailureDetails,
)
from miri_py.features.generate.engine.generator import PlannedAction
from tests.unit.service.test_generate_job import _project

WHEEL = Path("dist/mypkg-0.1.0-py3-none-any.whl")


def _run(plan: BuildPlan, **fields: object) -> BuildRun:
    """A finished run over a plan, with chosen outcomes.

    Args:
        plan: What the run carried out.
        **fields: The outcomes to set.

    Returns:
        The run.
    """
    return BuildRun(plan=plan, **fields)  # type: ignore[arg-type]


@pytest.mark.unit
class TestThePlan:
    """Everything the run does is in the plan."""

    def test_the_gates_and_the_receipt_are_planned(self, tmp_path: Path) -> None:
        """--attest rewrites the wheel in place; a confirmation must see it."""
        plan = BuildJob.prepare(_project(tmp_path), verify=True, attest=True).build_plan
        assert plan.verify and plan.attest
        steps = " ".join(plan.steps())
        assert "MIRI-CONFORMANCE.json" in steps
        assert "MUST check fails" in steps

    def test_api_graph_reaches_the_document_plan(self, tmp_path: Path) -> None:
        """The plan and the run generate with the same arguments."""
        plan = BuildJob.prepare(_project(tmp_path), api_graph=True).build_plan
        graph = [d for d in plan.metadata_documents if d.name == "api-graph.json"]
        assert graph and graph[0].action is PlannedAction.WRITE

    def test_an_unreadable_project_is_refused_before_the_run(
        self, tmp_path: Path
    ) -> None:
        """A dry run no longer plans an empty document list and calls it fine."""
        with pytest.raises(ServiceError) as raised:
            BuildJob.prepare(tmp_path)
        assert raised.value.code is ErrorCode.GENERATION_FAILED

    def test_without_generation_nothing_is_planned_or_read(
        self, tmp_path: Path
    ) -> None:
        """--no-generate-metadata builds what is there."""
        job = BuildJob.prepare(tmp_path, generate_metadata=False)
        assert job.generator is None
        assert job.build_plan.metadata_documents == []

    def test_the_output_folder_is_resolved_against_the_caller(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A relative --output-dir is not left for the backend to resolve (#43)."""
        monkeypatch.chdir(tmp_path)
        plan = BuildJob.prepare(
            tmp_path, Path("out"), generate_metadata=False
        ).build_plan
        assert plan.output_dir == str((tmp_path / "out").resolve())


@pytest.mark.unit
class TestTheVerdict:
    """Missing documents first, then a gate with no wheel, then failed MUSTs."""

    def test_a_clean_run_passes(self) -> None:
        """Nothing to report, and the payload names the wheel."""
        run = _run(BuildPlan(verify=True), wheels=(WHEEL,))
        assert run.failure() is None
        assert run.payload().artifacts == [str(WHEEL)]

    def test_a_missing_document_fails_even_without_verify(self) -> None:
        """The wheel ships without it; the details say which."""
        run = _run(
            BuildPlan(),
            wheels=(WHEEL,),
            documents={"README.md": True, "lifecycle.json": False},
        )
        failure = run.failure()
        assert failure is not None
        assert failure.code is ErrorCode.GENERATION_FAILED
        assert failure.details == {
            "written": ["README.md"],
            "failed": ["lifecycle.json"],
        }

    def test_a_gate_with_no_wheel_has_not_passed(self) -> None:
        """No MUST failed because nothing was asked."""
        failure = _run(BuildPlan(verify=True), wheels=()).failure()
        assert failure is not None
        assert failure.code is ErrorCode.BUILD_FAILED

    def test_a_failed_must_fails_only_under_verify(self) -> None:
        """--attest alone records the receipt and passes."""
        musts = (f"{WHEEL.name}: a failed MUST",)
        verified = _run(BuildPlan(verify=True), wheels=(WHEEL,), must_failures=musts)
        attested = _run(BuildPlan(attest=True), wheels=(WHEEL,), must_failures=musts)
        failure = verified.failure()
        assert failure is not None
        assert failure.code is ErrorCode.VERIFICATION_FAILED
        assert failure.details == {"must_failures": list(musts)}
        assert attested.failure() is None

    def test_a_scoring_crash_under_verify_is_a_failure(self) -> None:
        """A gate that crashed did not pass; it used to report no failures."""
        run = _run(BuildPlan(verify=True), wheels=(WHEEL,), scoring_error="boom")
        failure = run.failure()
        assert failure is not None
        assert failure.code is ErrorCode.VERIFICATION_FAILED


@pytest.mark.unit
class TestTheDetailsRoundTrip:
    """The command reads back exactly what the failure published."""

    def test_only_the_keys_that_were_set_are_published(self) -> None:
        """An empty list says something; a key nobody set does not appear."""
        assert FailureDetails(errors=[]).published() == {"errors": []}
        assert FailureDetails(stderr="").published() == {"stderr": ""}

    def test_an_error_gives_its_details_back(self) -> None:
        """Published on one side of the error, read on the other."""
        details = FailureDetails(must_failures=["a.whl: SOME-CHECK"])
        error = ServiceError(
            ErrorCode.VERIFICATION_FAILED, "no", details=details.published()
        )
        assert FailureDetails.from_error(error) == details

    def test_an_error_without_details_has_none_to_give(self) -> None:
        """Every field is unset, so the command prints nothing extra."""
        error = ServiceError(ErrorCode.BUILD_FAILED, "no")
        assert FailureDetails.from_error(error) == FailureDetails()
