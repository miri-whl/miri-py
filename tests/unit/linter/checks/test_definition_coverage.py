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
SCHEMAS = sorted(DATA_DIR.glob("**/check-v1.json"))


@pytest.mark.unit
class TestDefinitionCoverage:
    """A field the standard declares is a field we read."""

    def test_schemas_were_found(self):
        """A glob that matches nothing would pass every test below."""
        assert SCHEMAS, f"no check-v1.json under {DATA_DIR}"

    @pytest.mark.parametrize(
        "schema_path", SCHEMAS, ids=lambda p: p.parent.name or "python-wheel"
    )
    def test_the_model_declares_every_schema_field(self, schema_path: Path):
        """Otherwise the field is silently dropped on the next re-pin."""
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        declared = set(schema.get("properties", {}))
        modelled = set(CheckDefinition.model_fields)
        missing = sorted(declared - modelled)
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

        modelled = set(CheckDefinition.model_fields)
        for definition_path in sorted(schema_path.parent.glob("MIRI-*.yaml")):
            raw = yaml.safe_load(definition_path.read_text(encoding="utf-8"))
            unread = sorted(set(raw) - modelled)
            assert not unread, (
                f"{definition_path.name} carries keys the model does not "
                f"read: {unread}"
            )
