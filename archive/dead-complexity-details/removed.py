"""Removed 2026-09-11. See README.md in this directory."""

# From src/miri_py/linter/analyzers/findings/documents.py

class ComplexityDetails(MetricsDocument):
    """The raw measurement, as the radon runner returned it.

    Attributes:
        average_complexity: Mean across the functions measured.
        max_complexity: The worst single function.
        functions_count: How many were measured.
    """

    average_complexity: float | None = None
    max_complexity: float | None = None
    functions_count: int | None = None

    note: str | None = None
    error: str | None = None



# From src/miri_py/linter/analyzers/findings/security.py,
# on class ComplexityMeasurement.

    def as_details(self) -> dict[str, JsonValue]:
        """The raw measurement, as `_run_cyclomatic_complexity` returned it.

        Returns:
            The measurement document.
        """
        return (
            ComplexityDetails(
                average_complexity=self.average_complexity,
                max_complexity=self.max_complexity,
                functions_count=self.functions_count,
            )
            .with_error(self.error)
            .as_document()
        )

