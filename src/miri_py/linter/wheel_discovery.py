"""Wheel discovery engine for finding wheel files associated with installed packages."""

import logging
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .constants.messages import (
    INFO_WHEEL_DISCOVERY_START,
    INFO_WHEEL_DOWNLOAD_START,
    INFO_WHEEL_DOWNLOAD_SUCCESS,
    INFO_WHEEL_FOUND_CACHE,
    INFO_WHEEL_NOT_FOUND,
)
from .discovery_policy import WheelDiscoverySummary


@dataclass
class WheelDiscoveryResult:
    """Result of wheel discovery operation."""

    wheel_path: Path | None = None
    source: str | None = None  # "cache", "downloaded", "provided"
    package_name: str | None = None
    package_version: str | None = None
    error: str | None = None
    cleanup_needed: bool = False
    dist_info_missing: bool = False  # RED FLAG: No .dist-info found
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
                source="cache",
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
                source="dist-info",
                package_name=package_name,
                package_version=package_version,
                dist_info_missing=dist_info_missing,
                dist_info_path=dist_info_path,
            )

        self.logger.info(INFO_WHEEL_NOT_FOUND.format(package=package_name))

        # Strategy 3: Download if requested
        if download_if_missing:
            result = self._download_wheel(package_name, package_version, cache_dir)
            result.dist_info_missing = dist_info_missing
            result.dist_info_path = dist_info_path
            return result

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
            package_path: Path to the installed package

        Returns:
            Tuple of (package_name, version) or None if not found
        """
        # Look for .dist-info directory in the same parent directory
        site_packages = package_path.parent

        # Handle both package directories and .dist-info directories
        if package_path.name.endswith(".dist-info"):
            dist_info_dir = package_path
        else:
            # Find corresponding .dist-info directory
            package_name = package_path.name
            dist_info_dirs = list(site_packages.glob(f"{package_name}-*.dist-info"))

            if not dist_info_dirs:
                # Try with underscores replaced with hyphens (common package naming)
                alt_name = package_name.replace("_", "-")
                dist_info_dirs = list(site_packages.glob(f"{alt_name}-*.dist-info"))

            if not dist_info_dirs:
                # Try finding any .dist-info that contains our package in RECORD
                for dist_info in site_packages.glob("*.dist-info"):
                    if self._package_in_dist_info(package_name, dist_info):
                        dist_info_dirs = [dist_info]
                        break

            if not dist_info_dirs:
                return None

            dist_info_dir = dist_info_dirs[0]

        # Try to get name and version from METADATA file first (more reliable)
        metadata_file = dist_info_dir / "METADATA"
        if metadata_file.exists():
            try:
                with open(metadata_file, encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if line.startswith("Name:"):
                            name = line[5:].strip()
                        elif line.startswith("Version:"):
                            version = line[8:].strip()
                            return name, version
            except (OSError, UnicodeDecodeError):
                pass

        # Fallback: Parse name and version from .dist-info directory name
        dist_info_name = dist_info_dir.name
        if dist_info_name.endswith(".dist-info"):
            name_version = dist_info_name[:-10]  # Remove '.dist-info'

            # Find the last hyphen that separates name from version
            # Version usually starts with a digit
            match = re.match(r"^(.+)-([0-9].*)$", name_version)
            if match:
                return match.group(1), match.group(2)

        return None

    def _package_in_dist_info(self, package_name: str, dist_info_dir: Path) -> bool:
        """Check if a package is mentioned in a .dist-info RECORD file.

        Args:
            package_name: Name of the package to search for
            dist_info_dir: Path to the .dist-info directory

        Returns:
            True if package is found in RECORD file
        """
        record_file = dist_info_dir / "RECORD"
        if not record_file.exists():
            return False

        try:
            with open(record_file, encoding="utf-8") as f:
                for line in f:
                    # RECORD format: path,hash,size
                    if line.strip() and "," in line:
                        file_path = line.split(",")[0]
                        if (
                            file_path.startswith(f"{package_name}/")
                            or file_path == f"{package_name}"
                        ):
                            return True
        except (OSError, UnicodeDecodeError):
            pass

        return False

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
        try:
            # Get pip cache directory
            if not self._pip_cache_dir:
                result = subprocess.run(
                    ["pip", "cache", "dir"], capture_output=True, text=True, timeout=10
                )
                if result.returncode == 0:
                    self._pip_cache_dir = Path(result.stdout.strip())
                else:
                    return None

            if not self._pip_cache_dir or not self._pip_cache_dir.exists():
                return None

            # Look for wheel in cache
            wheels_dir = self._pip_cache_dir / "wheels"
            if not wheels_dir.exists():
                return None

            # Search for matching wheel files
            # Pip cache uses subdirectories with hash names, so we need to search recursively
            wheel_patterns = [
                f"{package_name}-{package_version}-*.whl",
                f"{package_name.replace('-', '_')}-{package_version}-*.whl",
                f"{package_name.replace('_', '-')}-{package_version}-*.whl",
            ]

            for pattern in wheel_patterns:
                for wheel_file in wheels_dir.rglob(pattern):
                    if wheel_file.is_file():
                        return wheel_file

            return None

        except (subprocess.TimeoutExpired, subprocess.SubprocessError, OSError):
            return None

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

        if cache_dir is None:
            cache_dir = Path.home() / ".cache" / "miri-wheels"

        cache_dir.mkdir(parents=True, exist_ok=True)

        try:
            # Use pip download to get the wheel
            result = subprocess.run(
                [
                    "pip",
                    "download",
                    "--only-binary=:all:",
                    "--no-deps",
                    "--dest",
                    str(cache_dir),
                    f"{package_name}=={package_version}",
                ],
                capture_output=True,
                text=True,
                timeout=60,
            )

            if result.returncode != 0:
                return WheelDiscoveryResult(
                    package_name=package_name,
                    package_version=package_version,
                    error=f"Download failed: {result.stderr}",
                )

            # Find the downloaded wheel file
            wheel_patterns = [
                f"{package_name}-{package_version}-*.whl",
                f"{package_name.replace('-', '_')}-{package_version}-*.whl",
                f"{package_name.replace('_', '-')}-{package_version}-*.whl",
            ]

            for pattern in wheel_patterns:
                for wheel_file in cache_dir.glob(pattern):
                    if wheel_file.is_file():
                        self.logger.info(
                            INFO_WHEEL_DOWNLOAD_SUCCESS.format(path=wheel_file)
                        )
                        return WheelDiscoveryResult(
                            wheel_path=wheel_file,
                            source="downloaded",
                            package_name=package_name,
                            package_version=package_version,
                            cleanup_needed=True,
                        )

            return WheelDiscoveryResult(
                package_name=package_name,
                package_version=package_version,
                error="Downloaded wheel file not found",
            )

        except (subprocess.TimeoutExpired, subprocess.SubprocessError, OSError) as e:
            return WheelDiscoveryResult(
                package_name=package_name,
                package_version=package_version,
                error=f"Download error: {str(e)}",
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
