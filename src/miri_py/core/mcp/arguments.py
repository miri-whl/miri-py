"""The arguments every feature's producer-server tools share, and their checks.

A tool's argument is an `Annotated` type whose description the agent
reads; one written here is read the same way by every tool that takes it.
"""

from __future__ import annotations

from collections.abc import Collection
from typing import Annotated, Final

from pydantic import Field

from miri_framework.cli.output import ErrorCode

from ..service import ServiceError

ERROR_NOT_A_CHOICE: Final[str] = "{field} {value!r} is not one of: {choices}"


Project = Annotated[
    str,
    Field(
        description="The project folder, or a folder in it, relative to the "
        "project. The project itself when left out."
    ),
]


PreviousReleases = Annotated[
    list[str] | None,
    Field(
        description="Earlier release wheels of the same package, newest first, "
        "for the checks that compare releases."
    ),
]


Confirm = Annotated[
    str,
    Field(
        description="The confirm token the matching plan tool returned for these "
        "same arguments. Show the person the plan first; pass the token only once "
        "they agree. Left out, the call is refused with CONFIRMATION_REQUIRED, "
        "naming the plan tool."
    ),
]


ExpectedVersion = Annotated[
    str,
    Field(
        description="The metadata version you believe is on disk; the call is "
        "refused with CONFLICT if it moved. Empty to skip the check."
    ),
]


OutputDir = Annotated[
    str | None,
    Field(description="Where the output lands, relative to the project."),
]


def one_of(value: str, choices: Collection[str], field: str) -> str:
    """Refuse a value outside a closed set, as the command's choice does.

    Args:
        value: What the agent passed.
        choices: What the command accepts.
        field: The argument's name, for the refusal.

    Returns:
        The value.

    Raises:
        ServiceError: USAGE_ERROR naming the accepted values.
    """
    if value in choices:
        return value
    raise ServiceError(
        ErrorCode.USAGE_ERROR,
        ERROR_NOT_A_CHOICE.format(
            field=field, value=value, choices=", ".join(sorted(choices))
        ),
        details={"field": field},
    )
