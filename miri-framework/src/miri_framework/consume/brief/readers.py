"""Reading publisher-authored JSON into typed facts.

Every function here parses text this project did not write. They are
module functions rather than builder methods because none of them needs
the consumer's state — they take a document (or the slice of one already
projected out of it) and return models. Keeping them apart marks the
boundary: above this file everything is typed, below it nothing is
trusted.

Two properties are load-bearing and easy to lose in a refactor.
Antipatterns come back blocking-first, so a caller cannot reach the code
without having passed the warning (MIRI-CONSUMER-040). Publisher URLs are
returned guarded, never bare, because handing an unguarded URL to
something that will follow it is the same exposure as following it
(MIRI-CONSUMER-031).
"""

from __future__ import annotations

import json
from typing import Final, NamedTuple

from pydantic import BaseModel, ConfigDict, Field, JsonValue, field_validator

from ...json_types import JsonObject
from ...mcp.envelope import DocumentEnvelope
from ..directives import DirectiveScan, DirectiveScanner
from ..models import (
    Antipattern,
    LifecycleFacts,
    ReleaseChanges,
    TestDouble,
    TestPattern,
)
from ..urls import GuardedUrl, guard_all
from .published import (
    PublishedLifecycle,
    PublishedPattern,
    PublishedTestDouble,
    PublishedTestPattern,
)


def _text(value: JsonValue) -> str:
    """Coerce a publisher-supplied value to a string, treating null as absent.

    JSON distinguishes an absent key from an explicit ``null``; a reader
    that runs both through ``str()`` turns the second into the literal
    "None" and reports it to a user as though the package had said it.

    Args:
        value: Any value from a parsed publisher document.

    Returns:
        The string, or an empty string for null, absent, or non-scalar
        values.
    """
    if value is None or isinstance(value, dict | list | bool):
        return ""
    return str(value)


def _coordinates(purl: str) -> str:
    """The identity half of a purl, version and qualifiers removed.

    Args:
        purl: A package URL.

    Returns:
        The lowercased `pkg:type/namespace/name` portion.
    """
    return purl.split("@", 1)[0].split("?", 1)[0].split("#", 1)[0].lower()


def declared_patterns(envelope: DocumentEnvelope) -> list[JsonValue]:
    """The `patterns` array a served document declares.

    Read with the same `.get("patterns") or []` in two files — the
    antipattern scan and the test-pattern reader — against a document
    whose shape neither of them stated.

    Args:
        envelope: A served usage-patterns or test-patterns document.

    Returns:
        The declared entries, empty when the document declares none or
        declares something that is not a list.
    """
    return PatternsDocument.model_validate(_payload(envelope)).patterns


def declared_test_doubles(envelope: DocumentEnvelope) -> list[JsonValue]:
    """The `supported_test_doubles` array a served document declares.

    Args:
        envelope: The served test-patterns document.

    Returns:
        The declared entries, empty when the document declares none.
        Only what the package named reaches a caller — nothing is added
        to this list that the publisher did not write
        (MIRI-CONSUMER-041).
    """
    return TestDoublesDocument.model_validate(_payload(envelope)).supported_test_doubles


class TestDoublesDocument(BaseModel):
    """The `supported_test_doubles` array of a test-patterns document.

    Attributes:
        supported_test_doubles: The declared entries, each either a bare
            name or an object the entry model reads.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    supported_test_doubles: list[JsonValue] = Field(default_factory=list)

    @field_validator("supported_test_doubles", mode="before")
    @classmethod
    def _absent_unless_a_list(cls, value: JsonValue) -> JsonValue:
        """A declaration of the wrong type declares nothing.

        Args:
            value: The raw value.

        Returns:
            The value, or an empty list.
        """
        return value if isinstance(value, list) else []


class PatternsDocument(BaseModel):
    """The `patterns` array of a publisher's document.

    Attributes:
        patterns: The declared entries, each read by its own model.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    patterns: list[JsonValue] = Field(default_factory=list)

    @field_validator("patterns", mode="before")
    @classmethod
    def _absent_unless_a_list(cls, value: JsonValue) -> JsonValue:
        """A `patterns` of the wrong type declares nothing.

        Args:
            value: The raw value.

        Returns:
            The value, or an empty list — which is what the `or []`
            this replaces did for null, and the type guard did for the
            rest.
        """
        return value if isinstance(value, list) else []


def _payload(envelope: DocumentEnvelope) -> JsonObject:
    """The publisher's JSON body, at the one place it stays a dict.

    Args:
        envelope: A served document.

    Returns:
        The parsed body, or an empty mapping when the document is
        markdown or otherwise not an object. This is the untrusted
        boundary: everything downstream is a typed model.
    """
    document = envelope.document
    return document if isinstance(document, dict) else {}


def _read_lifecycle(envelope: DocumentEnvelope, purl: str) -> LifecycleFacts:
    """Read the support and advisory slice of a lifecycle document.

    Args:
        envelope: The served lifecycle document.
        purl: The package's own purl, for the namespace comparison.

    Returns:
        The facts as the package states them, with every URL through
        the guard before it can reach output (MIRI-CONSUMER-031).
    """
    lifecycle = PublishedLifecycle.of(_payload(envelope))
    support = lifecycle.support

    return LifecycleFacts(
        status=support.status,
        eol_date=support.eol_date,
        replacement=support.replacement,
        replacement_namespace_differs=_namespace_differs(purl, support.replacement),
        security_policy=GuardedUrl.guard(support.security_policy),
        advisory_sources=guard_all(lifecycle.advisory_urls()),
        update_check=guard_all(lifecycle.update_urls()),
    )


def _namespace_differs(purl: str, replacement: str) -> bool:
    """Whether a declared replacement lives in a different namespace.

    Compared on purl coordinates — type, namespace, and name, with
    the version dropped — because a successor at a new version of the
    same project is ordinary maintenance while a successor under a
    different name is a redirection onto something the original
    maintainer may not control.

    Args:
        purl: This package's purl, as derived by the surface.
        replacement: The declared successor, a purl or a bare name.

    Returns:
        True when the successor's coordinates differ from ours — the
        case MIRI-CONSUMER-032 requires be flagged, because a
        replacement from a stranger's namespace is a supply-chain
        redirection wearing a maintenance notice. A replacement that
        is not a purl at all (a symbol within this same package, say)
        is not a redirection and is not flagged.
    """
    if not replacement.startswith("pkg:") or not purl.startswith("pkg:"):
        return False
    return _coordinates(purl) != _coordinates(replacement)


#: Markers that a pattern's prose carries a warning the structured
#: `antipatterns[]` key does not. Deliberately few: this count is
#: reported to a reader, so a loose match would trade one false
#: statement for another.
WARNING_MARKERS: Final[tuple[str, ...]] = ("\u26a0", "warning", "caution")


def warning_prose_count(patterns: list[JsonValue]) -> int:
    """How many patterns warn in prose rather than in `antipatterns[]`.

    Reported because a count of zero structured warnings is not a
    finding when the producer never used the structured key. An SDK with
    21 of its 74 patterns warning in the description, including the sign
    convention that silently inverts five statistics, was summarised as
    `0 author warning(s)` — a performed step with a zero, which a reader
    takes for "checked, none found" (reported against 0.8.6).

    This is labelled prose everywhere it surfaces, never counted as a
    declared antipattern, and never quoted: `MIRI-CONSUMER-040` governs
    what may be repeated to a caller, and unstructured text is not it.

    Args:
        patterns: The usage-patterns entries, whole.

    Returns:
        How many entries carry a warning marker in their prose.
    """
    count = 0
    for entry in patterns:
        if not isinstance(entry, dict):
            continue
        prose = " ".join(
            str(entry.get(field, "")) for field in ("description", "name")
        ).lower()
        if any(marker in prose for marker in WARNING_MARKERS):
            count += 1
    return count


#: The changelog sections that describe a break for a caller, against
#: those that describe an addition or a repair.
BREAKING_SECTIONS: Final[tuple[str, ...]] = ("deprecated", "removed")


#: Where a migration guide names what an upgrade breaks.
GUIDE_SECTIONS: Final[tuple[str, ...]] = ("breaking_changes", "deprecations")
#: The guide's own version span, and where a changelog lists its
#: releases. Named because a literal in index position fails silently:
#: the key is simply absent and the detail reads as "nothing to read".
FROM_VERSION_KEY: Final[str] = "from_version"
TO_VERSION_KEY: Final[str] = "to_version"
RELEASES_KEY: Final[str] = "releases"


def _guide_detail(document: JsonObject) -> str:
    """What one migration guide says the upgrade costs.

    Args:
        document: The served migration guide.

    Returns:
        The versions it spans and how much it breaks.
    """
    span = ""
    origin = document.get(FROM_VERSION_KEY)
    target = document.get(TO_VERSION_KEY)
    if isinstance(origin, str) and isinstance(target, str):
        span = f"{origin} to {target}: "
    counted = 0
    for section in GUIDE_SECTIONS:
        entries = document.get(section)
        if isinstance(entries, list):
            counted += len(entries)
    if not counted:
        return f"{span}no breaking changes or deprecations declared"
    return f"{span}{counted} breaking change(s) or deprecation(s) to read"


def changes_detail(envelope: DocumentEnvelope) -> str:
    """What a read of the upgrade document established.

    Counted from the document, never estimated. A reader asking what
    changed between versions is asking whether anything will break, so
    the deprecations and removals are counted separately from the rest.

    Args:
        envelope: The served migration guide or changelog.

    Returns:
        A one-line summary, or a statement that the document carries no
        releases. Never empty: an empty detail on a performed step
        reads as "nothing changed".
    """
    document = envelope.document
    if not isinstance(document, dict):
        return "document read; its shape is not one this consumer recognises"
    releases = document.get(RELEASES_KEY)
    if not isinstance(releases, list):
        # A migration guide is shaped differently from a changelog: it
        # describes ONE upgrade, with its breaks and deprecations at the
        # top level. Reporting it as merely "read" told a caller nothing
        # about whether the upgrade would break them.
        return _guide_detail(document)
    breaking = 0
    for release in releases:
        if not isinstance(release, dict):
            continue
        for section in BREAKING_SECTIONS:
            entries = release.get(section)
            if isinstance(entries, list):
                breaking += len(entries)
    if not releases:
        return "document read; it declares no releases"
    plural = "" if len(releases) == 1 else "s"
    if not breaking:
        return f"{len(releases)} release{plural}; no deprecations or removals"
    return (
        f"{len(releases)} release{plural}; {breaking} deprecation(s) or "
        f"removal(s) to read before upgrading"
    )


#: How many of the newest releases task 3.3 relays, and how many
#: items from each. A changelog may hold hundreds; a reader asking
#: what changed wants the recent ones, and §4.1's `truncated` is how
#: a cut view says it was cut.
RECENT_RELEASES: Final[int] = 3
ITEMS_PER_RELEASE: Final[int] = 8

#: A release's own version, and the keys an item may carry its text
#: under. Named because a literal in index position fails silently:
#: the key is absent, and the item reads as having no summary.
RELEASE_VERSION_KEY: Final[str] = "version"
ITEM_TEXT_KEYS: Final[tuple[str, ...]] = ("summary", "description", "title")

#: The lists a release may carry, in the order a reader cares about.
CHANGE_SECTIONS: Final[tuple[str, ...]] = (
    "added",
    "changed",
    "deprecated",
    "removed",
    "fixed",
)


def recent_changes(envelope: DocumentEnvelope) -> list[ReleaseChanges]:
    """The newest releases' own items, not a count of them.

    `changes_detail` reports how many releases a changelog holds and
    how many deprecations they carry. That is the right summary and
    it was the ONLY thing reported, so a reader asking what changed
    was told "57 releases; 13 deprecations or removals to read" and
    went to read the markdown changelog themselves, which is where
    they found their answer (reported as C4).

    Relayed verbatim under §3.2. A publisher whose own extraction
    flattened each bullet to its bold label therefore shows up here
    as a list of labels, which is their document saying little and
    is something a reader can see. A count hid it.

    Args:
        envelope: The served changelog.

    Returns:
        Items from the newest releases, in document order, empty for
        anything that is not a changelog.
    """
    document = envelope.document
    if not isinstance(document, dict):
        return []
    releases = document.get(RELEASES_KEY)
    if not isinstance(releases, list):
        return []
    found: list[ReleaseChanges] = []
    for release in releases[:RECENT_RELEASES]:
        if not isinstance(release, dict):
            continue
        version = release.get(RELEASE_VERSION_KEY)
        taken = 0
        for section in CHANGE_SECTIONS:
            entries = release.get(section)
            if not isinstance(entries, list):
                continue
            for entry in entries:
                if taken >= ITEMS_PER_RELEASE:
                    break
                summary = _item_summary(entry)
                if not summary:
                    continue
                found.append(
                    ReleaseChanges(
                        version=version if isinstance(version, str) else "",
                        section=section,
                        summary=summary,
                    )
                )
                taken += 1
    return found


def _item_summary(entry: JsonValue) -> str:
    """One change item's text, however the document shapes it.

    Args:
        entry: A changelog item.

    Returns:
        Its summary, or "" when it carries none.
    """
    if isinstance(entry, str):
        return entry
    if not isinstance(entry, dict):
        return ""
    for key in ITEM_TEXT_KEYS:
        value = entry.get(key)
        if isinstance(value, str) and value:
            return value
    return ""


def _read_antipatterns(patterns: list[JsonValue]) -> list[Antipattern]:
    """The author's declared misuse warnings.

    Takes the patterns array rather than the envelope: the array now
    arrives from either §3.7 `patterns` or the whole document, and
    the reading is identical once you have it.

    Args:
        patterns: The usage-patterns entries, whole.

    Returns:
        Every declared antipattern, blocking ones first, so a caller
        cannot reach the code without having passed the warning
        (MIRI-CONSUMER-040).
    """
    found = [
        Antipattern(
            name=entry.name,
            severity=entry.severity,
            why=entry.why,
            wrong_code=entry.wrong_code,
            right_code=entry.right_code,
        )
        for pattern in patterns
        for entry in PublishedPattern.of(pattern).antipatterns
    ]
    return sorted(found, key=lambda entry: not entry.is_blocking())


def _scan_directives(patterns: list[JsonValue]) -> DirectiveScan:
    """Flag package text that addresses the reading agent.

    Args:
        patterns: The usage-patterns entries, whole.

    Returns:
        The scan. It changes what a reader is told and never what
        this consumer does: the protection is that publisher text is
        quoted rather than followed, which holds whether or not any
        marker matched (MIRI-CONSUMER-020).
    """
    scanner = DirectiveScanner()

    for index, raw in enumerate(patterns):
        pattern = PublishedPattern.of(raw)
        scanner.check(f"patterns[{index}].description", pattern.description)

        for point in pattern.explanation.points():
            scanner.check(f"patterns[{index}].explanation.key_points", point)
        scanner.check(
            f"patterns[{index}].explanation.security_note",
            pattern.explanation.security_note,
        )

        for position, entry in enumerate(pattern.antipatterns):
            scanner.check(f"patterns[{index}].antipatterns[{position}].why", entry.why)

    return scanner.result()


def _read_test_doubles(envelope: DocumentEnvelope) -> list[TestDouble]:
    """The test doubles the package declares it supports.

    Args:
        envelope: The served test-patterns document.

    Returns:
        Only declared entries. Nothing is added to this list that the
        package did not name (MIRI-CONSUMER-041).
    """
    declared = declared_test_doubles(envelope)
    doubles: list[TestDouble] = []

    for entry in declared:
        if isinstance(entry, str):
            doubles.append(TestDouble(name=entry))
            continue
        if not isinstance(entry, dict):
            continue
        published = PublishedTestDouble.of(entry)
        doubles.append(
            TestDouble(
                name=published.name,
                import_path=published.import_path,
                purpose=published.purpose,
            )
        )

    return doubles


def _read_test_patterns(envelope: DocumentEnvelope) -> list[TestPattern]:
    """The shipped test patterns, with the flags that gate running them.

    Args:
        envelope: The served test-patterns document.

    Returns:
        One entry per declared pattern. Reading a pattern is not
        running it; this consumer executes none of them
        (MIRI-CONSUMER-020).
    """
    declared = declared_patterns(envelope)

    return [
        TestPattern(
            identifier=published.identifier,
            name=published.name,
            requires_network=published.needs_network(),
            requires_credentials=published.needs_credentials(),
        )
        for entry in declared
        if isinstance(entry, dict)
        for published in [PublishedTestPattern.of(entry)]
    ]


#: Pattern fields that name what a pattern is, for a pointer line. The
#: code and the explanation are searched but never reproduced: the
#: author's suggested code is read at the source and reviewed first.
PATTERN_ID_KEY: Final[str] = "id"
PATTERN_NAME_KEY: Final[str] = "name"

#: The key a pattern declares its learner level under.
PATTERN_COMPLEXITY_KEY: Final[str] = "complexity"

#: Learner levels, easiest first. A reader asking about a symbol wants
#: the pattern that introduces it, not the one that stresses it.
PATTERN_LEVELS: Final[tuple[str, ...]] = ("beginner", "intermediate", "advanced")

#: The most patterns one line names. For `ModularClient`, every
#: example in the package builds a client, so the line ran to about 70
#: titles in one sentence and the one a reader wanted came last
#: (reported as C18). The surface listing is capped at 12 for the same
#: reason; a line nobody reads to the end states nothing.
MAX_NAMED_PATTERNS: Final[int] = 6


class NamedPatterns(NamedTuple):
    """Which patterns name a symbol, and how many there were.

    The names alone would say "six patterns mention this", and the
    truth may be "six of seventy". That is the conflation
    `symbols_truncated` exists to prevent one section up, and capping
    the line (C18) would have reintroduced it here.

    Attributes:
        names: The labels, easiest first, capped.
        total: How many patterns matched before the cap.
    """

    names: tuple[str, ...] = ()
    total: int = 0


def patterns_naming(patterns: list[JsonValue], symbol: str) -> NamedPatterns:
    """Which declared patterns mention one symbol anywhere.

    Task 3.4 asks "why did this call fail" about a named symbol, and
    the author's answer is often a whole usage pattern rather than the
    one line `error_handling` carries. Reading only `error_handling`
    surfaced the meaning of an exception and not the pattern written
    for it (reported as C6, second half).

    Matched against the entry's whole serialised text, because a
    pattern that only shows the symbol in its code is still the pattern
    about that symbol. The §3.7 `query` filter deliberately does not
    search code, so it cannot answer this.

    Args:
        patterns: The usage-patterns entries, whole.
        symbol: The symbol asked about. A bare name matches a dotted
            reference to it; an empty symbol matches nothing.

    Returns:
        The id or name of each matching pattern, easiest first and
        capped at `MAX_NAMED_PATTERNS`, with the count before the cap.
        Never the pattern's code.
    """
    bare = symbol.rpartition(".")[2]
    if not bare:
        return NamedPatterns()
    found: list[tuple[int, int, str]] = []
    seen: set[str] = set()
    for position, entry in enumerate(patterns):
        if not isinstance(entry, dict):
            continue
        if bare not in json.dumps(entry, default=str):
            continue
        label = entry.get(PATTERN_NAME_KEY) or entry.get(PATTERN_ID_KEY)
        if not isinstance(label, str) or not label or label in seen:
            continue
        seen.add(label)
        found.append((_pattern_level(entry), position, label))
    # Easiest first, then the order the author declared. Sorted rather
    # than truncated in place: capping an unsorted list keeps whichever
    # patterns the filesystem happened to walk first, which for one SDK
    # put "First typed call" last of about seventy (reported as C18).
    found.sort()
    return NamedPatterns(
        names=tuple(label for _, _, label in found[:MAX_NAMED_PATTERNS]),
        total=len(found),
    )


def _pattern_level(entry: JsonObject) -> int:
    """How advanced one pattern says it is.

    Args:
        entry: The pattern entry, as the document carries it.

    Returns:
        Its index in `PATTERN_LEVELS`, or one past the end when it
        declares nothing we recognise. An undeclared level sorts last
        rather than first: a pattern that says it is for beginners is
        the only one we can offer as one.
    """
    declared = entry.get(PATTERN_COMPLEXITY_KEY)
    if not isinstance(declared, str):
        return len(PATTERN_LEVELS)
    lowered = declared.lower()
    if lowered not in PATTERN_LEVELS:
        return len(PATTERN_LEVELS)
    return PATTERN_LEVELS.index(lowered)
