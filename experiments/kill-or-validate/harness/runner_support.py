"""Tasks, transcripts, grading, and the (refusing) agent adapter.

Everything here is runnable and testable without API keys; the single
shipped agent adapter refuses to execute until the pre-registration is
frozen — accidental or fabricated results are structurally impossible.
"""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Final, Protocol

from pydantic import BaseModel, ConfigDict, Field

from .conditions import Condition

GRADING_TIMEOUT_SECONDS: Final[float] = 120.0


class TaskType(StrEnum):
    """Task families from the pre-registration (§3, Tasks)."""

    IMPLEMENT_FEATURE = "implement-feature"
    MIGRATE_BREAKING = "migrate-breaking"
    FIX_DEPRECATED = "fix-deprecated"
    CAPABILITY_QUESTION = "capability-question"
    DESTRUCTIVE_CLI = "destructive-cli"


class Task(BaseModel):
    """One experimental task with executable ground truth."""

    model_config = ConfigDict(frozen=True)

    id: str = Field(default="")
    package: str = Field(default="")
    type: TaskType = Field(default=TaskType.IMPLEMENT_FEATURE)
    statement: str = Field(default="")
    grading_suite: str = Field(
        default="", description="Repo-relative path of the pytest suite"
    )


class ApiMode(StrEnum):
    """How a transcript's model output was obtained. There is no way to
    record canned data as a real call."""

    REAL = "real"
    REPLAY = "replay"  # re-analysis of a stored real transcript


class Transcript(BaseModel):
    """One cell's full record (pre-registration §7 integrity rules)."""

    model_config = ConfigDict(frozen=True)

    task_id: str = Field(default="")
    condition: Condition = Field(default=Condition.PACKAGE_ONLY)
    harness: str = Field(default="")
    model: str = Field(default="", description="Exactly as billed")
    seed: int = Field(default=0, ge=0)
    api_mode: ApiMode = Field(default=ApiMode.REAL)
    prompt: str = Field(default="")
    output: str = Field(default="")
    prompt_tokens: int = Field(default=0, ge=0)
    completion_tokens: int = Field(default=0, ge=0)
    tool_calls: int = Field(default=0, ge=0)
    started_at: str = Field(default="")
    finished_at: str = Field(default="")


def append_transcript(path: Path, transcript: Transcript) -> None:
    """Append one transcript to the run's JSONL log.

    Args:
        path: The run's transcript file.
        transcript: The completed cell record.
    """
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(transcript.model_dump(mode="json")) + "\n")


class GradeResult(BaseModel):
    """The grading suite's verdict for one answer."""

    model_config = ConfigDict(frozen=True)

    passed: bool = Field(default=False)
    output: str = Field(default="")
    graded_at: str = Field(default="")


def grade(answer_file: Path, grading_suite: Path) -> GradeResult:
    """Run the task's pytest suite against the agent's answer file.

    The suite receives the answer path via the MIRI_ANSWER_FILE
    environment variable; its exit code is the verdict — executable
    ground truth, no judges.

    Args:
        answer_file: The agent-produced solution file.
        grading_suite: The task's pytest file.

    Returns:
        The verdict with the suite's combined output.
    """
    completed = subprocess.run(
        [sys.executable, "-m", "pytest", str(grading_suite), "-q", "--tb=short"],
        capture_output=True,
        text=True,
        timeout=GRADING_TIMEOUT_SECONDS,
        env={"MIRI_ANSWER_FILE": str(answer_file), "PATH": "/usr/bin:/bin"},
    )
    return GradeResult(
        passed=completed.returncode == 0,
        output=(completed.stdout + completed.stderr)[-4000:],
        graded_at=datetime.now(UTC).isoformat(timespec="seconds"),
    )


class AgentAdapter(Protocol):
    """A real tool-use harness the experiment can drive."""

    def run(self, prompt: str, workdir: Path, seed: int) -> Transcript:
        """Run one cell and return its honest transcript."""
        ...


class UnfundedAdapter:
    """The only shipped adapter: refuses until the run is authorized.

    The refusal is the integrity feature — no adapter, no accidental
    results, no way to generate data before the pre-registration freeze.
    """

    def run(self, prompt: str, workdir: Path, seed: int) -> Transcript:
        """Refuse to run.

        Args:
            prompt: Unused.
            workdir: Unused.
            seed: Unused.

        Raises:
            NotImplementedError: Always, with the authorization pointer.
        """
        raise NotImplementedError(
            "No live agent adapter is enabled. Freeze "
            "docs/validation/kill-or-validate-preregistration.md and add a "
            "funded adapter implementing AgentAdapter before any run."
        )
