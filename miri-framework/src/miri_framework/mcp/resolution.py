"""What a §3.6 `resolve` answer says about the installed source.

Split out of `envelope.py` for the 700-line cap, along the seam §3.6.1
already draws. Everything here belongs to one payload: the closed
evidence vocabulary and the resolution that carries it. The envelope
WRAPPING it stays with its siblings, because what an envelope owns at
its top level is a different question (§4.1).

Re-exported from `envelope` so every dotted path that named these
there keeps working.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class ResolutionEvidence(StrEnum):
    """How a `resolve` answer was arrived at (§3.6.1).

    A CLOSED set. A consumer receiving a value outside it must treat the
    response as unprocessable rather than guessing which known value it
    most resembles — that guess is the failure the section exists to
    prevent.
    """

    STATIC_SOURCE = "static-source"
    NOT_IN_SOURCE = "not-in-source"
    MODULE_UNREADABLE = "module-unreadable"


class Resolution(BaseModel):
    """The `resolve` payload: what the installed SOURCE actually contains.

    The evidence is asymmetric and the shape must not obscure it:
    ``found: true`` is strong (defined at file/line); ``found: false`` is
    weak, meaning only "not defined statically" — a surface built at
    runtime via ``__getattr__``, ``setattr``, or a metaclass is invisible
    to static analysis by construction.

    Attributes:
        found: True only when a static definition was located.
        evidence: Which of the three closed outcomes applies.
        kind: class / function / method, when found, and only where
            §3.6.1's closed vocabulary can name it. Omitted for a
            class attribute or an inherited member; `member_kind`
            carries those.
        member_kind: The precise kind, always, including the three
            values the standard's enum does not define.
        file: Package-relative module path, when found.
        line: 1-indexed definition line, when found.
        signature: Reconstructed call signature, when found.
        definitions: How many definitions of this name the scan parsed.
            Surface-owned, and always present on a resolved symbol.

            Never omitted as a shorthand for one. An absent count
            means either "exactly one" or "this surface does not count
            definitions", and those warrant different trust, which is
            the whole argument for the field.

            A package may define a name twice; one typed SDK defines
            seventeen public class names in more than one module. The
            answer was for one of them and said nothing about the
            other, so "an answer that silently picks one reads as
            complete" (reported as W3). More than one here means ask
            again with a module-qualified name, which §3.6 accepts.
        may_be_inherited: Whether a member that was NOT found could
            still be inherited from outside this package.

            True when the symbol names a member, its owner is defined
            here, and the owner's ancestry reaches a base this scan did
            not parse. `YourModel.model_dump` on a Pydantic base is the
            ordinary case: it exists, and no amount of reading this
            package's source will show it.

        member_owners: Classes declaring a member of this bare name,
            when the name itself was not found at module level.

            A bare-name lookup searches module-level names, so asking
            for a METHOD answered `not-in-source`, which a reader is
            told means the source defines no such name. For
            `create_tenant_alert`, declared on two resource classes of
            one SDK, that was false, and it is the sentence that ends
            an agent's search (reported as C1 by a consuming agent).

            Each owner is the shortest qualified name that reaches the
            member, so a reader can ask again with one and get a
            signature. Empty where the bare name really is absent,
            which is the only case the old sentence described
            correctly.

        near_matches: Names that look like what was asked for, when
            the name itself was not found and no member carries it
            either.

            `--query` answered an exact-name question only, so a
            reader who did not know the spelling got "no such name"
            and no way forward, while the MCP `api_index` operation
            beside it searched (reported as C2).

        reached_by: How a caller gets hold of the thing this symbol
            belongs to, as dotted attribute paths.

            A signature says how to CALL something, not how to reach
            it, and for an SDK that hangs resources off attributes
            those are different questions. An agent that knew
            `TypedAlertResource.create_tenant_alert` existed still did
            not know whether to write `client.typed.alerts` or
            `TypedAlertResource(client)`, and found the answer in the
            package's markdown changelog (reported as C3).

            All five of these are FIELDS, deliberately, and none
            touches `evidence`. §3.6.1 closes that vocabulary, and a
            consumer meeting an unknown value there must treat the
            response as unprocessable, so adding one would break every
            peer. An unknown field is ignorable.

            `may_be_inherited` and `definitions` were standardised at
            standard 0.9.0. The rest are OURS ALONE, and this comment
            used to claim the ask for them was filed when it was not:
            the only documents naming them were letters to the
            consuming team. The ask is now in
            `standards-contribution/no-check-validates-a-response.md`,
            which also asks for the two choices a second implementation
            would make differently: how a reach root is spelled, and
            whether a private attribute may appear in a path.
    """

    model_config = ConfigDict(frozen=True)

    found: bool = Field(default=False)
    evidence: ResolutionEvidence = Field(default=ResolutionEvidence.NOT_IN_SOURCE)
    kind: str | None = Field(default=None)
    #: The precise kind, including the three this package reads that
    #: §3.6.1's `kind` vocabulary cannot name: `attribute`,
    #: `inherited-method` and `inherited-attribute`. C1 asked for class
    #: attributes to resolve and we answered by adding values to a
    #: CLOSED enum, which is the one thing our own vocabulary-limits
    #: proposal argued a surface must not do: a new value breaks every
    #: peer that has not shipped it, while a new field is ignorable.
    #:
    #: So `kind` carries only the standard five and is omitted where
    #: none applies, and this carries the real answer. A peer reading
    #: `kind` alone sees a value it understands or nothing, never a
    #: word it cannot interpret.
    member_kind: str | None = Field(default=None)
    file: str | None = Field(default=None)
    line: int | None = Field(default=None)
    signature: str | None = Field(default=None)
    definitions: int | None = Field(default=None)
    may_be_inherited: bool | None = Field(default=None)
    member_owners: tuple[str, ...] | None = Field(default=None)
    near_matches: tuple[str, ...] | None = Field(default=None)
    reached_by: tuple[str, ...] | None = Field(default=None)

    def known_signature(self) -> str:
        """The call signature the source settles.

        Returns:
            The signature; "" when the symbol was not found, or was found
            and has none to report.
        """
        return (self.signature or "") if self.found else ""

    def precise_kind(self) -> str:
        """What was found, in the fullest vocabulary the answer carries.

        Returns:
            `member_kind`, which names a class attribute or an inherited
            member too, else `kind`; "" when neither is given.
        """
        return self.member_kind or self.kind or ""
