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

from pydantic import Field, JsonValue

from ...mcp.envelope import DocumentEnvelope
from ..directives import DirectiveScan, DirectiveScanner
from ..models import (
    Antipattern,
    LifecycleFacts,
    ReleaseChanges,
    TestDouble,
    TestPattern,
)
from .published import (
    PublishedLifecycle,
    PublishedModel,
    PublishedPattern,
    PublishedPatternLabel,
    PublishedTestDocument,
    PublishedTestPattern,
)
from .upgrades import PublishedUpgrade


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
    return PatternsDocument.of(envelope.document).patterns


class PatternsDocument(PublishedModel):
    """The `patterns` array of a publisher's document.

    Attributes:
        patterns: The declared entries, each read by its own model.
    """

    patterns: list[JsonValue] = Field(default_factory=list)


def _read_lifecycle(envelope: DocumentEnvelope, purl: str) -> LifecycleFacts:
    """Read the support and advisory slice of a lifecycle document.

    Args:
        envelope: The served lifecycle document.
        purl: The package's own purl, for the namespace comparison.

    Returns:
        The facts as the package states them, with every URL through
        the guard before it can reach output (MIRI-CONSUMER-031).
    """
    lifecycle = PublishedLifecycle.of(envelope.document)
    return lifecycle.as_facts(
        replacement_namespace_differs=_namespace_differs(
            purl, lifecycle.support.replacement
        )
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
    return sum(PublishedPatternLabel.of(entry).warns_in_prose() for entry in patterns)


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
    upgrade = PublishedUpgrade.read(envelope.document)
    if upgrade is None:
        return "document read; its shape is not one this consumer recognises"
    return upgrade.detail()


#: How many of the newest releases task 3.3 relays, and how many
#: items from each. A changelog may hold hundreds; a reader asking
#: what changed wants the recent ones, and §4.1's `truncated` is how
#: a cut view says it was cut.
RECENT_RELEASES: Final[int] = 3
ITEMS_PER_RELEASE: Final[int] = 8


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
    upgrade = PublishedUpgrade.read(envelope.document)
    if upgrade is None:
        return []
    return [
        change
        for release in upgrade.newest(RECENT_RELEASES)
        for change in release.changes(ITEMS_PER_RELEASE)
    ]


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
        entry.as_antipattern()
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
    return _test_document(envelope).doubles()


def _read_test_patterns(envelope: DocumentEnvelope) -> list[TestPattern]:
    """The shipped test patterns, with the flags that gate running them.

    Args:
        envelope: The served test-patterns document.

    Returns:
        One entry per declared pattern. Reading a pattern is not
        running it; this consumer executes none of them
        (MIRI-CONSUMER-020).
    """
    return [
        PublishedTestPattern.of(entry).as_pattern()
        for entry in _test_document(envelope).patterns
    ]


def _test_document(envelope: DocumentEnvelope) -> PublishedTestDocument:
    """A served test-patterns document, read.

    Args:
        envelope: The served document.

    Returns:
        The document; an empty one when it isn't an object.
    """
    return PublishedTestDocument.read(envelope.document) or PublishedTestDocument()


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
        named = PublishedPatternLabel.of(entry)
        label = named.label()
        if not label or label in seen:
            continue
        # The code and the explanation are searched but never reproduced:
        # the author's suggested code is read at the source and reviewed
        # first.
        if bare not in json.dumps(entry, default=str):
            continue
        seen.add(label)
        found.append((named.level(), position, label))
    # Easiest first, then the order the author declared. Sorted rather
    # than truncated in place: capping an unsorted list keeps whichever
    # patterns the filesystem happened to walk first, which for one SDK
    # put "First typed call" last of about seventy (reported as C18).
    found.sort()
    return NamedPatterns(
        names=tuple(label for _, _, label in found[:MAX_NAMED_PATTERNS]),
        total=len(found),
    )
