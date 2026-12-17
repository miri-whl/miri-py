"""What each gated tool's confirm token binds: the arguments, as a model.

A plan tool and its gated tool build the same model from their arguments,
and the token signs its JSON, so a token issued for one set of arguments
cannot open a run with another.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class InitArguments(BaseModel):
    """What a plan_init token binds.

    Attributes:
        path: The project folder.
        template: The template.
        force: Whether to overwrite.
        expected_version: The asserted metadata version.
    """

    model_config = ConfigDict(frozen=True)

    path: str
    template: str
    force: bool
    expected_version: str


class GenerateArguments(BaseModel):
    """What a plan_generate token binds.

    Attributes:
        path: The project folder.
        output_dir: Where the metadata lands.
        expected_version: The asserted metadata version.
    """

    model_config = ConfigDict(frozen=True)

    path: str
    output_dir: str | None
    expected_version: str


class BuildArguments(BaseModel):
    """What a plan_build token binds.

    Attributes:
        path: The project folder.
        output_dir: Where artifacts land.
        validate_first: Whether a failed validation aborts the build.
        verify: Whether a failed MUST ends the build.
        previous_releases: Prior wheels.
        attest: Whether to write a receipt into the wheel.
        api_graph: Whether to generate api-graph.json.
        generate_metadata: Whether to regenerate the metadata first.
        wheel_only: Whether to skip the sdist.
        expected_version: The asserted metadata version.
    """

    model_config = ConfigDict(frozen=True)

    path: str
    output_dir: str | None
    validate_first: bool
    verify: bool
    previous_releases: list[str]
    attest: bool
    api_graph: bool
    generate_metadata: bool
    wheel_only: bool
    expected_version: str


class ScoreExecuteArguments(BaseModel):
    """What a plan_score_execute token binds.

    Attributes:
        wheel: The wheel.
        profile: The Health profile.
        method: The Health method.
        previous_releases: Prior wheels.
        compare_to: An earlier report.
        network: Whether checks may reach endpoints.
    """

    model_config = ConfigDict(frozen=True)

    wheel: str
    profile: str
    method: str
    previous_releases: list[str]
    compare_to: str | None
    network: bool
