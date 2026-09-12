"""The report answers for a layer, and answers with a declared type.

Both callers used to reach these fields with
`getattr(report, layer.attribute)`. That types as `Any` however
precisely the six fields are declared, so the console read `is_valid`
and `score` off an unchecked value and the shared base class that
declares both went unused.

`result_for` casts, and the cast is only sound while every layer
attribute really does resolve to a `ValidationResult` subclass — which
is what the first test here pins.
"""

from __future__ import annotations

import pytest

from miri_py.linter.layers import ValidationLayer
from miri_py.linter.models.report import LinterReport
from miri_py.linter.models.results import ValidationResult

pytestmark = pytest.mark.unit


class TestLayerAccess:
    """`LinterReport.result_for` and the invariant it rests on."""

    def test_every_layer_attribute_is_a_validation_result(self) -> None:
        """The cast in `result_for` is sound for all six layers.

        Without this, a layer pointed at a field of some other type
        would be cast to `ValidationResult` and read anyway.
        """
        for layer in ValidationLayer:
            field = LinterReport.model_fields.get(layer.attribute)
            assert field is not None, f"{layer.name} names a field that is gone"
            annotation = field.annotation
            assert annotation is not None
            assert issubclass(annotation, ValidationResult), (
                f"{layer.name} resolves to {annotation!r}, which does not "
                "declare is_valid and score"
            )

    def test_result_for_returns_that_layers_result(
        self, sample_report: LinterReport
    ) -> None:
        """Each layer reads back the field it names."""
        for layer in ValidationLayer:
            assert sample_report.result_for(layer) is getattr(
                sample_report, layer.attribute
            )

    def test_layer_results_covers_every_layer_once(
        self, sample_report: LinterReport
    ) -> None:
        """The walk is over the enum, so a seventh layer joins it."""
        seen = [layer for layer, _ in sample_report.layer_results()]
        assert seen == list(ValidationLayer)

    def test_is_valid_is_derived_from_the_layers(
        self, sample_report: LinterReport
    ) -> None:
        """A single failing layer fails the report.

        `is_valid` spelled all six fields out by hand, so a seventh
        layer would have been left out of the answer silently.
        """
        for layer in ValidationLayer:
            report = sample_report.model_copy(deep=True)
            sample_report.result_for(layer)
            report.result_for(layer).is_valid = False
            assert not report.is_valid, f"{layer.name} did not fail the report"
