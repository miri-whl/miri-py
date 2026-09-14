"""Two scales share one regex, and this records it.

`COMPLEXITY_*` was a flat run of seven constants, which is how two
different things came to be one vocabulary:

* **code complexity** — `simple`, `moderate`, `complex`, a property of
  the code, produced by `parsers/analysis/complexity.py` and
  `docstring_parser.py`;
* **learner level** — `beginner`, `intermediate`, `advanced`, a property
  of the *audience*, produced by `parsers/example_annotations.py` and
  published on each pattern in `usage-patterns.json`.

`CodeComplexity.level` admits all seven, so it accepts `beginner` — and
`ExampleMetadata.complexity` / `ExamplePattern.complexity` are plain
`str`, so they accept anything at all.

The scales are named now. Narrowing each field to its own is a separate
decision that changes what a document may contain, so these tests state
the current behaviour rather than assert it is right. When someone
decides to narrow, the ones marked below are the ones that flip.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from miri_py.constants.metadata import CodeComplexityLevel, LearnerLevel
from miri_py.core.models import CodeComplexity

pytestmark = pytest.mark.unit


class TestTheTwoScalesAreDistinct:
    """Each names its own values and nothing else."""

    def test_they_do_not_overlap(self) -> None:
        """No value belongs to both."""
        code = {level.value for level in CodeComplexityLevel}
        learner = {level.value for level in LearnerLevel}
        assert not (code & learner)

    def test_together_they_are_the_seven(self) -> None:
        """The split loses nothing the flat run carried."""
        code = {level.value for level in CodeComplexityLevel}
        learner = {level.value for level in LearnerLevel}
        assert code | learner == {
            "simple",
            "moderate",
            "complex",
            "unknown",
            "beginner",
            "intermediate",
            "advanced",
        }

    @pytest.mark.parametrize("level", list(CodeComplexityLevel))
    def test_a_code_level_is_accepted(self, level: CodeComplexityLevel) -> None:
        """The values this field is actually produced with."""
        assert CodeComplexity(level=level.value).level == level.value


class TestTheCurrentOverlapIsRecorded:
    """Stated, not endorsed. These flip if the fields are narrowed."""

    @pytest.mark.parametrize("level", list(LearnerLevel))
    def test_a_learner_level_is_also_accepted_today(self, level: LearnerLevel) -> None:
        """`CodeComplexity.level` takes a value about the reader.

        This is the overlap. If someone narrows the field to
        `CodeComplexityLevel`, this test is where that shows up — change
        it deliberately rather than deleting it.
        """
        assert CodeComplexity(level=level.value).level == level.value

    def test_a_value_in_neither_scale_is_refused(self) -> None:
        """The regex is loose across the two scales, not open."""
        with pytest.raises(ValidationError):
            CodeComplexity(level="nonsense")

    def test_the_example_models_constrain_nothing(self) -> None:
        """`complexity` on both is a plain `str`.

        Narrowing these is the other half of the same decision.
        """
        from miri_py.core.types import ExampleMetadata, ExamplePattern

        for model in (ExampleMetadata, ExamplePattern):
            field = model.model_fields["complexity"]
            assert field.annotation is str
            assert not field.metadata, (
                f"{model.__name__}.complexity has gained a constraint; if it "
                "was narrowed to a scale, say so here"
            )
