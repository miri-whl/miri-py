"""Settling one claim from the index against the installed source.

Split out of `builder.py` when it crossed the ~700-line cap. The builder
walks a task's read-steps; this answers one question about one symbol,
which is a different job and the only part of the brief that compares a
publisher's claim with the code.

Both functions take the provider rather than a builder, because neither
needs anything else the builder carries.
"""

from __future__ import annotations

from typing import Final, NamedTuple

from pydantic import BaseModel, ConfigDict, Field, StrictStr

from ...foreign import Foreign
from ...mcp.envelope import (
    ApiIndexEnvelope,
    DocumentEnvelope,
    Resolution,
    ResolveEnvelope,
)
from ...mcp.lookup import answers, rank_for
from ...mcp.provider import MetadataProvider
from ...mcp.reachability import ROOT_CALL
from ...mcp.source import DefinitionKind, same_source_file
from ..models import ReachRoot, SymbolFinding
from ..pointers import DeclaredPointer, PointerDisposition
from ..vocabulary import SymbolStatus

#: The manifest this consumer reads. Named here rather than imported
#: from the provider package, which is a module in this distribution.
DOC_SDK_MANIFEST: Final[str] = "sdk-manifest.json"


class _RaisedError(Foreign):
    """What the manifest says about one raised exception.

    Attributes:
        when: When it is raised, in the publisher's words.
    """

    when: StrictStr = ""


class _ManifestErrors(Foreign):
    """The slice of an sdk-manifest that describes raised exceptions.

    Attributes:
        error_handling: Each described exception, by name.
    """

    error_handling: dict[str, _RaisedError] = Field(default_factory=dict)

    def raised_when(self, name: str) -> str:
        """When one exception is raised.

        Args:
            name: The exception's name.

        Returns:
            The publisher's text, or "" when it says nothing.
        """
        described = self.error_handling.get(name)
        return described.when if described is not None else ""


class IndexClaim(BaseModel):
    """What the publisher's index says about one symbol.

    A model rather than the tuple this was, because the caller read it
    as `described[0]` and `described[1]` and a third claim would have
    made that unreadable.

    Attributes:
        purpose: The declared description.
        file: The declared file pointer. Classified for confinement by
            the caller, and never opened.
        signature: How the publisher says the symbol is called. Carried
            separately from the one static analysis reconstructs: the
            table credited the publisher for a signature miri had
            computed itself (reported against 0.8.7).
    """

    model_config = ConfigDict(frozen=True)

    purpose: str = Field(default="")
    file: str = Field(default="")
    signature: str = Field(default="")
    #: What the manifest says about the symbol as a RAISED exception:
    #: the `when` text from `error_handling`. Read whether or not the
    #: routing index also carries the name, because a publisher who
    #: indexes every exception — most do — made the old
    #: only-if-absent lookup unreachable, so the answer to "when is
    #: this raised" was never read (reported against 0.8.7).
    raised_when: str = Field(default="")
    #: Which declared member made this entry match a routing query.
    #: A search for a method found the class carrying it and said
    #: nothing about why, leaving the method name a guess, which is
    #: what the reader was searching for (reported as C11).
    matched_member: str = Field(default="")
    #: Whether the ROUTING index carried this name at all. A symbol a
    #: caller names with `--query` is settled the same way, and the
    #: brief reported "the index claims X" about a name that came from
    #: the caller (reported as X5).
    indexed: bool = Field(default=False)

    def pointer(self) -> DeclaredPointer:
        """The declared file, classified for confinement and never opened.

        Returns:
            The classified pointer.
        """
        return DeclaredPointer.classify(self.file)

    def confined_file(self) -> str:
        """The declared file, when it stays inside the package.

        The declared path is publisher-controlled text (the adversarial
        fixture's is `../../etc/passwd`) and a finding reaches both the
        terminal and `--json`, so carrying it unclassified would turn a
        disagreement report into a way to print a hostile path. Where it
        is not confined, the pointer section reports it on its own terms.

        Returns:
            The path, or "" when it is not confined.
        """
        if self.pointer().disposition is PointerDisposition.CONFINED:
            return self.file
        return ""

    def disputes_the_file(self, resolution: Resolution) -> bool:
        """Whether the source was found in a different file than declared.

        A bare name can land on a different definition entirely, and
        reporting that as `verified-present` vouches for more than was
        checked.

        Compared as paths, against the file alone. A location carries a
        `:line` tail, so the prefix test this replaced measured the
        declared path against text that was never a path.

        Not compared at all for an inherited member: the scan reports the
        BASE's file, deliberately, and the index names the class the
        consumer asked about. Those differ for every inherited field in a
        healthy package, and calling that a disagreement would make the
        signal useless where inheritance carries the surface.

        A resolution carrying no file of its own is not a disagreement
        either. There is nothing to compare, and MIRI-CONSUMER-011 is
        explicit that static analysis never refutes the publisher.

        Args:
            resolution: What the scan found.

        Returns:
            True when both files are known, comparable and different.
        """
        declared = self.confined_file()
        return (
            bool(declared)
            and bool(resolution.file)
            and not _is_inherited(resolution.member_kind or "")
            and not same_source_file(declared, resolution.file or "")
        )

    def refused(self, name: str, offered: NearMatches) -> SymbolFinding:
        """The finding for a query `resolve` would not look up.

        Args:
            name: What the caller asked for.
            offered: The index names that come closest to it.

        Returns:
            An unverified finding, with somewhere to look next.
        """
        near_matches, total = offered
        return SymbolFinding(
            name=name,
            purpose=self.purpose,
            status=SymbolStatus.UNVERIFIED,
            evidence="unresolvable",
            raised_when=self.raised_when,
            indexed=self.indexed,
            matched_member=self.matched_member,
            near_matches=near_matches,
            near_matches_total=total,
            pointer=self.pointer(),
        )

    def found(self, name: str, resolution: Resolution) -> SymbolFinding:
        """The finding for a symbol the installed source defines.

        Args:
            name: The symbol as the index names it.
            resolution: Where the scan found it, and how it is called.

        Returns:
            A verified finding, marked when the index named another file.
        """
        return SymbolFinding(
            name=name,
            # The PRECISE kind, not the publishable one. `kind` is
            # omitted where §3.6.1's vocabulary cannot name the answer,
            # so reading it here would report a class attribute as
            # having no kind at all. This consumer ships beside the
            # surface and understands the richer field.
            kind=resolution.member_kind or resolution.kind or "",
            purpose=self.purpose,
            status=(
                SymbolStatus.VERIFIED_ELSEWHERE
                if self.disputes_the_file(resolution)
                else SymbolStatus.VERIFIED_PRESENT
            ),
            evidence=resolution.evidence.value,
            location=f"{resolution.file}:{resolution.line}",
            # Carried, not discarded. This is the answer to "how do
            # I call this", and it was computed and thrown away.
            signature=resolution.signature or "",
            declared_signature=self.signature,
            raised_when=self.raised_when,
            indexed=self.indexed,
            definitions=resolution.definitions or 0,
            matched_member=self.matched_member,
            # On the VERIFIED finding above all. Only the unverified
            # one carried it, which is the opposite of when a reader
            # needs it: a symbol that resolved is one they are about
            # to call, and they still have to reach the object to
            # call it on (reported as C9).
            reached_by=tuple(resolution.reached_by or ()),
            declared_file=self.confined_file(),
            pointer=self.pointer(),
        )

    def not_found(self, name: str, resolution: Resolution) -> SymbolFinding:
        """The finding for a symbol static analysis cannot see.

        Args:
            name: The symbol as the index names it.
            resolution: What the scan could say about it.

        Returns:
            An unverified finding. It refutes nothing, because a symbol
            may be built at runtime (MIRI-CONSUMER-011).
        """
        return SymbolFinding(
            name=name,
            purpose=self.purpose,
            status=SymbolStatus.UNVERIFIED,
            evidence=resolution.evidence.value,
            declared_signature=self.signature,
            raised_when=self.raised_when,
            indexed=self.indexed,
            may_be_inherited=bool(resolution.may_be_inherited),
            matched_member=self.matched_member,
            member_owners=tuple(resolution.member_owners or ()),
            near_matches=tuple(resolution.near_matches or ()),
            reached_by=tuple(resolution.reached_by or ()),
            pointer=self.pointer(),
        )


def index_entry(provider: MetadataProvider, package: str, name: str) -> IndexClaim:
    """What the publisher's index says about one symbol.

    Args:
        package: Top-level import name.
        name: The symbol to look up.

    Returns:
        The claim, empty in every field the index does not carry or
        where it could not be read.
    """
    # The manifest's answer to "what does this mean and when is it
    # raised" — the question task 3.4 exists to ask. Read first and
    # unconditionally. It used to be the fallback for a name the
    # routing index did not carry, which reads as thorough and is not:
    # a publisher who indexes their exceptions, as most do, put the
    # name in BOTH halves, so the branch holding the only answer to the
    # question never ran (reported against 0.8.7).
    raised_when = _error_handling_entry(provider, package, name)
    envelope = provider.api_index(package, name)
    if not isinstance(envelope, ApiIndexEnvelope):
        return IndexClaim(raised_when=raised_when)
    entry = envelope.entries.get(name)
    if entry is not None:
        return IndexClaim(
            purpose=entry.purpose,
            file=entry.file or "",
            signature=entry.signature or "",
            raised_when=raised_when,
            indexed=True,
        )
    # Not in the routing index at all. The `error_handling` text is
    # then the only description the publisher wrote, so it stands as
    # the symbol's purpose as well.
    return IndexClaim(purpose=raised_when, raised_when=raised_when)


def _error_handling_entry(provider: MetadataProvider, package: str, name: str) -> str:
    """What the manifest says about one raised exception.

    Args:
        provider: The metadata surface.
        package: Top-level import name.
        name: The exception's name.

    Returns:
        The publisher's `when` text, or "" when the manifest declares
        nothing about it or could not be read.
    """
    document = provider.document(package, DOC_SDK_MANIFEST)
    if not isinstance(document, DocumentEnvelope):
        return ""
    # A served document is whatever the publisher wrote, so a manifest
    # that is a list, a string or null must read as "declares nothing".
    manifest = _ManifestErrors.read(document.document)
    return manifest.raised_when(name) if manifest is not None else ""


def verify_symbol(
    provider: MetadataProvider,
    package: str,
    name: str,
    claim: IndexClaim,
) -> SymbolFinding:
    """Settle one symbol against the installed source.

    Args:
        package: Top-level import name.
        name: The symbol as the index names it.
        claim: What the publisher's index says about it.

    Returns:
        The finding. A symbol static analysis cannot see is
        UNVERIFIED — never reported as non-existent, because
        `not-in-source` refutes nothing (MIRI-CONSUMER-011).
    """
    envelope = provider.resolve(package, name)
    if not isinstance(envelope, ResolveEnvelope):
        # §3.0 says a symbol is a dotted name, so `resolve` rightly
        # refuses "tenant alert". But `--query` is also how a reader
        # searches, and refusing left them with nothing: the two-word
        # query a person types first answered neither way (reported
        # as C11). The index search the surface already offers is
        # what that query wanted.
        return claim.refused(name, _index_matches(provider, package, name))
    if envelope.resolution.found:
        return claim.found(name, envelope.resolution)
    return claim.not_found(name, envelope.resolution)


#: How many index names a refused query is offered. Enough to
#: choose from, few enough to read.
INDEX_MATCH_CAP: Final[int] = 8


class NearMatches(NamedTuple):
    """Index names offered for a query `resolve` refused, and how many.

    Attributes:
        names: The best matches, capped.
        total: How many the surface matched before any cap.
    """

    names: tuple[str, ...] = ()
    total: int = 0


def _index_matches(provider: MetadataProvider, package: str, query: str) -> NearMatches:
    """Names the publisher's index offers for a query `resolve` refused.

    Args:
        provider: The surface to search through.
        package: The package being read.
        query: What the caller asked for.

    Returns:
        The best matching entry names, capped, with how many matched
        before the cap. Empty when the search is unavailable or finds
        nothing.
    """
    envelope = provider.api_index(package, query)
    if not isinstance(envelope, ApiIndexEnvelope):
        return NearMatches()
    # RANKED, then cut. Sorting alphabetically and taking the first
    # eight dropped every `Tenant*` entry for a query of "tenant
    # alert", because `A` sorts before `T` and nothing had ranked them
    # (reported as C21). An entry whose own NAME carries every word of
    # the query comes before one that matched on its purpose.
    ranked = sorted(
        envelope.entries,
        key=lambda name: (
            0 if answers(query, (name,)) else 1,
            rank_for(name, query),
        ),
    )
    # The count travels too. This is the third place `matched` was
    # added to the envelope and dropped one layer up: once at the
    # brief's symbol list, once here. A capped list with no
    # denominator is the conflation §3.5.1 exists to end.
    return NearMatches(names=tuple(ranked[:INDEX_MATCH_CAP]), total=envelope.matched)


def _is_inherited(kind: str) -> bool:
    """Whether a resolved kind was reached through a base class.

    Taken as a string because `kind` crosses the envelope as one, and
    a provider from outside this distribution may report anything.

    Args:
        kind: The resolution's kind.

    Returns:
        True for the inherited kinds.
    """
    try:
        return DefinitionKind(kind).is_inherited()
    except ValueError:
        return False


def reach_roots(
    provider: MetadataProvider, package: str, symbols: list[SymbolFinding]
) -> list[ReachRoot]:
    """The classes this brief\'s reach paths start from, with their
    constructors.

    Every path in a brief begins at the same handful of roots, so the
    root is named once rather than on each line. The constructor comes
    from the same `resolve` that settled every other symbol, which is
    the point: the information was already in the package and a reader
    had to ask for it in a separate query, after not trusting the
    `Name()` the path showed them (reported as C16).

    Args:
        provider: The metadata surface, asked the ordinary way.
        package: Top-level import name.
        symbols: The findings whose paths name the roots.

    Returns:
        One entry per distinct root, in the order the paths name them.
        A root whose constructor does not settle is still listed, with
        an empty signature, because a reader needs to know the path
        starts somewhere they have to work out.
    """
    wanted: list[str] = []
    for finding in symbols:
        for path in finding.reached_by:
            root = path.partition(ROOT_CALL)[0]
            if root and root not in wanted:
                wanted.append(root)
    roots: list[ReachRoot] = []
    for name in wanted:
        envelope = provider.resolve(package, name)
        signature = (
            envelope.resolution.signature or ""
            if isinstance(envelope, ResolveEnvelope)
            else ""
        )
        roots.append(ReachRoot(name=name, signature=signature))
    return roots
