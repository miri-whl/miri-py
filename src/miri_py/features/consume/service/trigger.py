"""Answering one Agent Integration event (`miri trigger`).

A host binding translates its host's event into an `agent-event-v1`
event and back; the judgement stays here, on the far side of a process
boundary. The engine is the framework's `TriggerEngine`, which reads the
package through the same brief `miri consume` builds.
"""

from __future__ import annotations

from typing import Final

from pydantic import ValidationError

from miri_framework.cli.output import ErrorCode
from miri_framework.consume import BriefBuilder
from miri_framework.integration import AgentEvent, TriggerEngine, TriggerResponse

from ....core.service import ServiceError
from ..engine.provider import LocalMetadataProvider

ERROR_NO_EVENT: Final[str] = "no event given: pass --event or pipe one on stdin"
ERROR_INVALID_EVENT: Final[str] = (
    "event does not satisfy agent-event-v1: {count} problem(s)"
)
#: How many validation problems the error names; the count says the rest.
MAX_REPORTED_PROBLEMS: Final[int] = 5
DETAIL_ERRORS: Final[str] = "errors"


def respond_to_event(raw: str) -> TriggerResponse:
    """Answer one event given as JSON text.

    Args:
        raw: The event, as the binding sent it.

    Returns:
        The response: findings when there is something to report, the
        absent shape when there is not.

    Raises:
        ServiceError: USAGE_ERROR when no event is given; VALIDATION
            when it does not satisfy agent-event-v1. A malformed event is
            never answered with the absent shape: absence means "nothing
            to report about this package", and saying it here would tell
            a broken binding that everything is fine.
    """
    if not raw.strip():
        raise ServiceError(ErrorCode.USAGE_ERROR, ERROR_NO_EVENT)
    try:
        event = AgentEvent.model_validate_json(raw)
    except ValidationError as exc:
        raise ServiceError(
            ErrorCode.VALIDATION,
            ERROR_INVALID_EVENT.format(count=exc.error_count()),
            legacy_code=ErrorCode.VALIDATION_ERROR,
            details={
                DETAIL_ERRORS: [
                    str(error["loc"]) for error in exc.errors()[:MAX_REPORTED_PROBLEMS]
                ]
            },
        ) from exc
    engine = TriggerEngine(builder=BriefBuilder(LocalMetadataProvider()))
    return engine.respond(event)
