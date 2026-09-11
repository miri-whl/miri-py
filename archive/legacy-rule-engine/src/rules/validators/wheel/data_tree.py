"""The `.data/` layout, parsed once instead of ten times.

Every `.data` check re-derived this from the archive's flat member list:
six tested `".data/" in name`, five split on `"/"`, three rebuilt the set
of `.data` directories, three rebuilt the list of files inside them. Ten
methods, each spelling the same parse, each free to spell it differently.

They did. `_check_data_directory_structure` iterated *files* and reported
about *directories*, so a single invalid subdirectory holding three files
was reported three times — verified, then fixed by the shape below, where
a check that wants subdirectories asks for subdirectories.

PEP 427 §4 fixes the subdirectory names: a wheel's `<name>-<version>.data/`
may contain only `scripts`, `headers`, `data`, `purelib` and `platlib`,
each installed to a different scheme path.
"""

from __future__ import annotations

from typing import Final

from pydantic import BaseModel, ConfigDict, Field

DATA_MARKER: Final[str] = ".data/"

# PEP 427 §4. Declared here rather than at each call site: the list was a
# per-check config default, so two checks could disagree about what a
# valid subdirectory is.
VALID_SUBDIRECTORIES: Final[tuple[str, ...]] = (
    "scripts",
    "headers",
    "data",
    "purelib",
    "platlib",
)


class DataEntry(BaseModel):
    """One member inside a `.data/` directory.

    Attributes:
        name: The full archive member name.
        directory: The `.data/` directory it belongs to, separator
            included.
        subdirectory: The scheme directory directly under `.data/`, or
            empty for the `.data/` entry itself.
        is_directory: Whether the member is a directory entry rather than
            a file.
    """

    model_config = ConfigDict(frozen=True)

    name: str = Field(default="")
    directory: str = Field(default="")
    subdirectory: str = Field(default="")
    is_directory: bool = Field(default=False)

    @property
    def is_in_a_valid_subdirectory(self) -> bool:
        """Whether PEP 427 names this member's subdirectory.

        Returns:
            True when the subdirectory is one of the five, or when the
            member is the `.data/` entry itself, which names none.
        """
        return not self.subdirectory or self.subdirectory in VALID_SUBDIRECTORIES


class DataTree(BaseModel):
    """Every `.data/` member, grouped the ways the checks ask for.

    Attributes:
        entries: One per member under a `.data/` directory, in archive
            order.
    """

    model_config = ConfigDict(frozen=True)

    entries: tuple[DataEntry, ...] = Field(default=())

    @classmethod
    def of(cls, names: tuple[str, ...]) -> DataTree:
        """Parse the `.data/` layout from an archive's member names.

        Args:
            names: Every archive member.

        Returns:
            The tree. A wheel with no `.data/` directory yields an empty
            one, which is not a defect — most wheels have none.
        """
        entries: list[DataEntry] = []
        for name in names:
            if DATA_MARKER not in name:
                continue
            head, _, tail = name.partition(DATA_MARKER)
            entries.append(
                DataEntry(
                    name=name,
                    directory=head + DATA_MARKER,
                    subdirectory=tail.split("/", 1)[0] if tail else "",
                    is_directory=name.endswith("/"),
                )
            )
        return cls(entries=tuple(entries))

    @property
    def is_empty(self) -> bool:
        """Whether the wheel declares no `.data/` content at all.

        Returns:
            True when there is nothing to check.
        """
        return not self.entries

    def directories(self) -> tuple[str, ...]:
        """Every `.data/` directory, in first-seen order.

        Returns:
            The directory names. More than one is unusual but legal.
        """
        seen: dict[str, None] = {}
        for entry in self.entries:
            seen.setdefault(entry.directory, None)
        return tuple(seen)

    def subdirectories(self) -> tuple[str, ...]:
        """The distinct scheme subdirectories present, in first-seen order.

        Distinct is the point: a check reporting on subdirectories must
        report once per subdirectory, not once per file inside it.

        Returns:
            The subdirectory names, the `.data/` entry itself excluded.
        """
        seen: dict[str, None] = {}
        for entry in self.entries:
            if entry.subdirectory:
                seen.setdefault(entry.subdirectory, None)
        return tuple(seen)

    def invalid_subdirectories(self) -> tuple[str, ...]:
        """Subdirectories PEP 427 does not name.

        Returns:
            The offending names, each once.
        """
        return tuple(
            name for name in self.subdirectories() if name not in VALID_SUBDIRECTORIES
        )

    def files(self) -> tuple[DataEntry, ...]:
        """Every member that is a file rather than a directory entry.

        Returns:
            The file entries.
        """
        return tuple(entry for entry in self.entries if not entry.is_directory)

    def files_in(self, directory: str) -> tuple[DataEntry, ...]:
        """The files inside one `.data/` directory.

        Args:
            directory: The directory name, separator included.

        Returns:
            Its file entries.
        """
        return tuple(entry for entry in self.files() if entry.directory == directory)

    def empty_directories(self) -> tuple[str, ...]:
        """`.data/` directories declaring no files.

        Returns:
            The directory names. An empty one should be omitted from the
            wheel entirely.
        """
        return tuple(
            directory
            for directory in self.directories()
            if not self.files_in(directory)
        )

    def files_under(self, subdirectory: str) -> tuple[DataEntry, ...]:
        """The files in one scheme subdirectory, across every `.data/`.

        Args:
            subdirectory: The scheme name, e.g. `scripts`.

        Returns:
            Its file entries.
        """
        return tuple(
            entry for entry in self.files() if entry.subdirectory == subdirectory
        )
