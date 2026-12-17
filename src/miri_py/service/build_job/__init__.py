"""Build a MIRI-enhanced wheel: prepare, plan, then run (phase 0.12.0, S3).

`BuildJob.prepare` resolves the paths, checks the caller's expected
version, and settles the plan, the generator's own document plan
included. `plan` reports it; `run` carries it out and returns a
`BuildRun`, whose `failure()` gives the verdict. The verdict is separate
from the run because the wheel exists either way: a person reads the
result panel and then the reason it failed, and an artifact you can open
is how you find out why.

The command used to plan generation without `--api-graph` and then
generate with it, and to leave `--verify` and `--attest` out of the plan
although `--attest` rewrites the wheel in place. Both are in the plan
now, and the run executes the documents the plan names.
"""

from __future__ import annotations

import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

from miri_framework.cli.output import ErrorCode

from ...constants.files import ProjectDirectory
from ...core.generator import MetadataGenerator
from ...core.validator import MiriValidator
from ..core import (
    NullProgressSink,
    ProgressSink,
    ServiceError,
    check_expected_version,
)
from ..generate import recorded_version
from .models import BuildNote, BuildPayload, BuildPlan, NoteLevel
from .steps import StepNotes, attest_wheels, enhance_dist_info

__all__ = [
    "DETAIL_ERRORS",
    "DETAIL_MUST_FAILURES",
    "DETAIL_STDERR",
    "BuildJob",
    "BuildNote",
    "BuildPayload",
    "BuildPlan",
    "BuildRun",
    "NoteLevel",
    "wheels_this_run_built",
]

COMMAND_NAME: Final[str] = "build"
# The `details` keys each failure publishes, read back by the command.
DETAIL_ERRORS: Final[str] = "errors"
DETAIL_STDERR: Final[str] = "stderr"
DETAIL_WRITTEN: Final[str] = "written"
DETAIL_FAILED: Final[str] = "failed"
DETAIL_MUST_FAILURES: Final[str] = "must_failures"
# Slack on "was this file written by this run". Some filesystems record
# modification times to the second, so a wheel written in the same second
# the build started can carry a stamp just below it.
MTIME_GRANULARITY_SECONDS: Final[float] = 2.0

ERROR_CANNOT_PLAN: Final[str] = "cannot plan metadata generation for {path}: {error}"
ERROR_NOT_VALID: Final[str] = "{project} does not validate; the build was not run"
ERROR_GENERATION_RAISED: Final[str] = "metadata generation failed: {error}"
ERROR_BACKEND: Final[str] = "build exited {code}"
ERROR_DOCUMENTS: Final[str] = "metadata generation failed for {names}"
ERROR_NOTHING_BUILT: Final[str] = (
    "no wheel was built in {output}, so nothing was verified"
)
ERROR_MUSTS: Final[str] = "{count} MUST check(s) did not pass"
ERROR_SCORING: Final[str] = "scoring the built wheel failed: {error}"
NOTE_ATTEST_SKIPPED: Final[str] = "Attestation warning: {error}"

PROGRESS_VALIDATE: Final[str] = "🔍 Validating MIRI compliance..."
PROGRESS_GENERATE: Final[str] = "📋 Generating MIRI metadata..."
PROGRESS_BUILD: Final[str] = "🏗️ Building package..."
PROGRESS_ENHANCE: Final[str] = "🧬 Enhancing wheel dist-info..."
PROGRESS_SCORE: Final[str] = "🧾 Scoring and attesting..."


@dataclass(frozen=True)
class BuildRun:
    """What a build did, and the verdict on it.

    Attributes:
        plan: What the run carried out.
        wheels: The wheels it built.
        documents: Each planned metadata document and whether it was
            written; empty when generation was not asked for.
        must_failures: The MUST checks that failed, as "wheel: CHECK-ID".
        scoring_error: Why scoring raised under --verify, when it did.
        notes: What the steps want a person to know.
    """

    plan: BuildPlan
    wheels: tuple[Path, ...]
    documents: dict[str, bool] = field(default_factory=dict)
    must_failures: tuple[str, ...] = ()
    scoring_error: str = ""
    notes: tuple[BuildNote, ...] = ()

    def failure(self) -> ServiceError | None:
        """The verdict: why this run failed, or None when it passed.

        A document that failed to write fails the build whether or not
        --verify was asked for, because the wheel then ships without it.
        A gate that assessed no wheel has not passed. And a MUST that
        failed under --verify ends the build, with the wheel kept.

        Returns:
            The first failure, in that order, or None.
        """
        missing = sorted(name for name, ok in self.documents.items() if not ok)
        if missing:
            written = sorted(name for name, ok in self.documents.items() if ok)
            return ServiceError(
                ErrorCode.GENERATION_FAILED,
                ERROR_DOCUMENTS.format(names=", ".join(missing)),
                details={DETAIL_WRITTEN: list(written), DETAIL_FAILED: list(missing)},
            )
        if self.plan.scores() and not self.wheels:
            return ServiceError(
                ErrorCode.BUILD_FAILED,
                ERROR_NOTHING_BUILT.format(output=self.plan.output_dir),
            )
        if self.scoring_error:
            return ServiceError(ErrorCode.VERIFICATION_FAILED, self.scoring_error)
        if self.plan.verify and self.must_failures:
            # VERIFICATION_FAILED, not BUILD_FAILED: the wheel was built
            # and is deliberately kept.
            return ServiceError(
                ErrorCode.VERIFICATION_FAILED,
                ERROR_MUSTS.format(count=len(self.must_failures)),
                details={DETAIL_MUST_FAILURES: list(self.must_failures)},
            )
        return None

    def payload(self) -> BuildPayload:
        """The payload a successful run publishes.

        Returns:
            The plan and the wheels built.
        """
        return BuildPayload(
            dry_run=False,
            plan=self.plan,
            artifacts=sorted(str(path) for path in self.wheels),
        )


@dataclass(frozen=True)
class BuildJob:
    """A prepared build: paths resolved, the plan settled.

    Attributes:
        build_plan: Every decision the run makes.
        generator: The generator bound to the project, when generation
            was asked for.
        previous_releases: Prior wheels for the freshness checks.
    """

    build_plan: BuildPlan
    generator: MetadataGenerator | None = None
    previous_releases: tuple[Path, ...] = ()

    @classmethod
    def prepare(
        cls,
        project_path: Path,
        output_dir: Path | None = None,
        *,
        validate_first: bool = False,
        verify: bool = False,
        previous_releases: tuple[Path, ...] = (),
        attest: bool = False,
        api_graph: bool = False,
        generate_metadata: bool = True,
        wheel_only: bool = True,
        expected_version: str = "",
    ) -> BuildJob:
        """Settle every decision the build will make.

        Both paths are resolved here, because the backend runs with the
        project as its folder and is handed `--outdir`: a relative output
        folder would be resolved by the child against the project, not by
        us against where the caller stood (miri-py #43).

        Args:
            project_path: The project to build.
            output_dir: Where artifacts land; the project's dist/ when None.
            validate_first: Whether a failed validation aborts the build.
            verify: Whether a failed MUST ends the build.
            previous_releases: Prior wheels, newest first.
            attest: Whether to write a conformance receipt into the wheel.
            api_graph: Whether to generate the withdrawn api-graph.json.
            generate_metadata: Whether to regenerate the metadata first.
            wheel_only: Whether to skip the sdist.
            expected_version: The metadata version the caller believes is
                on disk; empty to skip the check.

        Returns:
            The job.

        Raises:
            ServiceError: CONFLICT when the metadata on disk is not the
                expected version; GENERATION_FAILED when generation was
                asked for and the project cannot be planned for.
        """
        project = project_path.resolve()
        output = (
            output_dir.resolve()
            if output_dir is not None
            else project / ProjectDirectory.DIST
        )
        check_expected_version(
            expected_version,
            recorded_version(project),
            f"{project}'s agent metadata",
        )
        generator: MetadataGenerator | None = None
        documents = []
        if generate_metadata:
            try:
                generator = MetadataGenerator(project)
                documents = list(generator.plan_metadata(include_api_graph=api_graph))
            except (OSError, ValueError) as error:
                raise ServiceError(
                    ErrorCode.GENERATION_FAILED,
                    ERROR_CANNOT_PLAN.format(path=project, error=error),
                ) from error
        command = [sys.executable, "-m", "build"]
        if wheel_only:
            command.append("--wheel")
        command.extend(["--outdir", str(output)])
        plan = BuildPlan(
            project_path=str(project),
            output_dir=str(output),
            validate_first=validate_first,
            generate_metadata=generate_metadata,
            metadata_documents=documents,
            build_command=command,
            existing_artifacts=(
                sorted(str(path) for path in output.glob("*.whl"))
                if output.is_dir()
                else []
            ),
            api_graph=api_graph,
            verify=verify,
            attest=attest,
        )
        return cls(
            build_plan=plan,
            generator=generator,
            previous_releases=tuple(previous_releases),
        )

    def plan(self) -> BuildPayload:
        """What a run would do, having done nothing.

        Returns:
            The payload, marked as a dry run.
        """
        return BuildPayload(dry_run=True, plan=self.build_plan)

    def run(self, progress: ProgressSink | None = None) -> BuildRun:
        """Carry the plan out.

        Args:
            progress: Where to report each step.

        Returns:
            What the run did; its `failure()` is the verdict.

        Raises:
            ServiceError: VALIDATION_ERROR when --validate-first fails, with
                the errors as details; GENERATION_FAILED when generation
                raises outright; BUILD_FAILED when the backend fails, with
                its stderr as details.
        """
        sink = progress or NullProgressSink()
        plan = self.build_plan
        project = Path(plan.project_path)
        output = Path(plan.output_dir)
        notes = StepNotes()

        if plan.validate_first:
            self._validate(project, sink)
        documents = self._generate(sink)

        task = sink.task(PROGRESS_BUILD)
        output.mkdir(parents=True, exist_ok=True)
        started_at = time.time()
        completed = subprocess.run(  # noqa: S603 - the plan's own command
            plan.build_command, cwd=project, capture_output=True, text=True
        )
        if completed.returncode != 0:
            raise ServiceError(
                ErrorCode.BUILD_FAILED,
                ERROR_BACKEND.format(code=completed.returncode),
                details={DETAIL_STDERR: completed.stderr},
            )
        sink.update(task, description="✅ Package built")

        wheels = wheels_this_run_built(plan, output, started_at)
        task = sink.task(PROGRESS_ENHANCE)
        enhanced = enhance_dist_info(wheels, notes)
        sink.update(
            task,
            description="✅ Dist-info enhanced"
            if enhanced
            else "⚠️ Dist-info enhancement skipped",
        )
        failures, scoring_error = self._score(wheels, notes, sink)
        return BuildRun(
            plan=plan,
            wheels=tuple(wheels),
            documents=documents,
            must_failures=tuple(failures),
            scoring_error=scoring_error,
            notes=tuple(notes.notes),
        )

    def _validate(self, project: Path, sink: ProgressSink) -> None:
        """Refuse to build a project that does not validate.

        Args:
            project: The project.
            sink: Where to report.

        Raises:
            ServiceError: VALIDATION_ERROR, with the errors as details.
        """
        task = sink.task(PROGRESS_VALIDATE)
        result = MiriValidator().validate_project(project)
        if not result.is_compliant:
            raise ServiceError(
                ErrorCode.VALIDATION_ERROR,
                ERROR_NOT_VALID.format(project=project),
                details={DETAIL_ERRORS: list(result.error_messages())},
            )
        sink.update(task, description="✅ Validation passed")

    def _generate(self, sink: ProgressSink) -> dict[str, bool]:
        """Write the documents the plan names, with build-time stamps.

        Always regenerated: build-time metadata must carry build-time
        `generated_at` stamps, or the wheel fails MIRI-PY-011.

        Args:
            sink: Where to report.

        Returns:
            Each planned document and whether it was written.

        Raises:
            ServiceError: GENERATION_FAILED when generation raises
                outright, leaving no per-document verdict.
        """
        if self.generator is None:
            return {}
        task = sink.task(PROGRESS_GENERATE)
        try:
            written = self.generator.execute_plan(
                tuple(self.build_plan.metadata_documents)
            )
        except (OSError, ValueError) as error:
            raise ServiceError(
                ErrorCode.GENERATION_FAILED,
                ERROR_GENERATION_RAISED.format(error=error),
            ) from error
        complete = all(written.values())
        sink.update(
            task,
            description="✅ MIRI metadata generated"
            if complete
            else "⚠️ MIRI metadata incomplete",
        )
        return written

    def _score(
        self, wheels: list[Path], notes: StepNotes, sink: ProgressSink
    ) -> tuple[list[str], str]:
        """Score the wheels when the plan verifies or attests.

        Attestation alone fails soft, as it always has. Under --verify a
        scoring crash is a failure: reporting no failed MUST when nothing
        was assessed is a gate that passed without checking.

        Args:
            wheels: The wheels built.
            notes: Where to note an attestation that was skipped.
            sink: Where to report.

        Returns:
            The MUST failures, and why scoring raised under --verify.
        """
        plan = self.build_plan
        if not plan.scores():
            return [], ""
        task = sink.task(PROGRESS_SCORE)
        try:
            failures = attest_wheels(
                wheels, notes, self.previous_releases, attest=plan.attest
            )
        except Exception as error:  # Scoring can fail anywhere in the linter.
            sink.update(task, description="⚠️ Attestation skipped")
            if plan.verify:
                return [], ERROR_SCORING.format(error=error)
            notes.say(NOTE_ATTEST_SKIPPED.format(error=error), NoteLevel.DETAIL)
            return [], ""
        if failures:
            done = (
                f"❌ {len(failures)} MUST check(s) failed"
                if plan.attest
                else "❌ Wheel not verified"
            )
        else:
            done = (
                "✅ Conformance receipt written" if plan.attest else "✅ Wheel verified"
            )
        sink.update(task, description=done)
        return failures, ""


def wheels_this_run_built(
    plan: BuildPlan, output_dir: Path, started_at: float
) -> list[Path]:
    """The wheels this invocation produced, and only those.

    A rebuild of an unchanged version writes the same filename, so a path
    check alone called every wheel pre-existing from the second build on,
    and the enhancement step looped over nothing. An overwritten wheel is
    one this invocation produced; modification time says so, and the path
    check stays for a filesystem whose timestamps are too coarse.

    Args:
        plan: Carries what was already present before the build.
        output_dir: Where artifacts land.
        started_at: When the build command started.

    Returns:
        The wheels this run wrote.
    """
    already_there = set(plan.existing_artifacts)
    return [
        wheel
        for wheel in output_dir.glob("*.whl")
        if str(wheel) not in already_there
        or wheel.stat().st_mtime >= started_at - MTIME_GRANULARITY_SECONDS
    ]
