"""The identity of one definition, and the tables keyed by it.

A class is identified by its name AND the file it is defined in. Every
defect in this package's history is a version of forgetting the second
half: a name-keyed pass handed one class its namesake's constructor
(X1), a name-keyed cycle guard stopped an ancestry at the first of two
same-named classes (Y2), a name-keyed base lookup gave a class the
fields of a namesake's base (W3).

Those were fixed by carrying `(name, file)` pairs. The pair was a bare
`tuple[str, str]`, which types a swap of the two as correct and reads
as nothing at the call site. `Site` names it instead, and the three
tables below name what they map it to, so a signature says which way
round the key goes rather than leaving the reader to infer it from a
variable name.
"""

from __future__ import annotations

from typing import NamedTuple


class Site(NamedTuple):
    """One definition: a qualified name, and the file declaring it.

    A `NamedTuple` rather than a frozen dataclass because this is a
    dictionary key, is unpacked in most of its uses, and is compared
    for equality constantly. It is still a distinct type to mypy, so
    a bare pair is not assignable to it and the two fields cannot be
    passed the wrong way round.

    Attributes:
        name: The definition's qualified name. A nested class carries
            its owner, `Outer.Inner`, since that is the name the
            source reaches it by.
        file: The package-relative module path, or "" where the scan
            could not place it.
    """

    name: str
    file: str

    def unplaced(self) -> bool:
        """Whether the scan failed to say which file this is in.

        Returns:
            True when the file is empty.
        """
        return not self.file
