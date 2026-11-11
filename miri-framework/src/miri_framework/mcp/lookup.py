"""Finding a name a reader only half-remembers.

Split out of `source.py` for the 700-line cap, along a seam the
reporter drew for us. Resolving a name that was given exactly is one
question; finding which names exist when the caller does not know the
spelling is another, and the second was missing entirely.

Both halves here were reported by a coding agent using miri to write a
real call. It asked for `create_tenant_alert`, a method declared on two
classes, and was told the source defines no such name, which was false
and ended its search (C1). It then asked for "tenant alert" and got
the same answer, while the MCP operation beside it searched and found
both classes (C2).

These take the definitions mapping rather than the scan, so they can
be tested against a literal and cannot reach back into the archive.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from typing import Final

from .construction import _Definition

#: The most names a `--query` search offers. Enough to choose from,
#: few enough to read, and the caller says when it cut.
SEARCH_CAP: Final[int] = 12

#: Fewer on a failed resolve than on an explicit search: these are a
#: nudge beside one answer, not a results list.
NEAR_MATCH_CAP: Final[int] = 5

#: What separates the words of a name a reader half-remembers.
_SEARCH_SPLIT: Final[re.Pattern[str]] = re.compile(r"[\s_.\-]+")


def flattened(name: str) -> str:
    """One name with its word boundaries removed, for matching.

    `TenantAlertCreate` and `create_tenant_alert` are the same three
    words differently spelled, and a reader asking for one should
    find the other.

    Args:
        name: The qualified name.

    Returns:
        Its lowercase letters and digits, boundaries dropped.
    """
    return _SEARCH_SPLIT.sub("", name).lower()


def one_name_each(
    names: Iterable[str], sites: Mapping[str, Sequence[_Definition]]
) -> set[str]:
    """The shortest spelling of each distinct definition.

    One definition is filed under its bare name and under every dotted
    form its module can be reached by, so a search that returns names
    returns the same class three or four times. A reader wants the
    definitions, and the shortest name is the one they would type.

    Args:
        names: Candidate qualified names.
        sites: Qualified name to the definitions filed under it.

    Returns:
        One name per distinct definition the candidates point at.
    """
    shortest: dict[tuple[str, int], str] = {}
    for name in names:
        for site in sites.get(name, ()):
            at = (site.file, site.line)
            if at not in shortest or len(name) < len(shortest[at]):
                shortest[at] = name
    return set(shortest.values())


def words_of(text: str) -> list[str]:
    """The words a query is made of.

    Args:
        text: What the caller asked for.

    Returns:
        Lowercase words, empty for a query of only separators.
    """
    return [word for word in _SEARCH_SPLIT.split(text.lower()) if word]


def answers(query: str, names: Sequence[str], prose: str = "") -> bool:
    """Whether every word of a query is answered by some text.

    THE match rule, and the only one. The index search had its own,
    `needle in symbol.lower()`, which tested the query as a single
    string: `"tenant alert"` matched nothing, because no symbol
    contains a space. The source search beside it split the query
    into words and found nine names, the method among them. So the
    two searches disagreed about what a query even is, and the one a
    refused `--query` reaches was the one that could not answer it
    (reported as C11, twice).

    Args:
        query: What the caller asked for. An empty one matches
            everything, which is what an unfiltered listing wants.
        names: Identifiers to match on. Matched with word boundaries
            removed, so `TenantAlertCreate` and `create_tenant_alert`
            answer each other.
        prose: Free text, such as an entry's purpose. Matched as
            written, because flattening a sentence invents matches
            across its word boundaries.

    Returns:
        True when every word appears in one of the names or in the
        prose. Words may land in different places: a reader who half
        remembers the name and half the description still finds it.
    """
    words = words_of(query)
    if not words:
        return True
    flat = [flattened(name) for name in names if name]
    written = prose.lower()
    return all(
        any(word in name for name in flat) or (bool(written) and word in written)
        for word in words
    )


def owners_of(bare: str, sites: Mapping[str, Sequence[_Definition]]) -> tuple[str, ...]:
    """Every class declaring a member of one bare name.

    Args:
        bare: The member's own name, undotted.
        sites: Qualified name to the definitions filed under it.

    Returns:
        The shortest qualified name reaching each owner, sorted. A
        dotted query gets nothing: `resolve` answers those directly.
    """
    if "." in bare or not bare:
        return ()
    suffix = f".{bare}"
    return tuple(
        sorted(one_name_each((name for name in sites if name.endswith(suffix)), sites))
    )


def search_names(
    text: str, sites: Mapping[str, Sequence[_Definition]], cap: int = SEARCH_CAP
) -> tuple[str, ...]:
    """Names matching every word of a query.

    Matched on each word, so "tenant alert" finds `TenantAlertCreate`
    and `AlertResource.create_tenant_alert`. Case and the boundary
    characters a reader is unsure of are ignored, because the whole
    point is that they do not know the spelling.

    Args:
        text: What the caller asked for.
        sites: Qualified name to the definitions filed under it.
        cap: The most names to return.

    Returns:
        Matching names, shortest first so the simplest spelling leads,
        then alphabetically.
    """
    if not words_of(text):
        return ()
    found = one_name_each(
        (name for name in sites if answers(text, (name,))),
        sites,
    )
    return tuple(sorted(found, key=lambda name: rank_for(name, text))[:cap])


def rank_for(name: str, query: str) -> tuple[int, int, int, str]:
    """How well one name answers a query, best first.

    Sorted by length alone, a model's own fields outranked the method
    being looked for: `tenant_alert` returned `TenantAlert.id` and
    `TenantAlert.age`, and cut `create_tenant_alert` off the end of a
    capped list (reported as C11). Length is the last thing that
    matters here, not the first.

    Args:
        name: The qualified name.
        query: What the caller asked for.

    Returns:
        A sort key: whether the name's own last part carries the
        query, whether it is a dunder, then length and spelling.
    """
    last = name.rpartition(".")[2]
    carries = 0 if flattened(query) in flattened(last) else 1
    dunder = 1 if last.startswith("__") and last.endswith("__") else 0
    return (carries, dunder, len(name), name)
