"""A docstring is a foreign document, so what it declares is checked.

`Complexity: banana` in an example's docstring used to validate into a
plain `str` field, ride through `UsagePatternRecord`, and land in
`usage-patterns.json` — where the schema enum rejects it. This package
generates that document and then fails it on MIRI-PY-008, so `miri
generate` produced output `miri lint` refused, with nothing said at
generation time.

An unrecognised declaration now falls back to what the code *measures*,
which is the one fallback that is not a value invented from a typo. An
absent label is a different thing to have said and keeps its default.
"""

from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import pytest

import miri_py
from miri_py.constants.metadata import LearnerLevel
from miri_py.features.generate.engine.builders.patterns_builder import PatternsBuilder
from miri_py.features.generate.engine.parsers.example_annotations import metadata_in
from miri_py.features.generate.engine.parsers.example_extractor import ExampleExtractor

pytestmark = pytest.mark.unit

#: Source with no branching, which measures as the simplest level.
FLAT_CODE = "print('hello')\n"

#: Source with enough branching to measure above it.
BRANCHY_CODE = (
    "for index in range(10):\n"
    "    if index:\n"
    "        try:\n"
    "            handle(index)\n"
    "        except ValueError:\n"
    "            continue\n"
) * 3


def _docstring(complexity: str | None) -> str:
    """An example docstring, with or without a Complexity label."""
    label = f"    Complexity: {complexity}\n" if complexity is not None else ""
    return f"Demo.\n\n    Some prose.\n\n{label}    Category: demo\n"


class TestWhatTheDocstringDeclares:
    """Declared, misspelled and absent are three different things."""

    @pytest.mark.parametrize("level", list(LearnerLevel))
    def test_a_declared_level_is_used_as_declared(self, level: LearnerLevel) -> None:
        """A valid declaration is never second-guessed by measurement."""
        annotations = metadata_in(_docstring(level.value))
        assert annotations.complexity_for(BRANCHY_CODE) is level

    def test_casing_does_not_matter(self) -> None:
        """`Complexity: ADVANCED` is a declaration, not a typo."""
        annotations = metadata_in(_docstring("ADVANCED"))
        assert annotations.complexity_for(FLAT_CODE) is LearnerLevel.ADVANCED

    def test_an_absent_label_keeps_the_default(self) -> None:
        """Not stating a level is not the same as misstating one.

        Only the invalid path changed, so an example that declares
        nothing publishes exactly what it published before, whatever its
        code measures at.
        """
        annotations = metadata_in(_docstring(None))
        assert annotations.complexity_for(BRANCHY_CODE) is LearnerLevel.BEGINNER

    @pytest.mark.parametrize("declared", ["banana", "simple", "moderate", "expert"])
    def test_an_unrecognised_declaration_measures_the_code(self, declared: str) -> None:
        """Including `simple` and `moderate` — code levels, not learner ones.

        The fallback varies with the source, which is what distinguishes
        measuring from defaulting.
        """
        annotations = metadata_in(_docstring(declared))
        assert annotations.unrecognised_complexity == declared
        assert annotations.complexity_for(FLAT_CODE) is LearnerLevel.BEGINNER
        assert annotations.complexity_for(BRANCHY_CODE) is LearnerLevel.ADVANCED


class TestTheDocumentStaysValid:
    """End to end: extraction, build, and the standard's own schema."""

    @pytest.fixture
    def schema(self) -> dict:
        """The vendored usage-patterns schema."""
        path = Path(miri_py.__file__).parent / "schemas" / "usage-patterns-v1.json"
        return json.loads(path.read_text())

    @pytest.mark.parametrize("declared", ["banana", "simple", "beginner", None])
    def test_the_built_document_validates(
        self, tmp_path: Path, schema: dict, declared: str | None
    ) -> None:
        """Whatever the docstring says, the document is publishable.

        Before the narrowing, `banana` reached `patterns[0].complexity`
        and this validation failed.
        """
        example = tmp_path / "demo.py"
        example.write_text(f'"""{_docstring(declared)}"""\n\n{BRANCHY_CODE}')

        records = ExampleExtractor().extract_from_file(example)
        document = PatternsBuilder().build_patterns(records)

        jsonschema.validate(document, schema)

    def test_the_misspelled_one_is_measured_not_defaulted(self, tmp_path: Path) -> None:
        """It publishes what the branchy source measures, not `beginner`."""
        example = tmp_path / "demo.py"
        example.write_text(f'"""{_docstring("banana")}"""\n\n{BRANCHY_CODE}')

        records = ExampleExtractor().extract_from_file(example)
        document = PatternsBuilder().build_patterns(records)

        assert document["patterns"][0]["complexity"] == LearnerLevel.ADVANCED
