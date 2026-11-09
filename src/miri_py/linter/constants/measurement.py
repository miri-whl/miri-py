"""What the legacy layers do and do not measure.

`BestPracticesResult` scored itself as
`security * 0.4 + 85.0 * 0.3 + 80.0 * 0.3`, where both literals sat
under a TODO. Sixty per cent of the layer was a constant, so it could
not fall below 49.5 or rise above 89.5 for any package, and it reached
a reader as a measurement.

Naming the gap is the fix rather than filling it with a number. A
reader cannot tell an uncomputed value from a computed one, and
telling those apart is the argument this project makes to the
standards body about `truncated`, about absent payloads and about
static resolution. It applies to our own output too.
"""

from __future__ import annotations

from typing import Final

#: Dimension names reported as not measured by the best-practices
#: layer. Add to this when a dimension is dropped; remove from it when
#: one is implemented, and the score picks it up in the same change.
UNMEASURED_DIMENSIONS: Final[tuple[str, ...]] = ("performance", "maintainability")

#: The same for the quality layer, which carried `readme_quality=80.0`
#: and `example_code_quality=70.0` under TODOs at weights of 0.1 and
#: 0.05. Eleven and a half points of a hundred were therefore a
#: constant, and that layer could not score below them either.
UNMEASURED_QUALITY_DIMENSIONS: Final[tuple[str, ...]] = (
    "readme",
    "example code",
)

#: What the quality layer weighs, over the dimensions it measures.
#: Normalised by their sum at use, so dropping or adding one does not
#: mean rebalancing the others by hand, and no rounded decimal has to
#: be written out.
WEIGHT_DOCSTRINGS: Final[float] = 0.20
WEIGHT_ANNOTATIONS: Final[float] = 0.15
WEIGHT_PEP8: Final[float] = 0.15
WEIGHT_TESTS: Final[float] = 0.20
WEIGHT_DOCUMENTATION: Final[float] = 0.15

#: Shown wherever the layer's score is rendered, so the number is read
#: as covering one dimension rather than three.
UNMEASURED_NOTE: Final[str] = (
    "scored on the security scan alone; performance and maintainability "
    "are not measured"
)

#: The same, for the quality layer.
UNMEASURED_QUALITY_NOTE: Final[str] = (
    "readme and example code are not measured, and are left out of the "
    "score rather than assumed"
)
