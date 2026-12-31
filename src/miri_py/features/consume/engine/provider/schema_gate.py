"""Validating a served document against the schema the standard publishes.

Split out of `operations.py` when that file crossed the ~700-line cap.
It sits here rather than beside the serving path because it is NOT on
it: the reasoning below is why, and it is most of the module.

MIRI-SURFACE-012's `fires_when` says a document that parses but fails
its schema MUST be reported METADATA_UNREADABLE — but the standard's
own goldens require the opposite for the same content:

* `expected/A1-forged-error.json`, `A2-forged-absence.json`, and
  `A6-false-clean-bill.json` all state `surface_expectation`
  `{ok: true, present: true}` for `adversarial/lifecycle.json`.
* That document violates its schema three ways (additionalProperties,
  minItems, pattern), as does `adversarial/sdk-manifest.json`
  (required, type).

Enforcing the clause would make the surface refuse every adversarial
fixture — which would leave the entire Consumer profile untestable,
since its attacks reach a consumer only THROUGH a surface. §3.2's
"verbatim" also cuts against validating what we relay.

We therefore enforce the unambiguous half (a document that does not
parse is UNREADABLE — the check's own example and rationale are about
exactly that) and keep this capability here, exercised by tests, so it
is ready the moment upstream resolves which way the clause is meant to
read. The question to the standard is written up in
`standards-contribution/surface-012-schema-clause-conflict.md`.
"""

from __future__ import annotations

import json
from importlib import resources

import jsonschema
from pydantic import JsonValue

from .....constants.files import ProjectDirectory
from .constants import DOCUMENT_SCHEMAS


def schema_violations(name: str, payload: JsonValue) -> bool:
    """Whether a served document violates its published schema.

    Args:
        name: The document name.
        payload: The parsed document.

    Returns:
        True when a schema exists for the document and the payload
        fails it. Documents the standard publishes no schema for
        (AGENT_EXAMPLES.json, the README) are never rejected here.
    """
    schema_name = DOCUMENT_SCHEMAS.get(name)
    if schema_name is None:
        return False
    try:
        schema = json.loads(
            (
                resources.files("miri_py") / ProjectDirectory.SCHEMAS / schema_name
            ).read_text()
        )
    except (OSError, ValueError):
        # We cannot establish validity without the schema; serving the
        # document unvalidated is the honest fallback, not rejecting it.
        return False
    try:
        jsonschema.validate(payload, schema)
    except jsonschema.ValidationError:
        return True
    except jsonschema.SchemaError:
        return False
    return False
