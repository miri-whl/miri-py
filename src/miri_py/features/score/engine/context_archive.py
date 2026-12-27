"""The archive layer of the wheel context: members, dist-info and RECORD.

`WheelContext` is the single reader of the wheel, and this is the bottom
of it: opening the zip, listing its members, finding the one dist-info
directory and reading text out of either. Every other layer reads the
archive through these, so none of them opens the zip itself.
"""

from __future__ import annotations

import datetime
import hashlib
import zipfile
from functools import cached_property
from pathlib import Path

from ....constants.metadata import DIST_INFO_SUFFIX


class WheelArchive:
    """The archive members and dist-info files of one wheel, read lazily.

    Not used on its own: `WheelContext` binds `wheel_path` and builds the
    rest of its view on these readers.

    Attributes:
        wheel_path: The wheel archive to analyze.
    """

    wheel_path: Path

    @cached_property
    def archive(self) -> zipfile.ZipFile | None:
        """The open archive, or None when the file is not a readable zip."""
        try:
            return zipfile.ZipFile(self.wheel_path)
        except (zipfile.BadZipFile, OSError):
            return None

    @cached_property
    def sha256(self) -> str | None:
        """Lowercase hex SHA-256 of the wheel file's bytes.

        A score is a claim about one file, and a version string does not
        identify one: a wheel rebuilt from the same version is a
        different artifact. Read here, beside the one place the archive
        is opened, so the report has a single source for the digest.
        Cached, so the bytes are hashed once per context.

        Returns:
            The digest, or None when the file cannot be read.
        """
        try:
            with self.wheel_path.open("rb") as stream:
                return hashlib.file_digest(stream, hashlib.sha256).hexdigest()
        except OSError:
            return None

    @cached_property
    def names(self) -> list[str]:
        """All member names, empty when the archive is unreadable."""
        return self.archive.namelist() if self.archive else []

    def read_text(self, member: str) -> str | None:
        """Read one archive member as UTF-8 text.

        Args:
            member: Archive member path.

        Returns:
            The decoded content, or None when absent or undecodable.
        """
        if self.archive is None or member not in self.names:
            return None
        try:
            return self.archive.read(member).decode("utf-8")
        except (UnicodeDecodeError, KeyError):
            return None

    @cached_property
    def dist_info_dirs(self) -> list[str]:
        """Top-level *.dist-info directory names found in the archive."""
        found = {
            name.split("/", 1)[0]
            for name in self.names
            if name.split("/", 1)[0].endswith(DIST_INFO_SUFFIX)
        }
        return sorted(found)

    @cached_property
    def dist_info(self) -> str | None:
        """The single dist-info directory, or None when absent/ambiguous."""
        return self.dist_info_dirs[0] if len(self.dist_info_dirs) == 1 else None

    @cached_property
    def record_paths(self) -> set[str] | None:
        """Paths listed in RECORD, or None when RECORD is missing/unreadable."""
        if self.dist_info is None:
            return None
        text = self.read_text(f"{self.dist_info}/RECORD")
        if text is None:
            return None
        paths = set()
        for line in text.splitlines():
            if line.strip():
                paths.add(line.split(",", 1)[0])
        return paths

    def dist_info_text(self, basename: str) -> str | None:
        """Read a custom .dist-info member as text.

        Args:
            basename: The member basename inside the dist-info directory.

        Returns:
            The decoded content, or None when absent.
        """
        if self.dist_info is None:
            return None
        return self.read_text(f"{self.dist_info}/{basename}")

    @cached_property
    def newest_member_timestamp(self) -> datetime.datetime | None:
        """The newest zip member timestamp, as a naive UTC-ish datetime.

        Returns:
            The maximum member date_time; None for unreadable archives or
            for reproducible builds (all members share one fixed timestamp,
            e.g. SOURCE_DATE_EPOCH), where wall-clock comparison is
            meaningless. Zip timestamps carry no timezone; callers must
            apply tolerance.
        """
        if self.archive is None:
            return None
        stamps = set()
        for info in self.archive.infolist():
            try:
                stamps.add(datetime.datetime(*info.date_time))
            except ValueError:
                continue
        if not stamps:
            return None
        if len(stamps) == 1 and len(self.names) > 1:
            return None  # reproducible build: fixed timestamps
        return max(stamps)
