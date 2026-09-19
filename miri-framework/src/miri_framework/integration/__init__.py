"""The Agent Integration Contract, implemented host-free.

An event is a request and a response is the §4 envelope, so a binding
built on this is testable with no host at all — which is what keeps its
author from also being the author of its acceptance criteria. Host
adapters live in `bindings/` and hold no judgement of their own.
"""

from .events import AgentEvent, EventKind, EventPhase, EventSubject
from .findings import Finding, FindingLevel, TriggerResponse, unsupported
from .triggers import TriggerEngine

__all__ = [
    "AgentEvent",
    "EventKind",
    "EventPhase",
    "EventSubject",
    "Finding",
    "FindingLevel",
    "TriggerEngine",
    "TriggerResponse",
    "unsupported",
]
