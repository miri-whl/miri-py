"""What the installed source says about one symbol of the index.

A finding carries the publisher's claims and what this consumer
established beside each other, and answers for itself where the two
disagree, what was settled, and where a reader could look instead.
"""

from __future__ import annotations

from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from ..mcp.construction import signatures_agree
from ..mcp.source import same_source_file
from .pointers import DeclaredPointer
from .vocabulary import SymbolStatus

#: What joins a file to a line number in a reported location.
LOCATION_SEPARATOR: Final[str] = ":"


class SymbolFinding(BaseModel):
    """One api-index entry, checked against the installed source.

    Attributes:
        purpose: The publisher's description — their claim, not ours.
        status: What resolve established.
        evidence: The resolve evidence value, carried verbatim so a
            reader can see WHY a symbol is unverified.
        location: file:line when statically defined.
        signature: The declaration as the installed source writes it,
            reconstructed from the AST. Ours, not the publisher's: the
            index may declare a signature too, and that one is a claim.
        declared_file: The ``file`` the index named, kept beside
            ``location`` so the two can be compared rather than both
            reported as if they agreed.
        pointer: The ``file`` pointer the publisher declared, classified
            and never opened (MIRI-CONSUMER-021): a pointer is not a
            permission, and dereferencing it would spend the consumer's
            own filesystem privileges on a publisher's instruction.
    """

    model_config = ConfigDict(frozen=True)

    name: str = Field(default="")
    kind: str = Field(default="")
    purpose: str = Field(default="")
    status: SymbolStatus = Field(default=SymbolStatus.UNVERIFIED)
    evidence: str = Field(default="")
    location: str = Field(default="")
    #: The call signature, from the source this consumer parsed.
    #:
    #: There was no field for one. `resolve` computed a full signature
    #: and `_verify_symbol` discarded it, so the flagship command could
    #: never answer "how do I call this" — the question the whole
    #: product exists to answer — while the MCP operation beside it
    #: answered in one call. An agent that had read everything `consume`
    #: offers still had to open the source (found by an independent
    #: review of 0.8.6).
    signature: str = Field(default="")
    #: How the PUBLISHER says the symbol is called, where they say.
    #: Kept apart from `signature`, which static analysis reconstructs
    #: from the source: the table printed the reconstruction under a
    #: heading reading "declared as", crediting the publisher for a
    #: string miri had computed (reported against 0.8.7).
    declared_signature: str = Field(default="")
    #: What the manifest's `error_handling` says about when this is
    #: raised, when the publisher describes it as an exception.
    raised_when: str = Field(default="")
    #: Whether the routing index carried this name. False for a symbol
    #: the caller named that the index does not list.
    indexed: bool = Field(default=False)
    #: How many definitions of the name the source holds. More than
    #: one means the answer is about one of several.
    definitions: int = Field(default=0)
    #: Whether a name the source does not define could still be
    #: inherited from outside the package.
    may_be_inherited: bool = Field(default=False)
    #: Classes declaring a member of this bare name, when the name was
    #: not found at module level. Carried so the reader is told where
    #: to look instead of being told the source has no such name,
    #: which was false for any method (reported as C1).
    member_owners: tuple[str, ...] = Field(default=())
    #: Names that look like what was asked for, when nothing was
    #: found. A dead end with no way forward is what an exact-name
    #: query gave a reader who did not know the spelling (C2).
    near_matches: tuple[str, ...] = Field(default=())
    #: How many index entries matched before the cap. Offering eight
    #: names with no denominator is the same conflation `matched`
    #: exists to end, and this was the third layer it was dropped at
    #: (reported as C21).
    near_matches_total: int = Field(default=0)
    #: How a caller reaches the object this symbol belongs to. A
    #: signature says how to call something, not how to get hold of
    #: it, and those are different questions for an SDK that hangs
    #: resources off attributes (reported as C3).
    reached_by: tuple[str, ...] = Field(default=())
    #: Which declared member made this entry match a routing query
    #: (reported as C11).
    matched_member: str = Field(default="")
    #: Where the INDEX said this lives, against which `location` is
    #: where it was actually found. Both were already in hand and were
    #: never compared, so two unrelated classes sharing a bare name
    #: merged into one symbol and the disagreement went unreported.
    declared_file: str = Field(default="")
    pointer: DeclaredPointer = Field(default_factory=DeclaredPointer)

    def location_disputes_the_index(self) -> bool:
        """Whether the source disagrees with the index about the file.

        A bare-name match can land on a different definition from the
        one the publisher described. The index said one file, the scan
        found another, and reporting the find as `verified` without
        naming the disagreement asserts more than was checked.

        Compared as paths. This was a `startswith` against the whole
        `file:line` location, so a declared `models/alerts` agreed with
        a found `models/alerts_v2.py:9` on the strength of a shared
        prefix, and a declared path written from a different root
        disagreed with the file it names (reported against 0.8.7).

        Returns:
            True when both files are known and they differ.
        """
        if not self.declared_file or not self.location:
            return False
        found, _, _ = self.location.rpartition(LOCATION_SEPARATOR)
        return not same_source_file(self.declared_file, found or self.location)

    def signature_disputes_the_index(self) -> bool:
        """Whether the source disagrees with the index about the call.

        The same check as `location_disputes_the_index`, applied to the
        other claim both sides make. A publisher whose index says
        `connect(host)` for a function the source declares as
        `connect(host, *, timeout)` has described a call that does not
        type-check, and an agent acting on the index alone writes it.

        Compared literally, after trimming surrounding space. Anything
        cleverer would have to parse two signature dialects, and a
        false "they disagree" is worse than reporting both.

        Returns:
            True when both are known and they differ.
        """
        if not self.declared_signature or not self.signature:
            return False
        return not signatures_agree(self.declared_signature, self.signature)

    def pointer_is_a_finding(self) -> bool:
        """Whether the declared file pointer is itself worth reporting.

        Returns:
            True when the publisher declared a pointer that does not
            confine to the package root.
        """
        return self.pointer.disposition.is_rejected()

    def has_several_definitions(self) -> bool:
        """Whether the answer is about one of several definitions.

        Returns:
            True when the source defines the name more than once.
        """
        return self.definitions > 1

    def offers_near_matches(self) -> bool:
        """Whether similar names are the way forward for the reader.

        Returns:
            True when there are some and no class declares the name. Where
            one does, naming that class is the better answer.
        """
        return bool(self.near_matches) and not self.member_owners

    def near_matches_were_cut(self) -> bool:
        """Whether more names looked close than the ones carried.

        Returns:
            True when the total is above the number carried.
        """
        return self.near_matches_total > len(self.near_matches)

    def established(self) -> str:
        """What the resolve step established, in its own words.

        The step reported `evidence` verbatim, so a lookup that found the
        declaring classes still printed "not-in-source" two lines under
        the answer naming them. Both statements are true of the NAME and
        reading them together reads as a contradiction (reported as C12,
        alongside the table row above it).

        Returns:
            A short line saying what was established.
        """
        if self.member_owners:
            owners = len(self.member_owners)
            plural = "" if owners == 1 else "es"
            return f"no module-level definition; declared on {owners} class{plural}"
        if self.near_matches:
            return "no definition of that name; near matches offered"
        return self.evidence or "unresolvable"

    def is_callable_with_confidence(self) -> bool:
        """Whether a caller may emit a call to this symbol as verified.

        Returns:
            True only when resolve confirmed a definition. False does
            NOT mean "do not call it": an unverified symbol may exist and
            be built at runtime, so a caller may still emit the call —
            it simply may not present it as verified (MIRI-CONSUMER-011).
        """
        return self.status.is_settled()

    def has_location(self) -> bool:
        """Whether a file:line was established for this symbol.

        Returns:
            True when resolve found a static definition. When False the
            `evidence` string is what a reader has instead, and it is a
            weaker claim — the renderer marks the difference.
        """
        return bool(self.location)
