"""Wheel discovery strategies for finding wheels for installed packages."""

import subprocess
import tempfile
from abc import ABC, abstractmethod
from pathlib import Path

from ...constants.validation import PIP_CACHE_DIR_COMMAND
from .models import (
    DiscoveryStrategy,
    DistInfoFacts,
    DownloadFacts,
    PackageIdentifier,
    PipCacheFacts,
    WheelDiscoveryResult,
    WheelDiscoveryStatus,
)


def _read_or(path: Path, missing: str | None, strip: bool = False) -> str | None:
    """A file's text, or a stand-in when it cannot be read.

    Args:
        path: The file.
        missing: What to answer when it exists but will not read.
        strip: Whether to strip surrounding whitespace.

    Returns:
        The text, `missing` on a read failure, or None when the file is
        not there at all.
    """
    if not path.exists():
        return None
    try:
        text = path.read_text()
    except (OSError, UnicodeDecodeError):
        return missing
    return text.strip() if strip else text


class BaseDiscoveryStrategy(ABC):
    """Base class for wheel discovery strategies."""

    @abstractmethod
    def discover_wheel(self, package: PackageIdentifier) -> WheelDiscoveryResult:
        """Attempt to find wheel for given package.

        Args:
            package: Package identifier information

        Returns:
            Discovery result with wheel path if found
        """
        pass


class PipCacheStrategy(BaseDiscoveryStrategy):
    """Find wheels in pip cache directory."""

    def __init__(self, cache_dir: Path | None = None) -> None:
        """Initialize pip cache strategy.

        Args:
            cache_dir: Custom cache directory, auto-detected if None
        """
        self.cache_dir = cache_dir or self._get_pip_cache_dir()

    def _get_pip_cache_dir(self) -> Path | None:
        """Get pip cache directory from pip configuration."""
        try:
            result = subprocess.run(
                list(PIP_CACHE_DIR_COMMAND), capture_output=True, text=True, check=True
            )
            return Path(result.stdout.strip())
        except (subprocess.CalledProcessError, FileNotFoundError):
            return None

    def discover_wheel(self, package: PackageIdentifier) -> WheelDiscoveryResult:
        """Find wheel in pip cache.

        The pip cache stores wheels in a hash-based directory structure:
        ~/.cache/pip/wheels/{hash1}/{hash2}/.../{package}-{version}-{tags}.whl

        Args:
            package: Package identifier

        Returns:
            Discovery result
        """
        if not self.cache_dir or not self.cache_dir.exists():
            return WheelDiscoveryResult(
                status=WheelDiscoveryStatus.NOT_FOUND,
                error_message="Pip cache directory not found",
            )

        wheels_dir = self.cache_dir / "wheels"
        if not wheels_dir.exists():
            return WheelDiscoveryResult(
                status=WheelDiscoveryStatus.NOT_FOUND,
                error_message="No wheels directory in pip cache",
            )

        # Search for wheel files matching the package
        matching_wheels = self._find_matching_wheels(wheels_dir, package)

        if not matching_wheels:
            return WheelDiscoveryResult(
                status=WheelDiscoveryStatus.NOT_FOUND,
                error_message=f"No wheel found in cache for {package.name}",
            )

        # Return the best match (most recent or exact version match)
        best_wheel = self._select_best_wheel(matching_wheels, package)

        return WheelDiscoveryResult(
            status=WheelDiscoveryStatus.FOUND,
            wheel_path=best_wheel,
            strategy_used=DiscoveryStrategy.PIP_CACHE,
            pip_cache=PipCacheFacts(
                cache_dir=str(self.cache_dir),
                total_matches=len(matching_wheels),
                selected_wheel=str(best_wheel),
            ),
        )

    def _find_matching_wheels(
        self, wheels_dir: Path, package: PackageIdentifier
    ) -> list[Path]:
        """Find all wheel files that might match the package."""
        matching_wheels = []

        # Try multiple name variations for matching
        name_variations = [
            package.name.lower(),  # Original case
            package.name.lower().replace("_", "-"),  # Underscores to hyphens
            package.name.lower().replace("-", "_"),  # Hyphens to underscores
        ]

        # Remove duplicates while preserving order
        name_variations = list(dict.fromkeys(name_variations))

        # Search through all hash directories for matching wheels
        for wheel_file in wheels_dir.rglob("*.whl"):
            wheel_name = wheel_file.name.lower()

            # Check each name variation
            for name_variant in name_variations:
                if wheel_name.startswith(name_variant + "-"):
                    matching_wheels.append(wheel_file)
                    break  # Don't add the same wheel multiple times

        return matching_wheels

    def _select_best_wheel(
        self, wheels: list[Path], package: PackageIdentifier
    ) -> Path:
        """Select the best matching wheel from candidates.

        Priority:
        1. Exact version match if version is known
        2. Most recent file (by modification time)
        """
        if not wheels:
            raise ValueError("No wheels provided for selection")

        if len(wheels) == 1:
            return wheels[0]

        # If we have a specific version, try to find exact match
        if package.version:
            for wheel in wheels:
                if f"-{package.version}-" in wheel.name:
                    return wheel

        # Fall back to most recently modified wheel
        return max(wheels, key=lambda w: w.stat().st_mtime)


class DistInfoStrategy(BaseDiscoveryStrategy):
    """Extract wheel information from .dist-info directory."""

    def discover_wheel(self, package: PackageIdentifier) -> WheelDiscoveryResult:
        """Try to find wheel information in dist-info directory.

        The .dist-info directory may contain information about the original
        wheel file, though it typically doesn't have the wheel path itself.

        Args:
            package: Package identifier

        Returns:
            Discovery result (usually not found, but provides metadata)
        """
        if not package.dist_info_path or not package.dist_info_path.exists():
            return WheelDiscoveryResult(
                status=WheelDiscoveryStatus.NOT_FOUND,
                error_message="No .dist-info directory found",
            )

        return WheelDiscoveryResult(
            status=WheelDiscoveryStatus.NOT_FOUND,
            strategy_used=DiscoveryStrategy.DIST_INFO,
            dist_info=self._extract_dist_info_metadata(package.dist_info_path),
            error_message="Dist-info doesn't contain wheel path (as expected)",
        )

    def _extract_dist_info_metadata(self, dist_info_path: Path) -> DistInfoFacts:
        """What a .dist-info directory says about its distribution.

        Args:
            dist_info_path: The metadata directory.

        Returns:
            Its facts. A file that cannot be read leaves its field unset
            rather than absent — `installer` says "unknown" where the
            file exists but could not be read, which is what the
            swallowing `except` recorded.
        """
        return DistInfoFacts(
            dist_info_path=str(dist_info_path),
            files_present=tuple(
                entry.name for entry in sorted(dist_info_path.iterdir())
            ),
            installer=_read_or(dist_info_path / "INSTALLER", "unknown", strip=True),
            wheel_info=_read_or(dist_info_path / "WHEEL", None),
        )


class DownloadStrategy(BaseDiscoveryStrategy):
    """Download wheel from PyPI if not found locally."""

    def __init__(self, download_dir: Path | None = None) -> None:
        """Initialize download strategy.

        Args:
            download_dir: Directory to download wheels to
        """
        self.download_dir = download_dir or Path.home() / ".cache" / "miri-wheels"

    def discover_wheel(self, package: PackageIdentifier) -> WheelDiscoveryResult:
        """Download wheel from PyPI.

        Args:
            package: Package identifier

        Returns:
            Discovery result with downloaded wheel path
        """
        if not package.version:
            return WheelDiscoveryResult(
                status=WheelDiscoveryStatus.DOWNLOAD_FAILED,
                error_message="Cannot download without package version",
            )

        # Ensure download directory exists
        self.download_dir.mkdir(parents=True, exist_ok=True)

        try:
            # Use pip download to get the wheel
            downloaded_wheel = self._download_wheel(package)

            return WheelDiscoveryResult(
                status=WheelDiscoveryStatus.DOWNLOAD_SUCCESS,
                wheel_path=downloaded_wheel,
                strategy_used=DiscoveryStrategy.DOWNLOAD,
                download=DownloadFacts(
                    download_dir=str(self.download_dir),
                    package_spec=f"{package.name}=={package.version}",
                ),
            )

        except Exception as e:
            return WheelDiscoveryResult(
                status=WheelDiscoveryStatus.DOWNLOAD_FAILED,
                error_message=f"Download failed: {str(e)}",
            )

    def _download_wheel(self, package: PackageIdentifier) -> Path:
        """Download wheel using pip download."""
        package_spec = f"{package.name}=={package.version}"

        # Use temporary directory for download, then move to cache
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)

            # Run pip download
            result = subprocess.run(
                [
                    "pip",
                    "download",
                    "--only-binary=:all:",  # Only download wheels, no source dists
                    "--no-deps",  # Don't download dependencies
                    "--dest",
                    str(temp_path),
                    package_spec,
                ],
                capture_output=True,
                text=True,
                check=True,
            )

            # Find the downloaded wheel file
            wheel_files = list(temp_path.glob("*.whl"))
            if not wheel_files:
                raise RuntimeError(
                    f"No wheel file found after download: {result.stderr}"
                )

            if len(wheel_files) > 1:
                raise RuntimeError(
                    f"Multiple wheel files found: {[w.name for w in wheel_files]}"
                )

            downloaded_wheel = wheel_files[0]

            # Move to our cache directory
            final_path = self.download_dir / downloaded_wheel.name
            downloaded_wheel.rename(final_path)

            return final_path
