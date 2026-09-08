"""A wheel's contents, read once and asked rather than walked.

Twenty-two of the twenty-six structural checks opened the wheel
themselves: `try` / `with zipfile.ZipFile(...)` / `namelist()` / re-derive
the `.dist-info/` directory / `except zipfile.BadZipFile`. That preamble
is three levels of nesting before a check begins, which is why the
methods reached depth 11 — the nesting was never about the checks, it was
about getting to them.

Each of those was also a place to disagree. Nine methods re-found
`.dist-info/` by scanning for a suffix; five re-parsed RECORD by hand,
with different notions of what a malformed row is.

So the archive is a value object: opened once, asked for what a check
needs. A check that asks cannot mis-locate the `.dist-info` directory,
because it never locates it.
"""

from __future__ import annotations

import zipfile
from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

DIST_INFO_SUFFIX: Final[str] = ".dist-info/"
DATA_SUFFIX: Final[str] = ".data/"
RECORD_NAME: Final[str] = "RECORD"
SHA256_PREFIX: Final[str] = "sha256="

# A RECORD row is `path,hash,size`. Rows with fewer fields are malformed;
# the checks disagreed about that, some accepting two fields and some
# requiring three.
RECORD_FIELDS: Final[int] = 3


class RecordRow(BaseModel):
    """One parsed line of a RECORD file.

    Attributes:
        line_number: 1-based, for reporting.
        path: The archive member this row is about.
        checksum: The hash field, verbatim — `sha256=…`, or empty.
        size: The size field, verbatim; not coerced, because a
            non-numeric value is itself a finding.
        malformed: Whether the row had too few comma-separated fields.
    """

    model_config = ConfigDict(frozen=True)

    line_number: int = Field(default=0)
    path: str = Field(default="")
    checksum: str = Field(default="")
    size: str = Field(default="")
    malformed: bool = Field(default=False)

    @property
    def is_the_record_itself(self) -> bool:
        """Whether this row describes the RECORD file.

        RECORD cannot contain its own hash, so the spec leaves both the
        hash and size fields empty for it.

        Returns:
            True when the row's path is a RECORD file.
        """
        return self.path.endswith("/" + RECORD_NAME) or self.path == RECORD_NAME

    @property
    def has_sha256(self) -> bool:
        """Whether the checksum is a sha256 digest.

        Returns:
            True when the checksum carries the sha256 prefix.
        """
        return self.checksum.startswith(SHA256_PREFIX)


class WheelArchive(BaseModel):
    """What a wheel contains, for checks to interrogate.

    Attributes:
        path: Where the wheel was read from.
        names: Every archive member, in archive order.
        sizes: Member name to uncompressed size.
        texts: Decoded text of the members a check asked to read.
        readable: Whether the archive opened at all.
    """

    model_config = ConfigDict(frozen=True)

    path: Path = Field(default_factory=Path)
    names: tuple[str, ...] = Field(default=())
    sizes: dict[str, int] = Field(default_factory=dict)
    texts: dict[str, str] = Field(default_factory=dict)
    readable: bool = Field(default=False)

    @classmethod
    def read(cls, path: Path) -> WheelArchive:
        """Open a wheel and take everything a check might ask for.

        Reads member text eagerly for the small metadata files only —
        a check needs RECORD and entry_points, never the package's
        source.

        Args:
            path: The wheel file.

        Returns:
            The archive. An unreadable wheel yields one with
            `readable` false rather than raising, so callers branch on a
            value instead of repeating a `try`.
        """
        try:
            with zipfile.ZipFile(path, "r") as archive:
                names = tuple(archive.namelist())
                sizes = {info.filename: info.file_size for info in archive.infolist()}
                texts: dict[str, str] = {}
                for name in names:
                    if name.endswith("/") or DIST_INFO_SUFFIX[:-1] not in name:
                        continue
                    try:
                        texts[name] = archive.read(name).decode("utf-8")
                    except (KeyError, UnicodeDecodeError, OSError):
                        continue
        except (zipfile.BadZipFile, OSError):
            return cls(path=path, readable=False)

        return cls(path=path, names=names, sizes=sizes, texts=texts, readable=True)

    def dist_info_dirs(self) -> tuple[str, ...]:
        """Every `.dist-info/` directory the archive declares.

        Returns:
            The directory names, including the trailing separator. More
            than one is itself a defect, which is why this returns all of
            them rather than the first.
        """
        return tuple(name for name in self.names if name.endswith(DIST_INFO_SUFFIX))

    def dist_info_dir(self) -> str:
        """The `.dist-info/` directory, or empty when there is none.

        Returns:
            The first declared directory. Nine checks re-derived this by
            scanning for the suffix; one place to be wrong is better than
            nine.
        """
        found = self.dist_info_dirs()
        return found[0] if found else ""

    def data_dirs(self) -> tuple[str, ...]:
        """Every `.data/` directory the archive declares.

        Returns:
            The directory names, including the trailing separator.
        """
        return tuple(name for name in self.names if name.endswith(DATA_SUFFIX))

    def has(self, name: str) -> bool:
        """Whether a member exists.

        Args:
            name: The full archive member name.

        Returns:
            True when present.
        """
        return name in self.names

    def dist_info_file(self, filename: str) -> str:
        """The full member name of a file inside `.dist-info/`.

        Args:
            filename: The bare filename, e.g. `RECORD`.

        Returns:
            The full member name, or empty when there is no `.dist-info`.
        """
        directory = self.dist_info_dir()
        return directory + filename if directory else ""

    def text_of(self, name: str) -> str:
        """The decoded text of a metadata member.

        Args:
            name: The full archive member name.

        Returns:
            The text, or empty when the member is absent or was not
            decodable. Both cases mean the same thing to a check: there
            is nothing here to read.
        """
        return self.texts.get(name, "")

    def members_under(self, prefix: str) -> tuple[str, ...]:
        """Members below a directory, the directory entry excluded.

        Args:
            prefix: The directory name, including its separator.

        Returns:
            The member names.
        """
        return tuple(
            name
            for name in self.names
            if name.startswith(prefix) and name != prefix and not name.endswith("/")
        )

    def record_rows(self) -> tuple[RecordRow, ...]:
        """RECORD, parsed once.

        Five checks parsed this by hand and disagreed about what a
        malformed row is. Parsing here means they agree by construction
        and each decides only what to *report*.

        Returns:
            One row per non-blank line. An absent RECORD yields no rows,
            which is not the same as an empty one — ask `has` for that.
        """
        text = self.text_of(self.dist_info_file(RECORD_NAME))
        rows: list[RecordRow] = []
        for number, line in enumerate(text.splitlines(), start=1):
            if not line.strip():
                continue
            fields = line.split(",")
            rows.append(
                RecordRow(
                    line_number=number,
                    path=fields[0] if fields else "",
                    checksum=fields[1] if len(fields) > 1 else "",
                    size=fields[2] if len(fields) > 2 else "",
                    malformed=len(fields) < RECORD_FIELDS,
                )
            )
        return tuple(rows)

    def python_members(self) -> tuple[str, ...]:
        """Every `.py` member.

        Returns:
            The member names.
        """
        return tuple(name for name in self.names if name.endswith(".py"))

    def total_size(self) -> int:
        """Uncompressed size of every member.

        Returns:
            The total in bytes.
        """
        return sum(self.sizes.values())
