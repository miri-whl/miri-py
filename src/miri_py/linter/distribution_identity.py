"""The name and version a dist-info directory declares.

Split out of `wheel_discovery`, which crossed the ~700-line cap when its
`tuple[str, str]` became `DistributionIdentity`. `wheel_discovery`
re-exports the public names, so existing imports keep working.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from ..constants.metadata import DIST_INFO_SUFFIX

# The two METADATA fields this reads. They were sliced off by a
# hardcoded `line[5:]` and `line[8:]` — the lengths of the field names,
# written as numbers.
NAME_FIELD: Final[str] = "Name:"
VERSION_FIELD: Final[str] = "Version:"

# A dist-info directory is named `<name>-<version>.dist-info`, and a
# version starts with a digit.
_NAME_AND_VERSION: Final[re.Pattern[str]] = re.compile(
    r"^(?P<name>.+)-(?P<version>[0-9].*)$"
)


@dataclass(frozen=True)
class DistributionIdentity:
    """The name and version a distribution declares.

    Was `tuple[str, str]` at four sites, two of them in another module,
    and every caller unpacked it positionally: a swap type-checks and
    reports the version as the name.

    Attributes:
        name: The distribution name, as declared.
        version: Its version, as declared.
    """

    name: str
    version: str


def metadata_identity(metadata_file: Path) -> DistributionIdentity | None:
    """The name and version a METADATA file declares.

    The loop this replaces returned as soon as it saw `Version:`, using
    whatever `name` held — so a METADATA listing `Version:` before
    `Name:` raised UnboundLocalError, which the surrounding
    `except (OSError, UnicodeDecodeError)` did not catch. Field order is
    not fixed by the spec.

    Args:
        metadata_file: The METADATA file to read.

    Returns:
        Its name and version, or None when the file is unreadable or
        does not declare both.
    """
    try:
        text = metadata_file.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None

    name = ""
    version = ""
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if line.startswith(NAME_FIELD):
            name = line.removeprefix(NAME_FIELD).strip()
        elif line.startswith(VERSION_FIELD):
            version = line.removeprefix(VERSION_FIELD).strip()
        if name and version:
            return DistributionIdentity(name=name, version=version)

    return None


def identity_from_directory_name(
    dist_info_dir: Path,
) -> DistributionIdentity | None:
    """The name and version a dist-info directory's name declares.

    Args:
        dist_info_dir: The directory.

    Returns:
        Its name and version, or None when the name does not parse.
    """
    stem = dist_info_dir.name.removesuffix(DIST_INFO_SUFFIX)
    match = _NAME_AND_VERSION.match(stem)
    if not match:
        return None
    return DistributionIdentity(
        name=match.group("name"), version=match.group("version")
    )
