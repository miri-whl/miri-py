"""The decisions a build settles before it makes any, and what it reports.

Data, apart from the job that acts on it and the renderer that shows it.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from ...generate import PlannedDocument


class BuildPlan(BaseModel):
    """Every decision a build run makes, settled before it makes any.

    The run reads its branches from here rather than re-deriving them, so
    `--dry-run` reporting this plan is reporting the run itself
    (MIRI-CLI-039). It is also what a confirmation binds: everything here
    is something the run would do to the project or run in it.

    Attributes:
        project_path: The project, absolute.
        output_dir: Where artifacts land, absolute.
        validate_first: Whether a failed validation aborts the build.
        generate_metadata: Whether the metadata is regenerated first.
        metadata_documents: What generation writes, from the generator's
            own plan with the same arguments the run uses.
        build_command: The backend invocation, verbatim.
        enhance_dist_info: Whether AGENT_EXAMPLES.json is injected.
        existing_artifacts: Wheels already in the output folder.
        api_graph: Whether the withdrawn api-graph.json is generated.
        verify: Whether a failed MUST ends the build.
        attest: Whether the built wheel is rewritten in place with a
            conformance receipt.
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
    api_graph: bool = Field(default=False)
    verify: bool = Field(default=False)
    attest: bool = Field(default=False)

    def scores(self) -> bool:
        """Whether the run scores the built wheel.

        Returns:
            True when it verifies or attests.
        """
        return self.verify or self.attest

    def writes(self) -> list[str]:
        """Where miri itself writes: the output folder and the metadata.

        The backend writes where the project's own build says, which is
        project code; a person agreeing to the build agrees to that.

        Returns:
            The output folder, then each metadata document.
        """
        folder = [self.output_dir] if self.output_dir else []
        return [*folder, *(document.path for document in self.metadata_documents)]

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
        if self.attest:
            lines.append("score the wheel and write MIRI-CONFORMANCE.json into it")
        elif self.verify:
            lines.append("score the wheel")
        if self.verify:
            lines.append("end the build if a MUST check fails")
        return lines


class BuildPayload(BaseModel):
    """Machine payload for `miri build`.

    Attributes:
        command: The command that produced it.
        dry_run: Whether this was a preview.
        plan: What the run does, or did.
        artifacts: The wheels this run built.
    """

    model_config = ConfigDict(frozen=True)

    command: str = Field(default="build")
    dry_run: bool = Field(default=False)
    plan: BuildPlan = Field(default_factory=BuildPlan)
    artifacts: list[str] = Field(default_factory=list)


class NoteLevel(StrEnum):
    """How loudly a build note is shown."""

    #: Shown only with --verbose.
    DETAIL = "detail"
    #: Shown always, quietly.
    INFO = "info"
    #: Shown always, as a warning.
    WARNING = "warning"


class BuildNote(BaseModel):
    """One thing a build step wants a person to know.

    The steps printed these themselves; a service may not print, so they
    are collected and the command shows them.

    Attributes:
        text: What to say.
        level: How loudly.
    """

    model_config = ConfigDict(frozen=True)

    text: str
    level: NoteLevel = Field(default=NoteLevel.INFO)
