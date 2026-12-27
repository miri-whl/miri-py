"""What each producer tool's success document looks like, as a model (C2, D12).

The server publishes each tool's `outputSchema` from the model here, and
the SDK checks each successful result against the same model, so a
document that drifts from its schema fails where it is made. Nothing here
imports the MCP SDK.

Most tools answer with a service's `--json` payload model, which the
server prints in the success envelope: `schema_version`, `ok: true`, then
the payload's fields (`build_success_envelope`). A plan tool adds its
confirm token and the files the run reads (`Confirmation`). Two tools
answer with a document the standard publishes a schema for: `score`
returns the lint-report-v1 document, and `miri_describe` the describe-v2
one. Their schema is the standard's own file, read from the installed
checks package, as the conformance rules read it. Each local `$ref` in it
is written against the file's own `$id`, which names the same place:
pydantic, which turns the model into the published schema, refuses a
local reference it did not make itself, and leaves an absolute one alone.

A failure is not described here. It comes back with `isError` set, and
the protocol checks a structured result against the schema only when the
call succeeded.
"""

from __future__ import annotations

import json
from functools import cache
from typing import ClassVar, Final, Literal, TypeAlias

from pydantic import BaseModel, ConfigDict, Field, GetJsonSchemaHandler, create_model
from pydantic.json_schema import JsonSchemaValue
from pydantic_core import core_schema

from miri_framework.engine.families import standard_schema
from miri_framework.json_types import JsonObject

from ...core.mcp.confirm import Confirmation

__all__ = [
    "PublishedDescribe",
    "PublishedLintReport",
    "PublishedDocument",
    "enveloped",
    "planned",
]

#: The envelope's `schema_version`: `miri_framework.cli.output.SCHEMA_VERSION`,
#: which a test holds this to. A type needs the literal itself.
EnvelopeVersion: TypeAlias = Literal["1"]
#: What a success document's model is named: the names of the models it
#: joins, then this.
DOCUMENT_SUFFIX: Final[str] = "Document"
#: The standard's schema files the two published documents follow.
LINT_REPORT_SCHEMA: Final[str] = "lint-report-v1.json"
DESCRIBE_SCHEMA: Final[str] = "describe-v2.json"
#: The key a schema names its own URI with.
SCHEMA_ID: Final[str] = "$id"
#: How a reference inside the same file starts, as `json.dumps` writes it.
LOCAL_REF_PREFIX: Final[str] = "#"
LOCAL_REF: Final[str] = '"$ref": "' + LOCAL_REF_PREFIX


class SuccessStamp(BaseModel):
    """The two fields the success envelope puts before every payload.

    Attributes:
        schema_version: The envelope's version.
        ok: Always true: a failure is a different document.
    """

    model_config = ConfigDict(frozen=True)

    schema_version: EnvelopeVersion
    ok: Literal[True]


@cache
def enveloped(payload: type[BaseModel], *beside: type[BaseModel]) -> type[BaseModel]:
    """The document a payload model is printed as with `--json`.

    Args:
        payload: The command's payload model.
        beside: Models whose fields the tool adds next to the payload's,
            such as a plan's token.

    Returns:
        A model with the envelope's fields, the payload's, and those of
        each model beside it. Made once per combination.
    """
    names = "".join(model.__name__ for model in (payload, *beside))
    return create_model(
        f"{names}{DOCUMENT_SUFFIX}",
        __base__=(SuccessStamp, payload, *beside),
        __module__=__name__,
    )


def planned(payload: type[BaseModel]) -> type[BaseModel]:
    """A plan tool's document: its command's dry run, with the token beside it.

    Args:
        payload: The dry run's payload model.

    Returns:
        The enveloped payload, with `confirm`, `confirm_expires_utc` and
        `reads`.
    """
    return enveloped(payload, Confirmation)


class _SchemaIdentity(BaseModel):
    """The one field of a schema file the anchoring reads.

    Attributes:
        id: The file's `$id`, its base URI; every published schema has one.
    """

    model_config = ConfigDict(frozen=True)

    id: str = Field(alias=SCHEMA_ID)


def published_schema(name: str) -> JsonObject:
    """One of the standard's schemas, as a tool's `outputSchema` carries it.

    The file is written back out as JSON, each local reference spelled
    against the base URI: `"$ref": "#/definitions/x"` becomes
    `"$ref": "<$id>#/definitions/x"`, which names the same place.

    Args:
        name: The schema's file name in the standard's checks package.

    Returns:
        A fresh copy of the file, its local references anchored to its
        `$id`.
    """
    schema = standard_schema(name)
    base = _SchemaIdentity.model_validate(schema).id
    text = json.dumps(schema).replace(
        LOCAL_REF, LOCAL_REF.replace(LOCAL_REF_PREFIX, base + LOCAL_REF_PREFIX)
    )
    anchored: JsonObject = json.loads(text)
    return anchored


class PublishedDocument(BaseModel):
    """A document whose schema the standard publishes, as a file.

    The model takes any object, since the document is not built from it;
    what it adds is its schema: the standard's file, references anchored.

    Attributes:
        SCHEMA: The file's name in the standard's checks package.
    """

    model_config = ConfigDict(frozen=True, extra="allow")

    SCHEMA: ClassVar[str]

    @classmethod
    def __get_pydantic_json_schema__(
        cls, core: core_schema.CoreSchema, handler: GetJsonSchemaHandler
    ) -> JsonSchemaValue:
        """The standard's schema for the document, in place of a derived one.

        Args:
            core: The model's core schema, unused.
            handler: Pydantic's schema handler, unused.

        Returns:
            The standard's schema, anchored, and copied, so no caller can
            change the cached one.
        """
        del core, handler
        return published_schema(cls.SCHEMA)


class PublishedLintReport(PublishedDocument):
    """What `score` returns: the lint-report-v1 document itself."""

    SCHEMA = LINT_REPORT_SCHEMA


class PublishedDescribe(PublishedDocument):
    """What `miri_describe` returns: the server's describe-v2 document."""

    SCHEMA = DESCRIBE_SCHEMA
