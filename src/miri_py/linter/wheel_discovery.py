"""Wheel discovery engine for finding wheel files associated with installed packages."""

import logging
import re
import subprocess
from dataclasses import dataclass, replace
from enum import StrEnum
from pathlib import Path
from typing import Final

from ..constants.files import DistInfoFile
from ..constants.validation import PIP_CACHE_DIR_COMMAND
from ..core.naming import normalize_name
from .constants.messages import (
    INFO_WHEEL_DISCOVERY_START,
    INFO_WHEEL_DOWNLOAD_START,
    INFO_WHEEL_DOWNLOAD_SUCCESS,
    INFO_WHEEL_FOUND_CACHE,
    INFO_WHEEL_NOT_FOUND,
)
from .discovery_policy import WheelDiscoverySummary
from .wheel_path import WHEEL_SUFFIX

METADATA_FILENAME: Final[str] = DistInfoFile.METADATA.value
DIST_INFO_SUFFIX: Final[str] = ".dist-info"

# RECORD lists one archive member per line as `path,hash,size`.
# pip nests cached wheels under this subdirectory.
PIP_WHEELS_SUBDIR: Final[str] = "wheels"

# How a wheel is fetched when it is not on the machine.
PIP_DOWNLOAD_COMMAND: Final[tuple[str, ...]] = (
    "pip",
    "download",
    "--only-binary=:all:",
    "--no-deps",
)
PIP_DEST_FLAG: Final[str] = "--dest"
DOWNLOAD_TIMEOUT_SECONDS: Final[int] = 60

MIRI_CACHE_PARENT: Final[str] = ".cache"
MIRI_WHEEL_CACHE_NAME: Final[str] = "miri-wheels"

# How long to wait for `pip cache dir` to answer.
PIP_CACHE_TIMEOUT_SECONDS: Final[int] = 10


class WheelSource(StrEnum):
    """Where the wheel under analysis came from.

    A closed set, written as four literals across three modules — and
    the console matched a fifth spelling. `_find_in_pip_cache` emits
    `downloaded`, `enhanced_console` matched `download`, so the
    "Downloaded from PyPI" line has never once printed; the same is
    true of `dist-info`, which the console has no branch for at all.

    Attributes:
        icon: The glyph the console prints beside it.
        description: What the console says about it.
    """

    icon: str
    description: str

    PROVIDED = ("provided", "📁", "Direct wheel file provided")
    CACHE = ("cache", "💾", "Found in pip cache")
    DOWNLOADED = ("downloaded", "⬇️ ", "Downloaded from PyPI")
    DIST_INFO = ("dist-info", "📦", "Located from installed dist-info")

    def __new__(cls, value: str, icon: str, description: str) -> "WheelSource":
        """Attach the console wording to the member.

        Args:
            value: The wire value, which is what gets stored.
            icon: The glyph beside it.
            description: What the console says.

        Returns:
            The member.
        """
        member = str.__new__(cls, value)
        member._value_ = value
        member.icon = icon
        member.description = description
        return member

    @classmethod
    def named(cls, value: str) -> "WheelSource | None":
        """The member for a stored value, if it names one.

        Args:
            value: What was recorded.

        Returns:
            Its member, or None for a value outside the set.
        """
        return next((member for member in cls if member.value == value), None)


RECORD_FILENAME: Final[str] = DistInfoFile.RECORD.value
RECORD_FIELD_SEPARATOR: Final[str] = ","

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


def _metadata_identity(metadata_file: Path) -> tuple[str, str] | None:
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
            return name, version

    return None


def _identity_from_directory_name(dist_info_dir: Path) -> tuple[str, str] | None:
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
    return match.group("name"), match.group("version")


@dataclass(frozen=True)
class WheelDiscoveryResult:
    """Result of wheel discovery operation.

    Frozen, and `source` names its enum. The field was `str | None` with
    `# a WheelSource value` beside it, while `WheelSource` is declared
    in this same module — so the one thing that knew the set was a
    comment, and the three producers below were trusted to spell its
    members right by hand.

    Attributes:
        wheel_path: Where the wheel is, when one was found.
        source: How it was obtained.
        package_name: The distribution being looked for.
        package_version: The version being looked for.
        error: Why discovery failed, when it did.
        cleanup_needed: Whether the caller must delete a temporary file.
        dist_info_missing: Whether the installed distribution had no
            `.dist-info` directory, which the console flags.
        dist_info_path: That directory, when it was found.
    """

    wheel_path: Path | None = None
    source: WheelSource | None = None
    package_name: str | None = None
    package_version: str | None = None
    error: str | None = None
    cleanup_needed: bool = False
    dist_info_missing: bool = False
    dist_info_path: Path | None = None

    def summary(self) -> WheelDiscoverySummary:
        """The subset the standard result carries for reporting.

        `ProvidedWheel` already produced one of these. Both records were
        assigned to the same field while it was typed as a loose dict, so
        it held two different shapes depending on which path ran.

        Returns:
            The reporting summary.
        """
        return WheelDiscoverySummary(
            wheel_path=str(self.wheel_path or ""),
            source=self.source or "",
            package_name=self.package_name or "",
            package_version=self.package_version or "",
            dist_info_missing=bool(self.dist_info_missing),
            dist_info_path=str(self.dist_info_path or ""),
        )


class WheelDiscoveryEngine:
    """Finds wheel files for installed packages using multiple discovery strategies."""

    def __init__(self, logger: logging.Logger | None = None) -> None:
        """Initialize the wheel discovery engine.

        Args:
            logger: Optional logger for discovery operations
        """
        self.logger = logger or logging.getLogger(__name__)
        self._pip_cache_dir: Path | None = None

    def find_wheel_for_package(
        self,
        package_path: Path,
        download_if_missing: bool = False,
        cache_dir: Path | None = None,
    ) -> WheelDiscoveryResult:
        """Find wheel file for an installed package.

        Args:
            package_path: Path to the installed package directory
            download_if_missing: Whether to download wheel if not found locally
            cache_dir: Custom cache directory for downloaded wheels

        Returns:
            WheelDiscoveryResult with wheel location and metadata
        """
        self.logger.info(INFO_WHEEL_DISCOVERY_START.format(path=package_path))

        # Extract package info from the path
        package_info = self._extract_package_info(package_path)
        if not package_info:
            # Check if this is due to missing .dist-info (RED FLAG)
            dist_info_missing = self._check_dist_info_missing(package_path)
            return WheelDiscoveryResult(
                error="Could not extract package name and version from path",
                dist_info_missing=dist_info_missing,
            )

        package_name, package_version = package_info

        # Find the dist-info directory for metadata tracking
        dist_info_path = self._find_dist_info_path(package_path)
        dist_info_missing = dist_info_path is None

        # Strategy 1: Check pip cache
        wheel_path = self._find_in_pip_cache(package_name, package_version)
        if wheel_path:
            self.logger.info(INFO_WHEEL_FOUND_CACHE.format(path=wheel_path))
            return WheelDiscoveryResult(
                wheel_path=wheel_path,
                source=WheelSource.CACHE,
                package_name=package_name,
                package_version=package_version,
                dist_info_missing=dist_info_missing,
                dist_info_path=dist_info_path,
            )

        # Strategy 2: Check dist-info for installation records
        wheel_path = self._find_in_dist_info(
            package_path, package_name, package_version
        )
        if wheel_path:
            return WheelDiscoveryResult(
                wheel_path=wheel_path,
                source=WheelSource.DIST_INFO,
                package_name=package_name,
                package_version=package_version,
                dist_info_missing=dist_info_missing,
                dist_info_path=dist_info_path,
            )

        self.logger.info(INFO_WHEEL_NOT_FOUND.format(package=package_name))

        # Strategy 3: Download if requested
        if download_if_missing:
            # The download knows nothing about the dist-info probe that
            # ran before it, so what it found is carried over rather
            # than patched in afterwards.
            return replace(
                self._download_wheel(package_name, package_version, cache_dir),
                dist_info_missing=dist_info_missing,
                dist_info_path=dist_info_path,
            )

        return WheelDiscoveryResult(
            package_name=package_name,
            package_version=package_version,
            error="Wheel not found in cache or dist-info",
            dist_info_missing=dist_info_missing,
            dist_info_path=dist_info_path,
        )

    def _extract_package_info(self, package_path: Path) -> tuple[str, str] | None:
        """Extract package name and version from the package path.

        Args:
            package_path: Path to the installed package.

        Returns:
            Its name and version, or None when neither the METADATA nor
            the directory name yields them.
        """
        dist_info_dir = self._dist_info_for(package_path)
        if dist_info_dir is None:
            return None

        from_metadata = _metadata_identity(dist_info_dir / METADATA_FILENAME)
        if from_metadata is not None:
            return from_metadata

        return _identity_from_directory_name(dist_info_dir)

    def _dist_info_for(self, package_path: Path) -> Path | None:
        """The dist-info directory describing a package.

        Args:
            package_path: An installed package, or a dist-info directory.

        Returns:
            The directory, or None when none matches.
        """
        if package_path.name.endswith(DIST_INFO_SUFFIX):
            return package_path

        site_packages = package_path.parent
        package_name = package_path.name

        for candidate in (package_name, normalize_name(package_name)):
            found = sorted(site_packages.glob(f"{candidate}-*{DIST_INFO_SUFFIX}"))
            if found:
                return found[0]

        # Last resort: a dist-info whose RECORD mentions this package.
        for dist_info in sorted(site_packages.glob(f"*{DIST_INFO_SUFFIX}")):
            if self._package_in_dist_info(package_name, dist_info):
                return dist_info

        return None

    def _package_in_dist_info(self, package_name: str, dist_info_dir: Path) -> bool:
        """Check if a package is mentioned in a .dist-info RECORD file.

        Args:
            package_name: Name of the package to search for
            dist_info_dir: Path to the .dist-info directory

        Returns:
            True if package is found in RECORD file
        """
        record_file = dist_info_dir / RECORD_FILENAME
        if not record_file.exists():
            return False

        try:
            lines = record_file.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError):
            return False

        return any(
            _record_path(line).startswith(f"{package_name}/")
            or _record_path(line) == package_name
            for line in lines
        )

    def _check_dist_info_missing(self, package_path: Path) -> bool:
        """Check if .dist-info directory is missing for a package (RED FLAG).

        Args:
            package_path: Path to the installed package

        Returns:
            True if .dist-info is missing (indicating improper installation)
        """
        if package_path.name.endswith(".dist-info"):
            # Already a .dist-info directory
            return False

        site_packages = package_path.parent
        package_name = package_path.name

        # Look for any matching .dist-info directory
        patterns = [
            f"{package_name}-*.dist-info",
            f"{package_name.replace('_', '-')}-*.dist-info",
            f"{package_name.replace('-', '_')}-*.dist-info",
        ]

        for pattern in patterns:
            if list(site_packages.glob(pattern)):
                return False

        # Check if package appears in any .dist-info RECORD file
        for dist_info in site_packages.glob("*.dist-info"):
            if self._package_in_dist_info(package_name, dist_info):
                return False

        # No .dist-info found - RED FLAG!
        return True

    def _find_dist_info_path(self, package_path: Path) -> Path | None:
        """Find the .dist-info directory path for a package.

        Args:
            package_path: Path to the installed package

        Returns:
            Path to .dist-info directory if found
        """
        if package_path.name.endswith(".dist-info"):
            return package_path

        site_packages = package_path.parent
        package_name = package_path.name

        # Try different naming patterns
        patterns = [
            f"{package_name}-*.dist-info",
            f"{package_name.replace('_', '-')}-*.dist-info",
            f"{package_name.replace('-', '_')}-*.dist-info",
        ]

        for pattern in patterns:
            matches = list(site_packages.glob(pattern))
            if matches:
                return matches[0]

        # Check if package appears in any .dist-info RECORD file
        for dist_info in site_packages.glob("*.dist-info"):
            if self._package_in_dist_info(package_name, dist_info):
                return dist_info

        return None

    def _find_in_pip_cache(
        self, package_name: str, package_version: str
    ) -> Path | None:
        """Find wheel in pip cache directory.

        Args:
            package_name: Name of the package
            package_version: Version of the package

        Returns:
            Path to wheel file if found, None otherwise
        """
        cache_dir = self._pip_cache_directory()
        if cache_dir is None:
            return None

        wheels_dir = cache_dir / PIP_WHEELS_SUBDIR
        if not wheels_dir.exists():
            return None

        # pip nests cached wheels under hash-named directories, so this
        # search is recursive.
        return _first_matching_wheel(
            wheels_dir,
            _wheel_name_patterns(package_name, package_version),
            recursive=True,
        )

    def _pip_cache_directory(self) -> Path | None:
        """Where pip keeps its cache, asked once per discovery.

        Returns:
            The directory, or None when pip will not say or it does not
            exist.
        """
        if self._pip_cache_dir and self._pip_cache_dir.exists():
            return self._pip_cache_dir

        try:
            result = subprocess.run(
                list(PIP_CACHE_DIR_COMMAND),
                capture_output=True,
                text=True,
                timeout=PIP_CACHE_TIMEOUT_SECONDS,
            )
        except (subprocess.TimeoutExpired, subprocess.SubprocessError, OSError):
            return None

        if result.returncode != 0:
            return None

        self._pip_cache_dir = Path(result.stdout.strip())
        return self._pip_cache_dir if self._pip_cache_dir.exists() else None

    def _find_in_dist_info(
        self, package_path: Path, package_name: str, package_version: str
    ) -> Path | None:
        """Check dist-info directory for wheel installation records.

        Args:
            package_path: Path to the installed package
            package_name: Name of the package
            package_version: Version of the package

        Returns:
            Path to wheel file if found, None otherwise
        """
        # This is a placeholder - in practice, dist-info RECORD files
        # don't typically contain the original wheel path
        # This could be extended to check for custom installation records
        return None

    def _download_wheel(
        self, package_name: str, package_version: str, cache_dir: Path | None = None
    ) -> WheelDiscoveryResult:
        """Download wheel file from PyPI.

        Args:
            package_name: Name of the package
            package_version: Version of the package
            cache_dir: Directory to store downloaded wheel

        Returns:
            WheelDiscoveryResult with download information
        """
        self.logger.info(
            INFO_WHEEL_DOWNLOAD_START.format(
                package=package_name, version=package_version
            )
        )

        target = cache_dir or _default_wheel_cache_dir()
        target.mkdir(parents=True, exist_ok=True)

        def failure(reason: str) -> WheelDiscoveryResult:
            return WheelDiscoveryResult(
                package_name=package_name,
                package_version=package_version,
                error=reason,
            )

        try:
            result = subprocess.run(
                [
                    *PIP_DOWNLOAD_COMMAND,
                    PIP_DEST_FLAG,
                    str(target),
                    f"{package_name}=={package_version}",
                ],
                capture_output=True,
                text=True,
                timeout=DOWNLOAD_TIMEOUT_SECONDS,
            )
        except (
            subprocess.TimeoutExpired,
            subprocess.SubprocessError,
            OSError,
        ) as error:
            return failure(f"Download error: {error}")

        if result.returncode != 0:
            return failure(f"Download failed: {result.stderr}")

        downloaded = _first_matching_wheel(
            target, _wheel_name_patterns(package_name, package_version), recursive=False
        )
        if downloaded is None:
            return failure("Downloaded wheel file not found")

        self.logger.info(INFO_WHEEL_DOWNLOAD_SUCCESS.format(path=downloaded))
        return WheelDiscoveryResult(
            wheel_path=downloaded,
            source=WheelSource.DOWNLOADED,
            package_name=package_name,
            package_version=package_version,
            cleanup_needed=True,
        )

    def cleanup_wheel(self, discovery_result: WheelDiscoveryResult) -> bool:
        """Clean up a downloaded wheel file.

        Args:
            discovery_result: Result from wheel discovery

        Returns:
            True if cleanup was successful or not needed
        """
        if not discovery_result.cleanup_needed or not discovery_result.wheel_path:
            return True

        try:
            if discovery_result.wheel_path.exists():
                discovery_result.wheel_path.unlink()
            return True
        except OSError:
            return False


def _record_path(line: str) -> str:
    """The archive path one RECORD line names.

    RECORD is `path,hash,size`; a line with no comma names nothing.

    Args:
        line: One line of the file.

    Returns:
        The path, or an empty string for a blank or malformed line.
    """
    stripped = line.strip()
    if RECORD_FIELD_SEPARATOR not in stripped:
        return ""
    return stripped.split(RECORD_FIELD_SEPARATOR)[0]


def _wheel_name_patterns(package_name: str, package_version: str) -> tuple[str, ...]:
    """The filenames a wheel for this release might carry.

    A distribution is written with either separator, so all three
    spellings are tried. These were built twice — once for the cache
    search and once for the download — and the two copies would have to
    be changed together.

    Args:
        package_name: The distribution name.
        package_version: Its version.

    Returns:
        The glob patterns to try, in order.
    """
    return (
        f"{package_name}-{package_version}-*{WHEEL_SUFFIX}",
        f"{package_name.replace('-', '_')}-{package_version}-*{WHEEL_SUFFIX}",
        f"{package_name.replace('_', '-')}-{package_version}-*{WHEEL_SUFFIX}",
    )


def _first_matching_wheel(
    directory: Path, patterns: tuple[str, ...], *, recursive: bool
) -> Path | None:
    """The first wheel in a directory matching any of several patterns.

    Args:
        directory: Where to look.
        patterns: The globs to try, in order.
        recursive: Whether to descend into subdirectories.

    Returns:
        The first match, or None when there is none or the directory
        cannot be read.
    """
    search = directory.rglob if recursive else directory.glob
    try:
        return next(
            (
                found
                for pattern in patterns
                for found in search(pattern)
                if found.is_file()
            ),
            None,
        )
    except OSError:
        return None


def _default_wheel_cache_dir() -> Path:
    """Where downloaded wheels are kept when no directory is given.

    Returns:
        The default cache directory, resolved against the user home at
        call time rather than at import.
    """
    return Path.home() / MIRI_CACHE_PARENT / MIRI_WHEEL_CACHE_NAME
