"""Our model must declare every field the standard's check schema does.

`CheckDefinition` ignores unknown keys, which is the right default for a
vendored mirror — a re-pin that adds a field must not break the build.
It is the wrong default for going unnoticed: the field arrives, the
model drops it, and the scorer carries on as though the standard had not
changed.

The live case: `phase-0.4.1` adds `scoring: gate` to MIRI-PY-001 to 003.
Validated against the model today it passes and the field vanishes, so a
re-pin would score three gated checks at full weight and nothing would
say so. This test makes the next such addition fail here instead.
"""

import json
from pathlib import Path

import pytest

from miri_py.linter.checks.models import CheckDefinition

DATA_DIR = Path(__file__).resolve().parents[4] / "src/miri_py/linter/checks/data"

# Every family vendors its own copy of the schema so each mirror verifies
# standalone; all four must stay covered.
SCHEMAS = sorted(DATA_DIR.glob("**/check-v2.json"))


def read_by_the_model() -> set[str]:
    """Every document key `CheckDefinition` reads.

    The field name and the document key are not always the same: v2's
    `$schema` is not a legal Python identifier, so the model declares it
    as `schema_url` with an alias. Comparing schema properties against
    `model_fields` alone reported that field as unread while the model
    read it perfectly well — and would have gone on doing so for every
    future aliased key, which is the false negative a coverage guard can
    least afford.

    Returns:
        The document keys, alias where one is declared and field name
        otherwise.
    """
    return {
        info.validation_alias if isinstance(info.validation_alias, str) else name
        for name, info in CheckDefinition.model_fields.items()
    }


@pytest.mark.unit
class TestDefinitionCoverage:
    """A field the standard declares is a field we read."""

    def test_schemas_were_found(self):
        """A glob that matches nothing would pass every test below."""
        assert SCHEMAS, f"no check-v2.json under {DATA_DIR}"

    @pytest.mark.parametrize(
        "schema_path", SCHEMAS, ids=lambda p: p.parent.name or "python-wheel"
    )
    def test_the_model_declares_every_schema_field(self, schema_path: Path):
        """Otherwise the field is silently dropped on the next re-pin."""
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        declared = set(schema.get("properties", {}))
        missing = sorted(declared - read_by_the_model())
        assert not missing, (
            f"{schema_path.relative_to(DATA_DIR.parent)} declares fields "
            f"CheckDefinition does not read: {missing}. Add them to the "
            "model, or the scorer will ignore what the standard now says."
        )

    @pytest.mark.parametrize(
        "schema_path", SCHEMAS, ids=lambda p: p.parent.name or "python-wheel"
    )
    def test_every_vendored_definition_is_fully_modelled(self, schema_path: Path):
        """The schema is the contract; the definitions are the evidence."""
        import yaml

        modelled = read_by_the_model()
        for definition_path in sorted(schema_path.parent.glob("MIRI-*.yaml")):
            raw = yaml.safe_load(definition_path.read_text(encoding="utf-8"))
            unread = sorted(set(raw) - modelled)
            assert not unread, (
                f"{definition_path.name} carries keys the model does not "
                f"read: {unread}"
            )
