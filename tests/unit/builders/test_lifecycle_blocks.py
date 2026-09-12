"""The lifecycle document's blocks are declared, and deliberately twice.

`LifecycleDraft` carried `advisory_sources`, `update_check` and
`support` as bare documents, justified as caller-supplied with the
vendored schema as their authority. That schema is vendored *here*, so
the shape was known and declared nowhere — and neither `SupportBlock`
modelled `supported_versions` or `eol_date`, which the schema defines,
so a caller could reach them only by passing a raw dict past the model.

There are two families on purpose, and the difference is load-bearing:

  writer  `core.generation.lifecycle` — enforces the vocabularies, so a
          document this package generates is schema-valid or the build
          fails.
  reader  `linter.checks.implementations._shared` — tolerates them, so
          `MIRI-PY-033` can *report* a status outside the enum. A reader
          that enforced it would raise while loading and the check could
          never run.

That is why they are not merged. This pins it, because the next person
to notice the duplication will otherwise merge them and break the check.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from miri_py.core.generation.lifecycle import (
    AdvisorySource as WriterSource,
)
from miri_py.core.generation.lifecycle import (
    AdvisorySourceKind,
    SupportBlock,
    SupportStatus,
    UpdateCheckType,
)
from miri_py.linter.checks.constants import AdvisorySourceType
from miri_py.linter.checks.implementations._shared import (
    AdvisorySource as ReaderSource,
)
from miri_py.linter.checks.implementations._shared import (
    SupportBlock as ReaderSupport,
)

pytestmark = pytest.mark.unit


@pytest.fixture(scope="module")
def schema() -> dict[str, object]:
    """The vendored lifecycle schema."""
    path = Path(__file__).resolve().parents[3] / "src/miri_py/schemas/lifecycle-v1.json"
    return json.loads(path.read_text())


def _block(schema: dict[str, object], name: str) -> dict[str, object]:
    """One top-level block's definition."""
    properties = schema["properties"]
    assert isinstance(properties, dict)
    spec = properties[name]
    assert isinstance(spec, dict)
    return spec


class TestTheWriterMatchesTheSchema:
    """What the builder declares is what the schema defines."""

    def test_support_declares_every_schema_field(
        self, schema: dict[str, object]
    ) -> None:
        """`supported_versions` and `eol_date` were modelled nowhere."""
        declared = set(SupportBlock.model_fields)
        defined = set(_block(schema, "support").get("properties", {}))
        assert not (defined - declared), (
            f"the schema defines {sorted(defined - declared)} and no model "
            "carries them, so a caller can only reach them past the model"
        )

    def test_advisory_source_declares_no_field_the_schema_forbids(
        self, schema: dict[str, object]
    ) -> None:
        """`additionalProperties: false`, so an extra field is unreachable.

        `path` sat here, and `location()` fell back to it.
        """
        item = _block(schema, "advisory_sources")["items"]
        assert isinstance(item, dict)
        defined = set(item.get("properties", {}))
        assert item.get("additionalProperties") is False
        assert set(WriterSource.model_fields) <= defined

    def test_the_reader_declares_no_field_the_schema_forbids(
        self, schema: dict[str, object]
    ) -> None:
        """The same, for the model the checks read with."""
        item = _block(schema, "advisory_sources")["items"]
        assert isinstance(item, dict)
        assert set(ReaderSource.model_fields) <= set(item.get("properties", {}))

    @pytest.mark.parametrize("kind", list(AdvisorySourceKind))
    def test_the_two_advisory_vocabularies_agree(
        self, kind: AdvisorySourceKind
    ) -> None:
        """The writer's kinds and the checks' types are one vocabulary."""
        assert AdvisorySourceType.of(kind.value) is not None

    def test_update_check_types_match_the_schema_enum(
        self, schema: dict[str, object]
    ) -> None:
        """The enum was spelled three times before this."""
        properties = _block(schema, "update_check").get("properties", {})
        assert isinstance(properties, dict)
        assert {t.value for t in UpdateCheckType} == set(properties["type"]["enum"])


class TestTheReaderStaysLooseOnPurpose:
    """The reader must load what the writer would refuse."""

    def test_the_writer_refuses_a_status_outside_the_enum(self) -> None:
        """Which is what makes generated documents valid."""
        with pytest.raises(ValidationError):
            SupportBlock.model_validate({"status": "abandoned"})

    def test_the_reader_loads_it_so_a_check_can_report_it(self) -> None:
        """MIRI-PY-033's whole job is naming this status.

        Swap in the writer's model here and the check stops working:
        loading raises before it can look.
        """
        block = ReaderSupport.model_validate({"status": "abandoned"})
        assert block.status == "abandoned"
        assert block.status not in {s.value for s in SupportStatus}

    def test_a_source_naming_nowhere_reports_no_location(self) -> None:
        """The fallback to `path` made a malformed entry look located.

        An entry with no `url` is exactly what MIRI-PY-021 flags, and
        a second field to fall back on hid the one case it looks for.
        """
        assert ReaderSource.model_validate({"type": "osv-local"}).location() == ""
        assert (
            ReaderSource.model_validate(
                {"type": "osv-local", "path": "./advisories.json"}
            ).location()
            == ""
        )
