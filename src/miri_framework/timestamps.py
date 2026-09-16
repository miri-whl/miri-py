"""When something was generated, in the one format this project writes.

`datetime.now(UTC).isoformat(timespec="seconds")` was spelled out at
nine sites — every builder, the lint report, the MCP server and the
analyze-code report. The standard measures whether a document's
`generated_at` falls inside the build window, so the precision is part
of a check's behaviour rather than a formatting preference: seconds, not
microseconds, and UTC rather than local time.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Final

# Seconds, not microseconds. A stamp is compared against a build window,
# and sub-second precision only adds digits nothing reads.
STAMP_PRECISION: Final[str] = "seconds"


def utc_stamp() -> str:
    """The current time, as a generated document records it.

    Returns:
        An ISO-8601 UTC timestamp to the second.
    """
    return datetime.now(UTC).isoformat(timespec=STAMP_PRECISION)
