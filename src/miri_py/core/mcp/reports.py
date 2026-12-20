"""The last score report a producer server made, kept for its resource (M7).

`score` and `score_execute` return a lint-report-v1 document to the agent
that called them; the server keeps the latest one so a client can read it
again at `miri://project/score/last` without scoring again and without a
path. It is kept in memory, for this server's life: a free tool writes
nothing into the project, so the report has no file to live in.
"""

from __future__ import annotations

import threading

from ..json_types import JsonObject


class LastReport:
    """The latest lint-report-v1 document a tool produced for this project.

    `score_execute` finishes on its run's thread while `score` answers on
    the SDK's worker threads, so the slot is guarded by a lock.
    """

    def __init__(self) -> None:
        """Start empty: nothing has been scored yet."""
        self._lock = threading.Lock()
        self._document: JsonObject | None = None

    def keep(self, document: JsonObject) -> None:
        """Keep a report, in place of the one before it.

        Args:
            document: The lint-report-v1 document a score produced.
        """
        with self._lock:
            self._document = document

    def latest(self) -> JsonObject | None:
        """The report kept last.

        Returns:
            The document, or None when nothing was scored yet.
        """
        with self._lock:
            return self._document
