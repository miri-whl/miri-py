"""Two scales, and each field now takes only its own.

`COMPLEXITY_*` was a flat run of seven constants, which is how two
different things came to be one vocabulary:

* **code complexity** — `simple`, `moderate`, `complex`, `unknown`, a
  property of the code, produced by `parsers/analysis/complexity.py`;
* **learner level** — `beginner`, `intermediate`, `advanced`, a property
  of the *audience*, produced by `parsers/example_annotations.py` and
  published on each pattern in `usage-patterns.json`.

One flat run meant one regex, so `CodeComplexity.level` accepted
`beginner` and the example models accepted anything at all. This file
used to *record* that overlap and mark which assertions would flip when
someone narrowed the fields. They are flipped here.

The standard settled it rather than taste: `usage-patterns-v1` and both
`api_component` and `method_info` in `sdk-manifest-v1` constrain
`complexity` to exactly the three learner levels, and no published field
carries a code level at all. A loose `str` there was not a wider
contract, it was an unchecked one — `Complexity: banana` in a docstring
reached `usage-patterns.json` and made the document fail MIRI-PY-008,
which this package runs against its own wheel.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

import miri_py
from miri_py.constants.metadata import CodeComplexityLevel, LearnerLevel
from miri_py.core.models import CodeComplexity
from miri_py.features.generate.engine.types import (
    ExampleMetadata,
    ExamplePattern,
    UsagePatternRecord,
)

pytestmark = pytest.mark.unit

SCHEMA_DIR = Path(miri_py.__file__).parent / "schemas"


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


class TestTheSchemaSettlesTheVocabulary:
    """`LearnerLevel` is the published `complexity`, in all three places."""

    @pytest.mark.parametrize(
        ("schema", "pointer"),
        [
            ("usage-patterns-v1.json", ("usage_pattern",)),
            ("sdk-manifest-v1.json", ("api_component",)),
            ("sdk-manifest-v1.json", ("method_info",)),
        ],
    )
    def test_the_published_enum_is_the_learner_levels(
        self, schema: str, pointer: tuple[str, ...]
    ) -> None:
        """Every schema that publishes a complexity names these three."""
        doc = json.loads((SCHEMA_DIR / schema).read_text())
        node = doc["definitions"]
        for step in pointer:
            node = node[step]
        declared = node["properties"]["complexity"]["enum"]
        assert set(declared) == {level.value for level in LearnerLevel}

    def test_no_schema_publishes_a_code_level(self) -> None:
        """`simple` and friends appear in no document the standard defines.

        If one ever does, this is where to notice — a code level with a
        published home would need its own field, not this one.
        """
        code_levels = {level.value for level in CodeComplexityLevel}
        for schema in SCHEMA_DIR.glob("*.json"):
            doc = json.loads(schema.read_text())

            def enums(node: object) -> list[list[str]]:
                found: list[list[str]] = []
                if isinstance(node, dict):
                    if isinstance(node.get("enum"), list):
                        found.append(node["enum"])
                    for value in node.values():
                        found.extend(enums(value))
                elif isinstance(node, list):
                    for value in node:
                        found.extend(enums(value))
                return found

            for declared in enums(doc):
                assert not (
                    code_levels & set(declared)
                ), f"{schema.name} publishes a code-complexity level"


class TestEachFieldTakesOnlyItsOwnScale:
    """Flipped from the recorded overlap. This is the decision."""

    @pytest.mark.parametrize("level", list(CodeComplexityLevel))
    def test_code_complexity_accepts_its_own(self, level: CodeComplexityLevel) -> None:
        """The values `parsers/analysis/complexity.py` produces."""
        assert CodeComplexity(level=level).level is level

    @pytest.mark.parametrize("level", list(LearnerLevel))
    def test_code_complexity_refuses_a_learner_level(self, level: LearnerLevel) -> None:
        """This is the assertion the old file marked as the one to flip.

        `CodeComplexity.level` took a value about the *reader* because
        one regex covered both scales.
        """
        with pytest.raises(ValidationError):
            CodeComplexity(level=level.value)

    def test_a_value_in_neither_scale_is_refused(self) -> None:
        """Unchanged, and still true."""
        with pytest.raises(ValidationError):
            CodeComplexity(level="nonsense")

    @pytest.mark.parametrize("model", [ExampleMetadata, ExamplePattern])
    def test_the_example_models_take_a_learner_level(
        self, model: type[ExampleMetadata] | type[ExamplePattern]
    ) -> None:
        """`complexity` was a plain `str` on both; it is the enum now."""
        assert model.model_fields["complexity"].annotation is LearnerLevel

    @pytest.mark.parametrize("model", [ExampleMetadata, ExamplePattern])
    def test_the_example_models_refuse_a_code_level(
        self, model: type[ExampleMetadata] | type[ExamplePattern]
    ) -> None:
        """`simple` is about the code, and is not publishable here."""
        with pytest.raises(ValidationError):
            model(complexity=CodeComplexityLevel.SIMPLE.value)

    def test_the_pattern_record_refuses_one_too(self) -> None:
        """`UsagePatternRecord` is what reaches `usage-patterns.json`."""
        with pytest.raises(ValidationError):
            UsagePatternRecord(id="x", complexity="banana")
