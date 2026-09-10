"""How much of a package's surface is documented."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, JsonValue, computed_field

from .common import (
    NOTE_NO_PYTHON_FILES,
    PERFECT_PERCENTAGE,
    REPORTED_PRECISION,
    UNMEASURED,
    percentage,
)
from .documents import DocstringMetrics

NOTE_DOCS_NEED_SOURCE: str = "Documentation analysis requires source code"


class DocstringCoverage(BaseModel):
    """How much of a package's public surface is documented.

    Attributes:
        total_functions: Public functions found.
        documented_functions: How many carry a docstring.
        total_classes: Classes found.
        documented_classes: How many carry a docstring.
        files_analyzed: How many files were read.
    """

    model_config = ConfigDict(frozen=True)

    total_functions: int = Field(default=0, ge=0)
    documented_functions: int = Field(default=0, ge=0)
    total_classes: int = Field(default=0, ge=0)
    documented_classes: int = Field(default=0, ge=0)
    files_analyzed: int = Field(default=0, ge=0)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def total_items(self) -> int:
        """Everything that could carry a docstring.

        Returns:
            Functions and classes together.
        """
        return self.total_functions + self.total_classes

    @computed_field  # type: ignore[prop-decorator]
    @property
    def documented_items(self) -> int:
        """Everything that does carry one.

        Returns:
            Documented functions and classes together.
        """
        return self.documented_functions + self.documented_classes

    def coverage(self) -> float:
        """How much of the surface is documented.

        Returns:
            The percentage, rounded as the report publishes it.
        """
        return round(
            percentage(self.documented_items, self.total_items), REPORTED_PRECISION
        )

    def as_metrics(self) -> dict[str, JsonValue]:
        """This coverage as the report publishes it.

        Returns:
            The metrics document.
        """
        return DocstringMetrics(
            docstring_coverage=self.coverage(),
            total_functions=self.total_functions,
            documented_functions=self.documented_functions,
            total_classes=self.total_classes,
            documented_classes=self.documented_classes,
            files_analyzed=self.files_analyzed,
        ).as_document()

    @staticmethod
    def no_files() -> dict[str, JsonValue]:
        """Metrics for a package with no Python files.

        Returns:
            The metrics document, complete by vacuity.
        """
        return DocstringMetrics(
            docstring_coverage=PERFECT_PERCENTAGE,
            total_functions=0,
            documented_functions=0,
            total_classes=0,
            documented_classes=0,
            note=NOTE_NO_PYTHON_FILES,
        ).as_document()

    @staticmethod
    def not_measurable() -> dict[str, JsonValue]:
        """Metrics for an artifact whose source is not available.

        Returns:
            The metrics document, every measurement absent.
        """
        return DocstringMetrics(
            docstring_coverage=UNMEASURED,
            total_functions=UNMEASURED,
            documented_functions=UNMEASURED,
            total_classes=UNMEASURED,
            documented_classes=UNMEASURED,
            wheel_analysis=True,
            note=NOTE_DOCS_NEED_SOURCE,
        ).as_document()
