"""The one name for a JSON object whose keys are not ours to declare.

A `dict[str, JsonValue]` written out at a call site says only "some
mapping". This says *why* it is a mapping, and there are exactly three
reasons it ever should be:

**serialised output** — what `model_dump()` returns on its way to
`json.dumps`. The class is the model it came from; the dict is that
model already flattened, one step from the wire.

**a foreign document** — something a publisher, a tool, or a protocol
peer wrote. The keys are theirs. Model the slice we read (`extra="allow"`
when unknown fields must pass through), and hold the rest as this.

**a protocol payload** — JSON-RPC `params`, `result` and `arguments`, or
a JSON Schema document. The shape varies per method or per schema, so
there is no single class to write.

Anything else is a class whose fields were written as strings. The keys
are its field names, the string literal is how a typo gets in, and
nothing relates a read to a write — which is the defect class this
codebase has spent a long time removing. Reach for a model first; if you
cannot name the fields, you are probably at one of the three boundaries
above, and this is what to use.

The `raw-json-dict` house rule (`house-rules check`, run by `make audits`
and CI) fails on a raw `dict[str, JsonValue]` outside this module, so the
choice stays visible in review.
"""

from __future__ import annotations

from typing import TypeAlias

from pydantic import JsonValue

#: A JSON object: string keys, JSON values, shape not ours to declare.
JsonObject: TypeAlias = dict[str, JsonValue]

#: A whole parsed JSON document. The same shape as `JsonObject`, named
#: separately because a document is the thing a file holds and an object
#: is any node inside one — a reader of a signature should not have to
#: guess which it has been handed.
JsonDocument: TypeAlias = dict[str, JsonValue]

__all__ = ["JsonDocument", "JsonObject"]
