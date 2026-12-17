"""A migration guide's change lists are declared, not free-form.

`MigrationGuide.breaking_changes` and its siblings were
`list[dict[str, JsonValue]]`, documented as "boundary data supplied by
the caller and passed through untouched". The shape is not the caller's:
`migration-guide-v1.json` defines it, this package vendors that schema,
and `MIRI-PY-009` validates against it. It was known on both sides of
the call and declared on neither.

The consequence was measurable. The builder happily produced documents
that fail its own schema — a severity of `"HIGH"` or an id of `"BC1"`
went straight through, and nothing objected until something read the
document back, if anything ever did.

Two deliberate behaviour changes, both narrowing: the builder now
refuses inputs that would produce an invalid document, naming the field
and the allowed values. Pass-through is unaffected — `extra="allow"`
still carries a field the schema gains before we resync.
"""

from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import pytest
from pydantic import ValidationError

from miri_py.features.generate.engine.builders.migration_builder import (
    BreakingChange,
    ChangeSets,
    ChangeSeverity,
    MigrationBuilder,
)

pytestmark = pytest.mark.unit

VALID_CHANGE = {
    "id": "bc_1",
    "severity": "high",
    "component": "api",
    "change": "renamed",
    "old_code": "a()",
    "new_code": "b()",
}


@pytest.fixture(scope="module")
def schema() -> dict[str, object]:
    """The vendored migration-guide schema."""
    path = (
        Path(__file__).resolve().parents[3]
        / "src/miri_py/schemas/migration-guide-v1.json"
    )
    return json.loads(path.read_text())


def _guide(changes: ChangeSets) -> dict[str, object]:
    """One built guide."""
    return MigrationBuilder().build_migration_guide("1.0.0", "2.0.0", changes)


class TestTheBuilderProducesValidDocuments:
    """What the builder emits passes its own schema."""

    def test_a_valid_change_produces_a_valid_document(
        self, schema: dict[str, object]
    ) -> None:
        """The happy path, checked against the schema rather than asserted."""
        jsonschema.validate(_guide(ChangeSets(breaking_changes=[VALID_CHANGE])), schema)

    def test_an_empty_guide_is_valid(self, schema: dict[str, object]) -> None:
        """No changes is a document too."""
        jsonschema.validate(_guide(ChangeSets()), schema)

    @pytest.mark.parametrize("severity", ["HIGH", "urgent", "Critical", ""])
    def test_a_severity_outside_the_enum_is_refused(self, severity: str) -> None:
        """The schema fixes this vocabulary, so the builder does too.

        Before, each of these produced a schema-invalid document with no
        error raised anywhere.
        """
        with pytest.raises(ValidationError):
            ChangeSets(breaking_changes=[{**VALID_CHANGE, "severity": severity}])

    @pytest.mark.parametrize("change_id", ["BC1", "1bc", "bc-1", "bc 1"])
    def test_an_id_outside_the_pattern_is_refused(self, change_id: str) -> None:
        """`^[a-z_][a-z0-9_]*$`, on all three change types."""
        with pytest.raises(ValidationError):
            ChangeSets(breaking_changes=[{**VALID_CHANGE, "id": change_id}])

    def test_every_severity_the_enum_names_is_accepted(
        self, schema: dict[str, object]
    ) -> None:
        """The other direction: nothing valid was narrowed away."""
        for severity in ChangeSeverity:
            guide = _guide(
                ChangeSets(breaking_changes=[{**VALID_CHANGE, "severity": severity}])
            )
            jsonschema.validate(guide, schema)


class TestPublishedShape:
    """Entries publish what the caller set, and nothing else."""

    def test_unset_optional_fields_are_absent_rather_than_null(self) -> None:
        """An entry used to be a dict of exactly the caller's keys.

        Publishing `reason: null` where the caller said nothing would
        report an absence as a measurement.
        """
        entry = _guide(ChangeSets(breaking_changes=[VALID_CHANGE]))["breaking_changes"]
        assert isinstance(entry, list)
        assert set(entry[0]) == set(VALID_CHANGE)

    def test_a_field_the_schema_does_not_name_is_carried(self) -> None:
        """`extra="allow"` keeps the pass-through the dict had.

        A caller on a newer standard than our pinned schema must not
        lose data by passing through this builder.
        """
        entries = _guide(
            ChangeSets(breaking_changes=[{**VALID_CHANGE, "future_field": "carried"}])
        )["breaking_changes"]
        assert isinstance(entries, list)
        assert entries[0]["future_field"] == "carried"

    def test_the_severity_publishes_as_its_string(self) -> None:
        """An enum member must serialise to the schema's spelling."""
        entries = _guide(ChangeSets(breaking_changes=[VALID_CHANGE]))[
            "breaking_changes"
        ]
        assert isinstance(entries, list)
        assert entries[0]["severity"] == "high"

    def test_the_model_is_reachable_by_field(self) -> None:
        """The point of the exercise: no string key to read an entry."""
        change = BreakingChange(**VALID_CHANGE)
        assert change.severity is ChangeSeverity.HIGH
        assert change.component == "api"
