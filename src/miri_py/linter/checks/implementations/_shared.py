"""Shared helpers for the check implementations.

Severity always comes from the standard definition; implementations decide
only pass/fail/skip and count violations in the definition's violation_unit.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from importlib import resources
from typing import Final
from urllib.parse import urlparse

import jsonschema
from pydantic import BaseModel, ConfigDict, Field, JsonValue, ValidationError

from ..constants import FILE_LIFECYCLE
from ..context import METADATA_SCHEMAS, WheelContext
from ..findings import CheckOutcome, Violation
from ..models import CheckDefinition

CheckImpl = Callable[[WheelContext, CheckDefinition], CheckOutcome]

_SCHEMAS_PACKAGE: Final[str] = "miri_py.schemas"


def _load_metadata_schema(schema_filename: str) -> dict[str, JsonValue]:
    """Load one vendored agent-metadata JSON Schema.

    Args:
        schema_filename: Schema file name in the miri_py.schemas package.

    Returns:
        The parsed schema document.
    """
    schema_text = (resources.files(_SCHEMAS_PACKAGE) / schema_filename).read_text()
    document: JsonValue = json.loads(schema_text)
    if not isinstance(document, dict):
        raise ValueError(f"{schema_filename} does not contain a JSON object")
    return document


def _single_violation(
    definition: CheckDefinition, context: WheelContext, problems: list[str]
) -> CheckOutcome:
    """Fail with ONE violation for per-artifact violation units.

    Args:
        definition: The failing check.
        context: The wheel under analysis (used for the location).
        problems: Individual findings, joined into the single violation.

    Returns:
        A failed outcome with exactly one violation.
    """
    return CheckOutcome.failed(
        definition,
        [
            Violation.for_check(
                definition, "; ".join(problems), location=context.wheel_path.name
            )
        ],
    )


def _schema_check(
    context: WheelContext,
    definition: CheckDefinition,
    basename: str,
    required: bool,
) -> CheckOutcome:
    """Shared present-and-valid logic for the agent-metadata documents.

    Args:
        context: The wheel under analysis.
        definition: The check being evaluated.
        basename: The document basename to look up and validate.
        required: Whether absence is a failure (vs a pass).

    Returns:
        The outcome, with one violation per schema error when invalid.
    """
    document, parse_error = context.agent_metadata_json(basename)
    if parse_error is not None:
        return CheckOutcome.failed(
            definition,
            [Violation.for_check(definition, parse_error, location=basename)],
        )
    if document is None:
        if required:
            return CheckOutcome.failed(
                definition,
                [
                    Violation.for_check(
                        definition, f"{basename} missing", location=basename
                    )
                ],
            )
        return CheckOutcome.passed(definition)
    schema = _load_metadata_schema(METADATA_SCHEMAS[basename])
    validator = jsonschema.Draft7Validator(schema)
    violations = [
        Violation.for_check(
            definition,
            error.message,
            location=f"{basename}:{'/'.join(str(part) for part in error.absolute_path)}",
        )
        for error in validator.iter_errors(document)
    ]
    if violations:
        return CheckOutcome.failed(definition, violations)
    return CheckOutcome.passed(definition)


def _is_wellformed_url(value: str) -> bool:
    """Whether a string is a well-formed http(s) URL.

    Args:
        value: The candidate URL.

    Returns:
        True for http/https URLs with a host ("reachable-by-construction"
        per the lifecycle spec — never probed live).
    """
    parsed = urlparse(value)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


class LifecycleIdentity(BaseModel):
    """The `identity` block of lifecycle.json.

    Attributes:
        purl: The package URL the wheel claims.
        distribution: `private` or the public default.
        registry: Where the wheel says it is published.
    """

    model_config = ConfigDict(frozen=True, extra="allow")

    purl: str = ""
    distribution: str = ""
    registry: str = ""


class AdvisorySource(BaseModel):
    """One entry of `advisory_sources`.

    Attributes:
        type: Which kind of source this is.
        url: Where it lives, for a hosted source.
        path: Where it lives, for a bundled one.
    """

    model_config = ConfigDict(frozen=True, extra="allow")

    type: str = ""
    url: str = ""
    path: str = ""

    def location(self) -> str:
        """Wherever this source is, by whichever field carries it.

        Returns:
            The url, else the path, else an empty string — which is what
            `source.get("url") or source.get("path") or ""` said.
        """
        return self.url or self.path


class UpdateCheck(BaseModel):
    """The `update_check` block.

    Attributes:
        type: How updates are checked for.
        url: The endpoint, when the type needs one.
    """

    model_config = ConfigDict(frozen=True, extra="allow")

    type: str = ""
    url: str = ""


class SupportBlock(BaseModel):
    """The `support` block.

    Attributes:
        status: Where in its life the package is.
        replacement: What supersedes it, for the statuses that need one.
        security_policy: Where the security policy is published.
    """

    model_config = ConfigDict(frozen=True, extra="allow")

    status: str = ""
    replacement: str = ""
    security_policy: str = ""


class LifecycleDocument(BaseModel):
    """agent-metadata/lifecycle.json, as the checks read it.

    Every block here was reached through `.get(name, {}).get(field, "")`
    chains — `document.get("identity", {}).get(FIELD_PURL, "")` and eight
    more like it across four check modules. The document's shape is
    fixed by the standard's own schema, so none of those reads needed to
    be untyped.

    `extra="allow"` throughout: the checks read a slice, and a document
    carrying more than the slice is not thereby invalid.

    Attributes:
        identity: What the wheel claims to be.
        advisory_sources: Where security advisories are published.
        update_check: How a consumer learns about new releases.
        support: The package's lifecycle status.
        vex: Where the VEX document is published, when one is.
    """

    model_config = ConfigDict(frozen=True, extra="allow")

    identity: LifecycleIdentity = Field(default_factory=LifecycleIdentity)
    advisory_sources: tuple[AdvisorySource, ...] = ()
    update_check: UpdateCheck = Field(default_factory=UpdateCheck)
    support: SupportBlock = Field(default_factory=SupportBlock)
    vex: str = ""


def _lifecycle_document(context: WheelContext) -> LifecycleDocument | None:
    """The parsed lifecycle.json document, when present and parseable.

    Args:
        context: The wheel under analysis.

    Returns:
        The parsed document, or None when absent or malformed.
    """
    document, _error = context.agent_metadata_json(FILE_LIFECYCLE)
    if not isinstance(document, dict):
        return None
    try:
        return LifecycleDocument.model_validate(document)
    except ValidationError:
        # A document whose blocks are the wrong shape is as unusable as
        # one that would not parse, and the callers already handle None.
        return None


DISTRIBUTION_PRIVATE: Final[str] = "private"
DEFAULT_REGISTRY_BASE: Final[str] = "https://pypi.org"


def _declared_identity(context: WheelContext) -> LifecycleIdentity:
    """The lifecycle.json identity block, or an empty dict.

    Args:
        context: The wheel under analysis.

    Returns:
        The identity object ({} when lifecycle.json or the block is absent).
    """
    document = _lifecycle_document(context)
    return document.identity if document else LifecycleIdentity()


def _declared_registry_base(context: WheelContext) -> str:
    """Base URL of the registry the wheel declares itself published to.

    Network checks must consult `identity.registry` rather than assuming
    pypi.org; when no registry is declared the public default applies.

    Args:
        context: The wheel under analysis.

    Returns:
        scheme://host of the declared registry, or the PyPI default.
    """
    registry = _declared_identity(context).registry
    parsed = urlparse(registry)
    if parsed.scheme in ("http", "https") and parsed.netloc:
        return f"{parsed.scheme}://{parsed.netloc}"
    return DEFAULT_REGISTRY_BASE
