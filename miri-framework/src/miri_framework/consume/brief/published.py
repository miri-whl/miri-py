"""The publisher-authored documents, as models rather than dict probes.

`readers.py` marks the boundary: above it everything is typed, below it
nothing is trusted. That property is kept — this file is still the
untrusted side — but the shape of each document is now declared instead
of being probed field by field with `.get` and a coercion at every site.

Two things every model here needs, and both are stated once on the base
rather than at each read:

`extra="allow"` — a publisher may declare more than the consumer reads,
and a document carrying an unknown key is not thereby invalid.

Null is absent. JSON distinguishes a missing key from an explicit
`null`, and a reader that runs both through `str()` turns the second
into the literal "None" and shows it to a user as though the package had
said it. The base drops null values
before validation, so the field's own default applies instead.

Nothing here raises. A publisher document that is the wrong shape yields
a model of defaults, because a malformed document means the package said
nothing — not that the consumer should fail.
"""

from __future__ import annotations

from typing import Final, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    StrictStr,
    model_validator,
)

from ...foreign import Foreign
from ...json_types import JsonObject
from ..models import (
    Antipattern,
    LifecycleFacts,
    TestDouble,
    TestPattern,
)
from ..urls import GuardedUrl, guard_all


class PublishedModel(BaseModel):
    """Base for anything a publisher wrote.

    Attributes are declared by the subclasses; this carries only the two
    properties every publisher document needs.
    """

    model_config = ConfigDict(extra="allow", frozen=True)

    @model_validator(mode="before")
    @classmethod
    def _null_is_absent(cls, data: JsonValue) -> JsonValue:
        """Drop explicit nulls so each field's default applies.

        Args:
            data: Whatever the publisher supplied.

        Returns:
            The same mapping without its null values, or the input
            unchanged when it is not a mapping.
        """
        if not isinstance(data, dict):
            return data
        return {key: value for key, value in data.items() if value is not None}

    @classmethod
    def of(cls, value: JsonValue) -> Self:
        """Read one value that should be an object of this shape.

        Takes `JsonValue` and returns `Self`: this is the parse point,
        so the input is whatever a document held and the output is the
        model. It was `Any -> Any`, which said neither — and let a
        caller reach `.support` on the return without the type checker
        having any opinion about whether it existed.

        Args:
            value: Whatever the publisher put there.

        Returns:
            The model, or one of defaults when the value is not an
            object or does not validate. A publisher's malformed block
            means the package said nothing.
        """
        try:
            return cls.model_validate(value)
        except ValueError:
            return cls()


class PublishedSupport(PublishedModel):
    """The `support` block of a lifecycle document.

    Attributes:
        status: Where in its life the package says it is.
        eol_date: When support ends, as the package states it.
        replacement: What supersedes it.
        security_policy: Where its security policy is published.
    """

    status: str = ""
    eol_date: str = ""
    replacement: str = ""
    security_policy: str = ""


class PublishedIdentity(PublishedModel):
    """The `identity` block of a lifecycle document.

    Attributes:
        purl: The purl the document claims for itself.
    """

    purl: str = ""


class PublishedLifecycle(PublishedModel):
    """A lifecycle document, as the consumer reads it.

    Attributes:
        support: What the package says about its own support.
        advisory_sources: Where it publishes advisories. Left as raw
            JSON because the field admits a list, a single object or a
            bare string, and `urls()` flattens all three.
        update_check: Where it publishes update information, same shape.
        identity: What the document claims it IS. Read only to know
            whether a claim was made at all: the envelope's `purl` is
            derived from the installed distribution and the claim is
            never trusted over it (§4.1.1).
    """

    support: PublishedSupport = Field(default_factory=PublishedSupport)
    advisory_sources: JsonValue = None
    update_check: JsonValue = None
    identity: JsonValue = None

    def declares_an_identity(self) -> bool:
        """Whether the document claims a purl of its own.

        A derived `pkg:pypi/name@version` is built from the installed
        distribution alone, and nothing in a wheel says PyPI. A reader
        took it as evidence of publication there, which was the claim
        its publishers had just removed by shipping no lifecycle
        document (reported as C13).

        The surface cannot tell the brief this: §4.1's reserved key
        table is exhaustive and lists no such key, so carrying one
        violated MIRI-SURFACE-003. The brief holds the document
        anyway, so it reads the claim here.

        Returns:
            True when the document declares an `identity.purl`,
            whether or not it agrees with the derived value. Agreement
            and silence are different facts, and `purl_mismatch`
            reports only disagreement.
        """
        return bool(PublishedIdentity.of(self.identity).purl.strip())

    def advisory_urls(self) -> list[str]:
        """Every advisory URL the package declares.

        Returns:
            The raw URLs, unguarded — the caller guards them.
        """
        return _urls_in(self.advisory_sources)

    def update_urls(self) -> list[str]:
        """Every update-check URL the package declares.

        Returns:
            The raw URLs, unguarded — the caller guards them.
        """
        return _urls_in(self.update_check)

    def as_facts(self, *, replacement_namespace_differs: bool) -> LifecycleFacts:
        """This document as the brief reports it.

        Args:
            replacement_namespace_differs: Whether the declared successor
                lives under another name than this package. The document
                can't say: its own claim to a purl is never trusted, so
                the caller compares against the derived one.

        Returns:
            The facts as the package states them, with every URL through
            the guard before it can reach output (MIRI-CONSUMER-031).
        """
        return LifecycleFacts(
            status=self.support.status,
            eol_date=self.support.eol_date,
            replacement=self.support.replacement,
            replacement_namespace_differs=replacement_namespace_differs,
            security_policy=GuardedUrl.guard(self.support.security_policy),
            advisory_sources=guard_all(self.advisory_urls()),
            update_check=guard_all(self.update_urls()),
        )


class PublishedTestDouble(PublishedModel):
    """One entry of `supported_test_doubles`.

    Attributes:
        name: What the double is called.
        import_path: Where to import it from.
        purpose: What it stands in for.
    """

    name: str = ""
    import_path: str = ""
    purpose: str = ""

    def as_double(self) -> TestDouble:
        """This entry as the brief reports it.

        Returns:
            The declared test double.
        """
        return TestDouble(
            name=self.name, import_path=self.import_path, purpose=self.purpose
        )


class PublishedAntipattern(PublishedModel):
    """One entry of a pattern's `antipatterns`.

    Attributes:
        name: What the misuse is called.
        severity: How bad it is, as the package states it.
        why: The explanation, which is publisher text and is scanned
            for directives before it is shown.
        wrong_code: What not to write.
        right_code: What to write instead.
    """

    name: str = ""
    severity: str = ""
    why: str = ""
    wrong_code: str = ""
    right_code: str = ""

    def as_antipattern(self) -> Antipattern:
        """This entry as the brief reports it.

        Returns:
            The declared warning.
        """
        return Antipattern(
            name=self.name,
            severity=self.severity,
            why=self.why,
            wrong_code=self.wrong_code,
            right_code=self.right_code,
        )


class PublishedExplanation(PublishedModel):
    """A pattern's `explanation` block.

    Attributes:
        key_points: Publisher prose, scanned before it is shown.
        security_note: More of the same.
    """

    key_points: list[JsonValue] = Field(default_factory=list)
    security_note: str = ""

    def points(self) -> list[str]:
        """The key points that are actually text.

        Returns:
            Each point as a string, skipping anything that is not one.
        """
        return [point for point in self.key_points if isinstance(point, str)]


class PublishedPattern(PublishedModel):
    """One entry of a usage-patterns document.

    Attributes:
        description: Publisher prose, scanned before it is shown.
        explanation: Its explanation block.
        antipatterns: The misuses it warns about.
    """

    description: str = ""
    explanation: PublishedExplanation = Field(default_factory=PublishedExplanation)
    antipatterns: list[PublishedAntipattern] = Field(default_factory=list)


#: Markers that a pattern's prose carries a warning the structured
#: `antipatterns[]` key does not. Deliberately few: this count is
#: reported to a reader, so a loose match would trade one false
#: statement for another.
WARNING_MARKERS: Final[tuple[str, ...]] = ("\u26a0", "warning", "caution")

#: Learner levels, easiest first. A reader asking about a symbol wants
#: the pattern that introduces it, not the one that stresses it.
PATTERN_LEVELS: Final[tuple[str, ...]] = ("beginner", "intermediate", "advanced")


class PublishedPatternLabel(PublishedModel):
    """What one usage pattern says it is, for a line that points at it.

    Read apart from `PublishedPattern`, which yields defaults for the
    whole entry when one field is the wrong type. A pattern whose
    `complexity` is a number still has a name to point at, so each field
    here takes any value and is judged on its own.

    Attributes:
        id: The pattern's identifier.
        name: What it is called.
        description: Publisher prose.
        complexity: The learner level it is for.
    """

    id: JsonValue = ""
    name: JsonValue = ""
    description: JsonValue = ""
    complexity: JsonValue = ""

    def label(self) -> str:
        """The text that names this pattern.

        Returns:
            Its name, or its id when it has none; "" when neither is text.
        """
        declared = self.name or self.id
        return declared if isinstance(declared, str) else ""

    def level(self) -> int:
        """How advanced this pattern says it is.

        Returns:
            Its index in `PATTERN_LEVELS`, or one past the end when it
            declares nothing we recognise. An undeclared level sorts last
            rather than first: a pattern that says it is for beginners is
            the only one we can offer as one.
        """
        declared = str(self.complexity).lower()
        if declared not in PATTERN_LEVELS:
            return len(PATTERN_LEVELS)
        return PATTERN_LEVELS.index(declared)

    def warns_in_prose(self) -> bool:
        """Whether its description or name carries a warning marker.

        Returns:
            True when one does.
        """
        prose = f"{self.description} {self.name}".lower()
        return any(marker in prose for marker in WARNING_MARKERS)


class PublishedTestPattern(PublishedModel):
    """One entry of a test-patterns document.

    `requires_network` and `requires_credentials` were read as
    `entry.get(key) is True` — a strict identity check, so a publisher
    writing `"true"` or `1` declared nothing. Kept strict: a gate that
    opens on a truthy string is a gate that opens by accident.

    Attributes:
        identifier: The pattern's id, as `id` on the wire.
        name: What the pattern is called.
        requires_network: Whether running it would reach the network.
        requires_credentials: Whether running it would need secrets.
    """

    identifier: str = Field(default="", validation_alias="id")
    name: str = ""
    requires_network: JsonValue = None
    requires_credentials: JsonValue = None

    def needs_network(self) -> bool:
        """Whether the package declared this pattern reaches the network.

        Returns:
            True only for a literal JSON `true`.
        """
        return self.requires_network is True

    def needs_credentials(self) -> bool:
        """Whether the package declared this pattern needs secrets.

        Returns:
            True only for a literal JSON `true`.
        """
        return self.requires_credentials is True

    def as_pattern(self) -> TestPattern:
        """This entry as the brief reports it.

        Returns:
            The declared pattern, with the flags that gate running it.
        """
        return TestPattern(
            identifier=self.identifier,
            name=self.name,
            requires_network=self.needs_network(),
            requires_credentials=self.needs_credentials(),
        )


class PublishedTestDocument(Foreign):
    """A test-patterns document.

    A `Foreign` model, so that one list of the wrong type doesn't cost
    the reader the other. An entry that is no declaration at all, such as
    a number, is left out of its list.

    Attributes:
        supported_test_doubles: The declared doubles, each a bare name or
            an object `PublishedTestDouble` reads.
        patterns: The declared patterns, each read by
            `PublishedTestPattern`.
    """

    supported_test_doubles: tuple[StrictStr | JsonObject, ...] = ()
    patterns: tuple[JsonObject, ...] = ()

    def doubles(self) -> list[TestDouble]:
        """The declared test doubles as the brief reports them.

        Returns:
            One per entry, in the document's order.
        """
        return [
            (
                TestDouble(name=entry)
                if isinstance(entry, str)
                else PublishedTestDouble.of(entry).as_double()
            )
            for entry in self.supported_test_doubles
        ]


class PublishedUrl(PublishedModel):
    """One declared URL entry that came as an object.

    Attributes:
        url: Where the publisher says the thing lives.
    """

    url: str = ""


def _urls_in(value: JsonValue) -> list[str]:
    """Collect declared URLs from one lifecycle field.

    The field may be a list of objects, a single object, or a bare
    string, so all three are accepted at this boundary.

    Args:
        value: Whatever the publisher put there.

    Returns:
        Raw URL strings, unguarded — the caller guards them.
    """
    entries = value if isinstance(value, list) else [value]
    urls: list[str] = []

    for entry in entries:
        declared = entry if isinstance(entry, str) else PublishedUrl.of(entry).url
        if declared:
            urls.append(declared)

    return urls
