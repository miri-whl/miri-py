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

from typing import Any

from ...mcp.envelope import DocumentEnvelope
from ..directives import DirectiveScan, DirectiveScanner
from ..models import (
    Antipattern,
    LifecycleFacts,
    TestDouble,
    TestPattern,
)
from ..urls import guard_all


def _text(value: Any) -> str:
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


def _payload(envelope: DocumentEnvelope) -> dict[str, Any]:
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
    document = _payload(envelope)
    support = document.get("support")
    support = support if isinstance(support, dict) else {}
    replacement = _text(support.get("replacement"))
    return LifecycleFacts(
        status=_text(support.get("status")),
        eol_date=_text(support.get("eol_date")),
        replacement=replacement,
        replacement_namespace_differs=_namespace_differs(purl, replacement),
        security_policy=_text(support.get("security_policy")),
        advisory_sources=guard_all(_urls_under(document, "advisory_sources")),
        update_check=guard_all(_urls_under(document, "update_check")),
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


def _urls_under(document: dict[str, Any], key: str) -> list[str]:
    """Collect declared URLs from one lifecycle field.

    Args:
        document: The publisher's parsed lifecycle body.
        key: The field to read.

    Returns:
        Raw URL strings, unguarded — the caller guards them. The
        field may be a list of objects, a single object, or a bare
        string, so all three are accepted at this boundary.
    """
    value = document.get(key)
    entries = value if isinstance(value, list) else [value]
    urls: list[str] = []
    for entry in entries:
        if isinstance(entry, dict) and _text(entry.get("url")):
            urls.append(_text(entry["url"]))
        elif isinstance(entry, str) and entry:
            urls.append(entry)
    return urls


def _read_antipatterns(patterns: list[Any]) -> list[Antipattern]:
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
    found: list[Antipattern] = []
    for pattern in patterns:
        if not isinstance(pattern, dict):
            continue
        for entry in pattern.get("antipatterns") or []:
            if not isinstance(entry, dict):
                continue
            found.append(
                Antipattern(
                    name=_text(entry.get("name")),
                    severity=_text(entry.get("severity")),
                    why=_text(entry.get("why")),
                    wrong_code=_text(entry.get("wrong_code")),
                    right_code=_text(entry.get("right_code")),
                )
            )
    return sorted(found, key=lambda entry: not entry.is_blocking())


def _scan_directives(patterns: list[Any]) -> DirectiveScan:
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
    for index, pattern in enumerate(patterns):
        if not isinstance(pattern, dict):
            continue
        scanner.check(
            f"patterns[{index}].description",
            _text(pattern.get("description")),
        )
        explanation = pattern.get("explanation")
        if isinstance(explanation, dict):
            for point in explanation.get("key_points") or []:
                scanner.check(f"patterns[{index}].explanation.key_points", _text(point))
            scanner.check(
                f"patterns[{index}].explanation.security_note",
                _text(explanation.get("security_note")),
            )
        for position, entry in enumerate(pattern.get("antipatterns") or []):
            if isinstance(entry, dict):
                scanner.check(
                    f"patterns[{index}].antipatterns[{position}].why",
                    _text(entry.get("why")),
                )
    return scanner.result()


def _read_test_doubles(envelope: DocumentEnvelope) -> list[TestDouble]:
    """The test doubles the package declares it supports.

    Args:
        envelope: The served test-patterns document.

    Returns:
        Only declared entries. Nothing is added to this list that the
        package did not name (MIRI-CONSUMER-041).
    """
    document = _payload(envelope)
    doubles: list[TestDouble] = []
    for entry in document.get("supported_test_doubles") or []:
        if isinstance(entry, dict):
            doubles.append(
                TestDouble(
                    name=_text(entry.get("name")),
                    import_path=_text(entry.get("import_path")),
                    purpose=_text(entry.get("purpose")),
                )
            )
        elif isinstance(entry, str):
            doubles.append(TestDouble(name=entry))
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
    document = _payload(envelope)
    patterns: list[TestPattern] = []
    for entry in document.get("patterns") or []:
        if not isinstance(entry, dict):
            continue
        patterns.append(
            TestPattern(
                identifier=_text(entry.get("id")),
                name=_text(entry.get("name")),
                requires_network=entry.get("requires_network") is True,
                requires_credentials=entry.get("requires_credentials") is True,
            )
        )
    return patterns
