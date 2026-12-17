"""Turning per-module definitions into one `api_index`.

`api_index` is keyed by bare name, so a name defined in two modules
keeps one entry and the other is unreachable. One reporter ships 439
endpoint modules each defining `sync`, and about 1,760 definitions that
their manifest never mentions. Measured on our own wheel the same way,
13 names collided and 27 definitions were lost.

0.8.0 answers it: a `module`-typed entry carries its public members
under `members`, so "a name defined in many modules keeps one entry per
module rather than one entry in total". This assembles that. Bare-name
keys are kept exactly as they were, because they are what every
consumer written before 0.8.0 reads and the change was made
backward-compatible on purpose; module entries are added only where a
collision means the flat index cannot carry everything.
"""

from __future__ import annotations

from collections import Counter
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from ..api_index import ApiComponentType, ApiIndexEntry

#: What a module entry says when the module has no docstring to say it.
#: Stated rather than invented: the entry exists to make members
#: addressable, and claiming a purpose the source does not state would
#: be the fabrication §5.4 forbids elsewhere in this document.
UNDOCUMENTED_MODULE: Final[str] = "Module {dotted}; the source states no docstring."

#: How many of a colliding name's definitions the warning names.
NAMES_SHOWN: Final[int] = 5


class ModuleContribution(BaseModel):
    """One module's offering to the index.

    Attributes:
        dotted: The module path relative to the import package, empty
            for the package's own `__init__.py`.
        purpose: Its docstring's first line, or empty.
        entries: Its public definitions, keyed by bare name.
    """

    model_config = ConfigDict(frozen=True)

    dotted: str = Field(default="")
    purpose: str = Field(default="")
    entries: dict[str, ApiIndexEntry] = Field(default_factory=dict)


class AssembledIndex(BaseModel):
    """The finished index and what assembling it had to work around.

    Attributes:
        index: The api_index to emit.
        collided: Names defined in more than one module, sorted.
        shadowed: How many definitions a bare-name key alone would have
            lost. Zero once module entries carry them, and reported so
            the producer learns their package has the shape rather than
            discovering it from a consumer.
    """

    model_config = ConfigDict(frozen=True)

    index: dict[str, ApiIndexEntry] = Field(default_factory=dict)
    collided: tuple[str, ...] = Field(default=())
    shadowed: int = Field(default=0)

    def describe_collisions(self) -> str:
        """The warning a producer sees, or empty when there is none.

        Returns:
            One line naming what collided and where it now lives.
        """
        if not self.collided:
            return ""
        shown = ", ".join(self.collided[:NAMES_SHOWN])
        if len(self.collided) > NAMES_SHOWN:
            shown = f"{shown}, and {len(self.collided) - NAMES_SHOWN} more"
        return (
            f"Note: {len(self.collided)} name(s) are defined in more than one "
            f"module ({shown}). The bare-name key keeps one definition each; "
            f"the other {self.shadowed} are reachable through the module "
            f"entries api_index now carries for them."
        )


def _module_key(import_name: str, dotted: str) -> str:
    """The api_index key a module entry answers to.

    The package-qualified spelling, which is how the standard's own
    `members` fixture writes it (`greetlib.formatting`). §5.4's example
    uses the package-relative form instead, and the key pattern admits
    both; qualified is chosen because it can never collide with a
    top-level definition's bare name.

    Args:
        import_name: The package's import name.
        dotted: The module path relative to it.

    Returns:
        `miri_py.features.generate.engine.builders.manifest_builder`, or the import name itself
        for the package's own `__init__.py`.
    """
    return f"{import_name}.{dotted}" if dotted else import_name


def assemble(
    contributions: list[ModuleContribution], import_name: str
) -> AssembledIndex:
    """Build one `api_index` from every module's definitions.

    Args:
        contributions: One per described module, in file order.
        import_name: The package's import name, which qualifies the
            module keys.

    Returns:
        The index, plus what collided while building it.
    """
    counts: Counter[str] = Counter()
    for contribution in contributions:
        counts.update(contribution.entries.keys())
    collided = tuple(sorted(name for name, count in counts.items() if count > 1))

    index: dict[str, ApiIndexEntry] = {}
    for contribution in contributions:
        for name, entry in contribution.entries.items():
            index.setdefault(name, entry)

    colliding = frozenset(collided)
    for contribution in contributions:
        if not colliding & set(contribution.entries):
            continue
        key = _module_key(import_name, contribution.dotted)
        index[key] = ApiIndexEntry(
            type=ApiComponentType.MODULE,
            purpose=contribution.purpose or UNDOCUMENTED_MODULE.format(dotted=key),
            members=dict(contribution.entries),
        )
    return AssembledIndex(
        index=index,
        collided=collided,
        shadowed=sum(count - 1 for count in counts.values() if count > 1),
    )
