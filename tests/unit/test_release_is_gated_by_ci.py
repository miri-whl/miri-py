"""A tag must not publish an artifact the test suite has never seen.

0.9.0 shipped that way. The tag was pushed while `main` was still
behind it, and `ci.yml` fires on push-to-main and `pull_request`, so
nothing ran the suite, mypy, the audits or the docs build against that
commit. A consumer team downloaded the release, verified its checksums
and tested it before anyone noticed. The artifact happened to be
sound, which is the part worth being uncomfortable about.

`release.yml`'s own checks are real but partial: the tag against the
packaged version, a build through `miri build --verify`, and a score of
the result. A release gate that is a subset of the gate every merge
goes through is not a gate.

These assert the wiring rather than the behaviour, because the
behaviour runs on GitHub. What they protect against is the step being
dropped or reordered later, which is exactly how the hole appeared:
nobody removed a check, the release path simply never had one.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Final

import pytest
import yaml

WORKFLOWS: Final[Path] = Path(__file__).resolve().parents[2] / ".github" / "workflows"
#: The job name `ci.yml` publishes, which is what a check-runs query
#: matches on. If one is renamed the other has to move with it.
CI_JOB_NAME: Final[str] = "Lint and test with coverage"


def _workflow(name: str) -> dict[str, Any]:
    """One parsed workflow.

    Args:
        name: Its filename.

    Returns:
        The parsed YAML.
    """
    return yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))


def _release_steps() -> list[dict[str, Any]]:
    """The release job's steps, in order.

    Returns:
        The step mappings.
    """
    return _workflow("release.yml")["jobs"]["release"]["steps"]


@pytest.mark.unit
class TestTheReleaseWorkflowChecksCI:
    """The gate exists, runs first, and can fail."""

    def test_a_step_checks_this_commit_s_check_runs(self) -> None:
        """Without it, a tag is the only thing standing between a
        commit and the release page."""
        scripts = " ".join(step.get("run", "") for step in _release_steps())

        assert "check-runs" in scripts

    def test_it_runs_before_anything_is_built(self) -> None:
        """Afterwards the wrong artifact already exists.

        The same reasoning the tag-versus-version check carries, and
        the reason that one sits where it does.
        """
        names = [step.get("name") or step.get("uses", "") for step in _release_steps()]
        gate = next(index for index, name in enumerate(names) if "CI passed" in name)
        build = next(
            index for index, name in enumerate(names) if "Build the wheel" in name
        )

        assert gate < build

    def test_a_missing_run_fails_rather_than_passes(self) -> None:
        """Absence of an answer is not a passing answer.

        The same rule this codebase applies to advisory sources and to
        static resolution: nothing found is not nothing wrong.
        """
        gate = next(
            step for step in _release_steps() if "CI passed" in (step.get("name") or "")
        )
        script = gate["run"]

        assert script.rstrip().endswith("exit 1")
        assert "set -euo pipefail" in script

    def test_the_job_may_read_checks(self) -> None:
        """A permission the workflow did not previously need."""
        assert _workflow("release.yml")["permissions"].get("checks") == "read"


@pytest.mark.unit
class TestTheTwoWorkflowsAgreeOnTheJobName:
    """The gate matches by name, so the name is a contract."""

    def test_the_name_the_gate_waits_for_is_the_name_ci_publishes(self) -> None:
        """Renaming the CI job would make the gate wait for nothing.

        It would then fail closed rather than open, which is the right
        direction, but it would fail every release until someone
        noticed. Asserted here so the rename is caught instead.
        """
        published = {job.get("name") for job in _workflow("ci.yml")["jobs"].values()}
        gate = next(
            step for step in _release_steps() if "CI passed" in (step.get("name") or "")
        )

        assert CI_JOB_NAME in published
        assert CI_JOB_NAME in gate["run"]
