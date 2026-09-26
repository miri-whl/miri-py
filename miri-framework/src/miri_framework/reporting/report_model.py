"""The base every lint-report-v1 part shares.

Split out of `lint_report` when that module crossed the project's
~700-line cap. It lives alone rather than beside the models because
`substance_models` needs it too, and a base importable from only one of
its two dependents is a cycle waiting to be written.

`lint_report` re-exports this, so `reporting.lint_report.ReportModel`
and `reporting.ReportModel` both keep resolving.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from ..json_types import JsonObject


class ReportModel(BaseModel):
    """Base for every part of the report.

    `exclude_none` at dump time is what keeps an unset optional key out
    of the document rather than publishing it as null.
    """

    model_config = ConfigDict(frozen=True)

    def as_document(self) -> JsonObject:
        """This part as the report publishes it.

        Returns:
            The JSON-ready object, without its unset optional keys.
        """
        return self.model_dump(mode="json", exclude_none=True)
