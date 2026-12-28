"""Shared helpers for the check implementations.

Severity always comes from the standard definition; implementations decide
only pass/fail/skip and count violations in the definition's violation_unit.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from enum import StrEnum
from typing import Final
from urllib.parse import urlparse

from pydantic import Field, JsonValue, StrictStr

from miri_framework.documents import ShippedIdentity
from miri_framework.foreign import Foreign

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
from ._index_documents import MigrationVersions as MigrationVersions
from ._index_documents import PackageVersion as PackageVersion
from ._index_documents import PublishedVersions as PublishedVersions
from ._index_documents import SimpleIndexResponse as SimpleIndexResponse
from ._index_documents import VexDocument as VexDocument

CheckImpl = Callable[[WheelContext, CheckDefinition], CheckOutcome]


def fields_at_any_depth(node: JsonValue) -> Iterator[tuple[str, JsonValue]]:
    """Every field of every object inside a JSON value.

    For a check that looks for a key wherever it sits, in a document too
    free in its shape to model.

    Args:
        node: The value.

    Yields:
        Each field's name and value in the document's order, a field
        before the fields inside it.
    """
    if isinstance(node, dict):
        for name, value in node.items():
            yield name, value
            yield from fields_at_any_depth(value)
    elif isinstance(node, list):
        for item in node:
            yield from fields_at_any_depth(item)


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


# An archive member path, and the key MIRI-PY-038 tests for.
PATH_SEPARATOR: Final[str] = "/"
PLACEHOLDERS_FIELD: Final[str] = "placeholders"


class TemplateEntry(Foreign):
    """One entry of a publisher's templates-index.json.

    Attributes:
        file: The template file this entry indexes, as declared.
        placeholders: What the template asks the caller to fill in.
            Left optional so that "declared but empty" and "not declared
            at all" stay distinguishable — MIRI-PY-038 fires on the
            second, and reading the key with a default would have
            collapsed them.
    """

    file: StrictStr = ""
    placeholders: JsonValue = None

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
        return self.gave(PLACEHOLDERS_FIELD)


class TemplatesById(Foreign):
    """A templates index in the standard's own form (§4.4).

    Attributes:
        templates: The indexed template entries, by template id. One that
            isn't an object is left out, and costs the entries beside it
            nothing.
    """

    templates: dict[str, TemplateEntry] = Field(default_factory=dict)


class TemplatesIndex(Foreign):
    """A publisher's templates-index.json, as MIRI-PY-038 reads it.

    Attributes:
        templates: The indexed template entries. One that isn't an object
            is left out, and costs the entries beside it nothing.
    """

    templates: tuple[TemplateEntry, ...] = ()

    @classmethod
    def of(cls, document: JsonValue) -> TemplatesIndex:
        """One parsed index, or an empty one.

        Args:
            document: The parsed document, of whatever shape it is.

        Returns:
            The index, from either form: templates by id, as the
            standard writes them, or a list. A document that is not the
            shape claimed indexes nothing. An entry whose `file` isn't a
            string names no file, and costs the entries beside it nothing.
        """
        by_id = TemplatesById.read(document)
        if by_id is not None and by_id.templates:
            return cls(templates=tuple(by_id.templates.values()))
        return cls.read(document) or cls()


DISTRIBUTION_PRIVATE: Final[str] = "private"
DEFAULT_REGISTRY_BASE: Final[str] = "https://pypi.org"


def _declared_identity(context: WheelContext) -> ShippedIdentity:
    """The lifecycle.json identity block, or an empty dict.

    Args:
        context: The wheel under analysis.

    Returns:
        The identity object ({} when lifecycle.json or the block is absent).
    """
    document = context.shipped.lifecycle
    return document.identity if document else ShippedIdentity()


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
