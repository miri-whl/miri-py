"""The decisions a build run settles before it makes any.

Both `cli/build.py` and `cli/build_reporting.py` need these, and a
model living in either one makes the other import it circularly. They
are data, so they live apart from the command that acts on them and the
renderer that displays them.

Re-exported from `cli/build.py`, so `miri_py.cli.build.BuildPlan` keeps
resolving for anything that already imports it that way.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from miri_py.core.generator import PlannedDocument


class BuildPlan(BaseModel):
    """Every decision a build run makes, settled before it makes any.

    The executor reads its branches from here rather than re-deriving
    them, so `--dry-run` reporting this plan is reporting the run itself
    — not a parallel description of it that can drift (MIRI-CLI-039).
    """

    model_config = ConfigDict(frozen=True)

    project_path: str = Field(default="")
    output_dir: str = Field(default="")
    validate_first: bool = Field(default=False)
    generate_metadata: bool = Field(default=False)
    metadata_documents: list[PlannedDocument] = Field(default_factory=list)
    build_command: list[str] = Field(default_factory=list)
    enhance_dist_info: bool = Field(default=True)
    existing_artifacts: list[str] = Field(default_factory=list)

    def steps(self) -> list[str]:
        """The run's steps in order, for a human reading a dry run.

        Returns:
            One line per step this build would perform.
        """
        lines: list[str] = []
        if self.validate_first:
            lines.append("validate MIRI compliance; abort the build if it fails")
        if self.generate_metadata:
            lines.append(
                f"regenerate {len(self.metadata_documents)} metadata document(s) "
                "with build-time stamps"
            )
        lines.append(f"run: {' '.join(self.build_command)}")
        if self.enhance_dist_info:
            lines.append("inject AGENT_EXAMPLES.json into the new wheel's dist-info")
        return lines


class BuildPayload(BaseModel):
    """Machine payload for `miri build`."""

    model_config = ConfigDict(frozen=True)

    command: str = Field(default="build")
    dry_run: bool = Field(default=False)
    plan: BuildPlan = Field(default_factory=BuildPlan)
    artifacts: list[str] = Field(default_factory=list)
