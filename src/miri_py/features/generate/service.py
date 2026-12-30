"""Generate a project's agent metadata: prepare, plan, then run (phase 0.12.0, S3).

`GenerateJob.prepare` binds the generator to the project, checks the
caller's expected version, and makes the plan. `plan` reports it; `run`
executes that same plan, not a fresh one. The generator already kept the
plan and its execution in one place; what moves here is the command's
orchestration, so an MCP tool can call it.

A failed run says exactly which documents it wrote and which it did not.
The command used to guess from file modification times, because the
generator that ran was out of its reach; the job holds that generator, and
its per-document results are the answer.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from miri_framework.cli.output import ErrorCode

from ...core.service import (
    NullProgressSink,
    ProgressSink,
    ServiceError,
    check_expected_version,
)
from .engine.generator import MetadataGenerator, PlannedDocument

COMMAND_NAME: Final[str] = "generate"
LIFECYCLE_DOCUMENT: Final[str] = "lifecycle.json"
ERROR_CANNOT_PLAN: Final[str] = "cannot plan generation for {path}: {error}"
ERROR_RUN_FAILED: Final[str] = "generation reported failure for {path}"
PROGRESS_RUNNING: Final[str] = "Generating metadata..."
PROGRESS_DONE: Final[str] = "✅ Metadata generated"


class DocumentsOnDisk(BaseModel):
    """What a failed generation run left behind.

    The field names are the published `details` keys of GENERATION_FAILED,
    which its suggestions tell a caller to read.

    Attributes:
        written: Documents this run wrote, sorted.
        failed: Documents it failed to write, sorted.
    """

    model_config = ConfigDict(frozen=True)

    written: list[str]
    failed: list[str]

    def total(self) -> int:
        """How many documents the run tried to write.

        Returns:
            Those written and those that failed.
        """
        return len(self.written) + len(self.failed)


class GeneratePayload(BaseModel):
    """Machine payload for `miri generate`.

    Attributes:
        command: The command that produced it.
        package: The project as the caller named it.
        output_dir: Where the metadata lands.
        dry_run: Whether this was a preview. Always present, so a caller
            reading the payload alone can tell a plan from a report of
            work done; both carry the same `planned` list.
        planned: The documents the run touches.
        written: The documents the run wrote; empty for a dry run.
        failed: The documents it failed to write.
    """

    model_config = ConfigDict(frozen=True)

    command: str = Field(default=COMMAND_NAME)
    package: str = Field(default="")
    output_dir: str = Field(default="")
    dry_run: bool = Field(default=False)
    planned: list[PlannedDocument] = Field(default_factory=list)
    written: list[str] = Field(default_factory=list)
    failed: list[str] = Field(default_factory=list)

    def writes(self) -> list[str]:
        """The folder the metadata lands in, and every document the run touches.

        Returns:
            Their paths: the folder first, then the documents in plan order.
        """
        folder = [self.output_dir] if self.output_dir else []
        return [*folder, *(document.path for document in self.planned)]


def recorded_version(project: Path) -> str:
    """The version a project's metadata on disk records.

    Args:
        project: The project.

    Returns:
        The version, or "" when there is no readable metadata or no package
        to find it in: nothing on disk is never a conflict.
    """
    try:
        return MetadataGenerator(project_path=project).recorded_version()
    except (OSError, ValueError):
        return ""


@dataclass(frozen=True)
class GenerateJob:
    """A prepared `generate`: the generator bound and the plan made.

    Attributes:
        package_path: The project as the caller named it.
        generator: The generator bound to it.
        plan_entries: The documents the run touches, in order.
    """

    package_path: Path
    generator: MetadataGenerator
    plan_entries: tuple[PlannedDocument, ...]

    @classmethod
    def prepare(
        cls,
        package_path: Path,
        output_dir: Path | None = None,
        expected_version: str = "",
    ) -> GenerateJob:
        """Bind the generator and make the plan.

        Args:
            package_path: The project.
            output_dir: Where the metadata lands; the package's
                `agent-metadata/` when None.
            expected_version: The metadata version the caller believes is
                on disk; empty to skip the check.

        Returns:
            The job.

        Raises:
            ServiceError: GENERATION_FAILED when the project cannot be
                planned for (no package, unreadable source); CONFLICT when
                the metadata on disk is not the expected version.
        """
        try:
            generator = MetadataGenerator(
                project_path=package_path, output_dir=output_dir
            )
            plan = generator.plan_metadata(include_complexity=False)
        except (OSError, ValueError) as error:
            raise ServiceError(
                ErrorCode.GENERATION_FAILED,
                ERROR_CANNOT_PLAN.format(path=package_path, error=error),
            ) from error
        check_expected_version(
            expected_version,
            generator.recorded_version(),
            str(generator.output_dir / LIFECYCLE_DOCUMENT),
        )
        return cls(package_path=package_path, generator=generator, plan_entries=plan)

    def import_name(self) -> str:
        """The package's import name, for the line that makes it discoverable.

        Returns:
            The package directory's name; the generator refuses a project
            without one, so there always is one.
        """
        return self.generator.package_dir.name

    def plan(self) -> GeneratePayload:
        """What a run would write, having written nothing.

        Returns:
            The payload, marked as a dry run.
        """
        return self._payload(dry_run=True)

    def run(self, progress: ProgressSink | None = None) -> GeneratePayload:
        """Execute the plan.

        Generation does not stop at a failed document, so a failure leaves
        a partial set on disk; the error's details name which documents
        are which.

        Args:
            progress: Where to report the run.

        Returns:
            The payload, naming every document written.

        Raises:
            ServiceError: GENERATION_FAILED, with the documents written and
                failed as details, when any document failed.
        """
        sink = progress or NullProgressSink()
        task = sink.task(PROGRESS_RUNNING, total=len(self.plan_entries))
        results = self.generator.execute_plan(
            self.plan_entries, include_complexity=False
        )
        sink.update(task, description=PROGRESS_DONE, completed=len(self.plan_entries))
        written = sorted(
            entry.name
            for entry in self.plan_entries
            if not entry.is_removal() and results.get(entry.name)
        )
        failed = sorted(name for name, succeeded in results.items() if not succeeded)
        if failed:
            raise ServiceError(
                ErrorCode.GENERATION_FAILED,
                ERROR_RUN_FAILED.format(path=self.package_path),
                details=DocumentsOnDisk(written=written, failed=failed).model_dump(),
            )
        return self._payload(dry_run=False, written=written)

    def _payload(
        self, *, dry_run: bool, written: list[str] | None = None
    ) -> GeneratePayload:
        """The payload for this job.

        Args:
            dry_run: Whether it reports a preview.
            written: The documents written, for a run.

        Returns:
            The payload.
        """
        return GeneratePayload(
            package=str(self.package_path),
            output_dir=str(self.generator.output_dir),
            dry_run=dry_run,
            planned=list(self.plan_entries),
            written=written or [],
        )
