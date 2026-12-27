"""The models each producer tool's `outputSchema` comes from (C2).

A tool's success document is its payload in the success envelope, a
plan's dry run with its token, or a document the standard publishes a
schema for. These hold the models to the envelope and the standard's
files they stand for.
"""

from __future__ import annotations

import json
from typing import get_args

import pytest
from jsonschema.validators import validator_for
from pydantic import BaseModel

from miri_framework.cli.output import SCHEMA_VERSION
from miri_framework.engine.families import standard_schema
from miri_py.app.mcp import TOOLS, ToolSpec
from miri_py.app.mcp.describe import server_document
from miri_py.app.mcp.outputs import (
    DESCRIBE_SCHEMA,
    LINT_REPORT_SCHEMA,
    LOCAL_REF,
    EnvelopeVersion,
    enveloped,
    planned,
    published_schema,
)
from miri_py.core.mcp.confirm import Confirmation

pytest.importorskip("mcp")

from tests.support.mcp_client import recorded_score_report  # noqa: E402

pytestmark = pytest.mark.unit


class _Payload(BaseModel):
    """A stand-in payload.

    Attributes:
        count: A field of the payload's own.
    """

    count: int


def test_the_envelope_version_is_the_one_printed() -> None:
    """The literal in the type is the envelope's `schema_version`."""
    assert get_args(EnvelopeVersion) == (SCHEMA_VERSION,)


def test_an_enveloped_payload_needs_the_stamp_and_its_fields() -> None:
    """`schema_version`, `ok: true` and the payload's own fields are required."""
    schema = enveloped(_Payload).model_json_schema()

    assert set(schema["required"]) == {"schema_version", "ok", "count"}
    assert schema["properties"]["ok"]["const"] is True


def test_a_plan_adds_its_token() -> None:
    """A plan document carries the token, when it lapses and what the run reads."""
    fields = set(planned(_Payload).model_fields)

    assert set(Confirmation.model_fields) <= fields
    assert "count" in fields


def test_a_model_is_made_once() -> None:
    """The same payload gives the same model, so a schema is built once."""
    assert enveloped(_Payload) is enveloped(_Payload)


@pytest.mark.parametrize("name", [LINT_REPORT_SCHEMA, DESCRIBE_SCHEMA])
def test_a_published_schema_holds_no_local_reference(name: str) -> None:
    """Each `$ref` names the file's own `$id`, and the cached file is untouched.

    Args:
        name: The standard's schema file.
    """
    original = json.dumps(standard_schema(name))

    anchored = json.dumps(published_schema(name))

    assert LOCAL_REF not in anchored
    assert anchored.count('"$ref": "') == original.count('"$ref": "')
    assert json.dumps(standard_schema(name)) == original


def test_the_anchored_files_judge_as_the_originals() -> None:
    """A real report and describe document pass both forms; a broken one fails both."""
    cases = (
        (LINT_REPORT_SCHEMA, recorded_score_report()),
        (DESCRIBE_SCHEMA, server_document(TOOLS)),
    )
    for name, document in cases:
        broken = {**document, "schema_version": 7}
        for schema in (standard_schema(name), published_schema(name)):
            validator = validator_for(schema)(schema)
            assert list(validator.iter_errors(document)) == []
            assert list(validator.iter_errors(broken)) != []


@pytest.mark.parametrize("spec", TOOLS, ids=lambda spec: spec.name)
def test_every_row_has_an_output_model(spec: ToolSpec) -> None:
    """A row the table could not give an output schema fails at import.

    Args:
        spec: The tool's row.
    """
    assert issubclass(spec.output_model(), BaseModel)
