"""Shared helpers for the check implementations.

Severity always comes from the standard definition; implementations decide
only pass/fail/skip and count violations in the definition's violation_unit.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from enum import StrEnum
from importlib import resources
from typing import Final
from urllib.parse import urlparse

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    ValidationError,
    field_validator,
)

from ....core.json_types import JsonObject
from ..constants import (
    FIELD_KEY_METHODS,
    FIELD_MEMBERS,
    FIELD_METHODS,
    FIELD_NAME,
    FILE_LIFECYCLE,
    QUALIFIED_NAME_SEPARATOR,
)
from ..context import METADATA_SCHEMAS, WheelContext
from ..findings import CheckOutcome, Violation
from ..models import CheckDefinition

# Deliberate re-export: ten sibling modules import these from here, and
# this module crossed the ~700-line cap. The `X as X` form is what
# tells ruff the import is the point — a plain import of a name the
# module body never uses is stripped as dead, which is the right
# default and the wrong answer here.
from ._index_documents import CYCLONEDX_FORMAT_MARKER as CYCLONEDX_FORMAT_MARKER
from ._index_documents import LINE_WILDCARDS as LINE_WILDCARDS
from ._index_documents import OPENVEX_CONTEXT_MARKER as OPENVEX_CONTEXT_MARKER
from ._index_documents import STATEMENTS_FIELD as STATEMENTS_FIELD
from ._index_documents import VERSIONS_FIELD as VERSIONS_FIELD
from ._index_documents import MigrationVersions as MigrationVersions
from ._index_documents import PackageVersion as PackageVersion
from ._index_documents import PublishedVersions as PublishedVersions
from ._index_documents import SimpleIndexResponse as SimpleIndexResponse
from ._index_documents import VexDocument as VexDocument

CheckImpl = Callable[[WheelContext, CheckDefinition], CheckOutcome]

_SCHEMAS_PACKAGE: Final[str] = "miri_py.schemas"


def _load_metadata_schema(schema_filename: str) -> JsonObject:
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


def _unprovisioned(
    definition: CheckDefinition, context: WheelContext, problems: list[str]
) -> CheckOutcome | None:
    """Forfeit where the only failure is a dependency we never installed.

    An execution check that cannot import a module the wheel DECLARES
    has not found a defect in the wheel; it has run out of environment.
    Reporting it as a MUST failure blocks a conforming release, which
    is what miri-py #42 was filed about.

    The forfeit carries a blocker, because this is an
    implementation-coverage gap and not a property of the artifact: no
    miri flag recovers it, and the report has to say whose gap it is.

    The blocker also names the way out, because a producer gating a
    release on `--execute` read "we did not install your dependencies",
    correctly concluded nothing they passed would help, and worked out
    the `uvx --with` form themselves. A message that states a blocker
    and withholds its remedy is the defect miri-py #49 was about, in a
    different channel.

    The example names `<miri wheel>` rather than a distribution name.
    The first version passed the distribution name as the `--from`
    source, and that name is not on PyPI and is unregistered, so the
    remedy both failed as written and pointed anyone who ran it at
    whatever a stranger might register under it. A remedy that does not
    work is worse than a withheld one, and this one was worse than
    that. `tests/unit/test_install_hints.py` is the guard; it rejects
    this whole file if the name comes back as an install source, which
    is why the sentence above spells none.

    Args:
        definition: The check being evaluated.
        context: The wheel under analysis.
        problems: The failures the probe reported.

    Returns:
        A skipped outcome when EVERY problem names a declared
        dependency, else None. Every problem, because a wheel can be
        both unprovisionable here and genuinely broken, and the second
        is still worth reporting.
    """
    from ._example_deps import absent_declared_dependency

    if not problems:
        return None
    missing = [absent_declared_dependency(context, problem) for problem in problems]
    if not all(missing):
        return None
    names = ", ".join(sorted({name for name in missing if name}))
    return CheckOutcome.unimplemented(
        definition,
        blocker=(
            f"this linter executes the wheel in a child of its own "
            f"interpreter and does not install the wheel's Requires-Dist "
            f"first, so {names} was absent; the check asks for a clean "
            f"environment holding the wheel and its declared dependencies. "
            f"Provide one and the check assesses: run miri from an "
            f"environment that also holds the wheel, for example "
            f"`uvx --python 3.13 --from <miri wheel> --with <wheel> "
            f"miri score <wheel> --execute --yes`"
        ),
    )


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
    unprovisioned = _unprovisioned(definition, context, problems)
    if unprovisioned is not None:
        return unprovisioned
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
    schema_filename: str | None = None,
) -> CheckOutcome:
    """Present-and-valid for one agent-metadata document.

    Since Stage B2 this is a thin wrapper over the framework's
    `document.schema_valid` operator — one implementation, engine-side,
    reached here by the remaining native callers that compute their
    schema from METADATA_SCHEMAS.

    Args:
        context: The wheel under analysis.
        definition: The check being evaluated.
        basename: The document basename to look up and validate.
        required: Whether absence is a failure (vs a pass).
        schema_filename: The vendored schema to validate against;
            METADATA_SCHEMAS names it when None.

    Returns:
        The outcome, with one violation per schema error when invalid.
    """
    from miri_framework.config import current
    from miri_framework.operators.document import schema_valid

    schema_name = schema_filename or METADATA_SCHEMAS[basename]
    return schema_valid(
        context,
        definition,
        document_name=basename,
        schema_path=current().schemas_dir / schema_name,
        required=required,
    )


class UrlScheme(StrEnum):
    """The URL schemes these checks recognise.

    `("http", "https")` was written out twice in this module and
    `!= "https"` a third time in `network.py`, so the vocabulary lived
    in three places and agreed only by inspection. The two questions
    they ask are different and both belong here: whether a URL is
    *well-formed enough to be reachable*, and whether it is *safe to
    fetch* — a security policy URL must be https, an advisory source
    need only be a URL.
    """

    HTTP = "http"
    HTTPS = "https"

    @classmethod
    def reachable(cls) -> frozenset[str]:
        """The schemes a well-formed, fetchable URL may use.

        Returns:
            Both schemes: reachability is about being addressable, not
            about transport security.
        """
        return frozenset({str(cls.HTTP), str(cls.HTTPS)})

    @classmethod
    def is_reachable(cls, scheme: str) -> bool:
        """Whether a parsed scheme is one this linter can follow.

        Args:
            scheme: The scheme `urlparse` returned.

        Returns:
            True for http and https.
        """
        return scheme in cls.reachable()


def _is_wellformed_url(value: str) -> bool:
    """Whether a string is a well-formed http(s) URL.

    Args:
        value: The candidate URL.

    Returns:
        True for http/https URLs with a host ("reachable-by-construction"
        per the lifecycle spec — never probed live).
    """
    parsed = urlparse(value)
    return UrlScheme.is_reachable(parsed.scheme) and bool(parsed.netloc)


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
    """One entry of `advisory_sources`, as a reader sees it.

    Deliberately looser than
    `core.generation.lifecycle.AdvisorySource`, which the builder uses:
    `type` is a free string here so a check can *report* a type outside
    the schema's enum, which a model that enforced the enum would refuse
    to load at all.

    `path` used to be declared beside `url`, and `location()` fell back
    to it. No schema-valid document can carry it — `lifecycle-v1.json`
    sets `additionalProperties: false` on this block and lists only
    `type`, `ecosystem`, `url` and `authoritative`, with `url`
    required. The field came from reading MIRI-PY-018's phrase "a
    well-formed URL or path" as two fields, when it describes what the
    single `url` may contain: for `osv-local`, a local path.

    Worse than dead: a malformed entry carrying `path` and no `url` used
    to satisfy the "no url or path" test through the fallback, so the
    one entry the check should have flagged looked located.

    Attributes:
        type: Which kind of source this is, as written.
        url: Where it lives. For `osv-local`, a local path.
    """

    model_config = ConfigDict(frozen=True, extra="allow")

    type: str = ""
    url: str = ""

    def location(self) -> str:
        """Where this source says it is.

        Returns:
            The url, which for `osv-local` carries a path, or an empty
            string when the entry names nowhere.
        """
        return self.url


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


# An archive member path, and the key MIRI-PY-038 tests for.
PATH_SEPARATOR: Final[str] = "/"
PLACEHOLDERS_FIELD: Final[str] = "placeholders"


class TemplateEntry(BaseModel):
    """One entry of a publisher's templates-index.json.

    Attributes:
        file: The template file this entry indexes, as declared.
        placeholders: What the template asks the caller to fill in.
            Left optional so that "declared but empty" and "not declared
            at all" stay distinguishable — MIRI-PY-038 fires on the
            second, and reading the key with a default would have
            collapsed them.
    """

    model_config = ConfigDict(frozen=True, extra="allow")

    file: str = ""
    placeholders: JsonValue = Field(default=None)

    def basename(self) -> str:
        """The file this entry names, without its directories.

        Returns:
            The basename, or "" when the entry names no file.
        """
        return self.file.rsplit(PATH_SEPARATOR, 1)[-1]

    def declares_placeholders(self) -> bool:
        """Whether the entry documents its placeholders at all.

        Returns:
            True when the key is present, whatever it carries.
        """
        return PLACEHOLDERS_FIELD in self.model_fields_set


class TemplatesIndex(BaseModel):
    """A publisher's templates-index.json, as MIRI-PY-038 reads it.

    Attributes:
        templates: The indexed template entries.
    """

    model_config = ConfigDict(frozen=True, extra="allow")

    templates: tuple[TemplateEntry, ...] = ()

    @field_validator("templates", mode="before")
    @classmethod
    def _drop_entries_that_are_not_objects(cls, value: JsonValue) -> JsonValue:
        """Skip a malformed entry rather than discard the whole index.

        The loop this replaces did `if not isinstance(entry, dict):
        continue`, so one junk element cost that element and nothing
        else. Validating the tuple strictly would have failed the whole
        document and stopped checking every valid entry beside it — a
        malformed entry silently turning a check off is the shape this
        cleanup exists to remove, not to introduce.

        Args:
            value: The raw `templates` value.

        Returns:
            Only the entries that are objects, or the value untouched
            when it is not a list at all.
        """
        if not isinstance(value, list):
            return value
        return [entry for entry in value if isinstance(entry, dict)]

    @classmethod
    def of(cls, document: JsonValue) -> TemplatesIndex:
        """One parsed index, or an empty one.

        Args:
            document: The parsed document, of whatever shape it is.

        Returns:
            The index. A document that is not the shape claimed indexes
            nothing, which is what the `isinstance` guards around the
            two string keys this replaces decided one key at a time.
        """
        try:
            return cls.model_validate(document)
        except ValidationError:
            return cls()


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
    if UrlScheme.is_reachable(parsed.scheme) and parsed.netloc:
        return f"{parsed.scheme}://{parsed.netloc}"
    return DEFAULT_REGISTRY_BASE


def qualified_api_names(api_index: JsonObject) -> set[str]:
    """Every public name in an api_index, methods and members included.

    `api_index` nests methods under their class, so reading only the top
    level means a release can delete `Client.from_env` and have both
    previous-release checks report `condition_not_applicable`. The
    standard's own example for MIRI-PY-043 is a method removal, so the
    top-level reading cannot have been what it meant.

    THREE nestings, because all three are live. `key_methods` is what
    the schema has always called it; `methods` is what this generator
    emitted until 0.8.0 and what documents in the field still carry;
    `members` is 0.8.0's module entry, which holds a whole module's
    public names and can lose one the same way a class can.

    Reading one of them is not a smaller version of reading three. When
    this read `methods` alone and the generator moved to `key_methods`,
    every method vanished from the surface at once, and the only visible
    symptom was a removal going unreported — the same silence the
    function exists to break.

    Args:
        api_index: The `api_index` object from an sdk-manifest.

    Returns:
        Top-level names, plus a qualified name for each nested one.
    """

    def descend(prefix: str, entry: JsonObject, names: set[str]) -> None:
        """Add every name hanging off one entry.

        Args:
            prefix: The qualified name reaching this entry.
            entry: The entry itself.
            names: The set to add to.
        """
        for field in (FIELD_KEY_METHODS, FIELD_METHODS, FIELD_MEMBERS):
            nested = entry.get(field)
            if isinstance(nested, dict):
                for child_name, child in nested.items():
                    qualified = f"{prefix}{QUALIFIED_NAME_SEPARATOR}{child_name}"
                    names.add(qualified)
                    if isinstance(child, dict):
                        descend(qualified, child, names)
            elif isinstance(nested, list):
                # Some generators emit a list of objects carrying `name`.
                names.update(
                    f"{prefix}{QUALIFIED_NAME_SEPARATOR}{item[FIELD_NAME]}"
                    for item in nested
                    if isinstance(item, dict) and isinstance(item.get(FIELD_NAME), str)
                )

    names: set[str] = set()
    for name, entry in api_index.items():
        names.add(name)
        if isinstance(entry, dict):
            descend(name, entry, names)
    return names
