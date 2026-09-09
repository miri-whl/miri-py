"""Working out what kind of artifact is being linted.

Wheel, source tree, or installed distribution — and the name and version
that go with it. Split out of a 1275-line module: this is the step that
runs before any checking, and it answers a different question from the
validators it feeds.
"""

from __future__ import annotations

import logging
from pathlib import Path

from ..constants.files import PYPROJECT_TOML_FILENAME, SETUP_PY_FILENAME
from ..constants.validation import (
    PACKAGE_TYPE_INSTALLED,
    PACKAGE_TYPE_SOURCE,
    PACKAGE_TYPE_WHEEL,
)
from ..models.results import PackageInfo
from ..wheel_filename import WheelFilename
from ..wheel_path import is_readable_wheel

logger = logging.getLogger(__name__)


class PackageDetection:
    """Detecting what an artifact is."""

    def _detect_package_info(self, package_path: Path) -> PackageInfo:
        """Detect package information from path with enhanced type detection.

        Args:
            package_path: Path to package file or directory

        Returns:
            Package information with proper type classification
        """
        if is_readable_wheel(package_path):
            return self._detect_wheel_info(package_path)
        elif package_path.is_dir():
            # Enhanced directory type detection
            if self._is_installed_package(package_path):
                return self._detect_installed_package_info(package_path)
            elif self._is_development_source(package_path):
                return self._detect_source_info(package_path)
            else:
                # Fallback to basic source detection
                return self._detect_source_info(package_path)
        else:
            raise ValueError(f"Unsupported package format: {package_path}")

    def _detect_wheel_info(self, wheel_path: Path) -> PackageInfo:
        """Extract package information from wheel filename.

        Wheel filename format: {name}-{version}(-{build tag})?-{python tag}-{abi tag}-{platform tag}.whl

        Args:
            wheel_path: Path to wheel file

        Returns:
            Package information extracted from wheel
        """
        # The build-tag branch here read `if len(parts) > 5: version =
        # parts[1]` — assigning the value it already held. WheelFilename
        # handles the optional tag by position, which is the thing that
        # branch was reaching for.
        filename = WheelFilename.of(wheel_path)
        if filename is None:
            raise ValueError(f"Invalid wheel filename format: {wheel_path.name}")

        return PackageInfo(
            name=filename.distribution,
            version=filename.version,
            path=wheel_path,
            package_type=PACKAGE_TYPE_WHEEL,
            size_bytes=wheel_path.stat().st_size,
        )

    def _detect_installed_package_info(self, package_path: Path) -> PackageInfo:
        """Extract package information from installed package directory.

        Args:
            package_path: Path to installed package directory

        Returns:
            Package information for installed package
        """
        package_name = package_path.name
        package_version = "unknown"

        # Try to find .dist-info or .egg-info directory
        if package_path.parent.exists():
            for item in package_path.parent.iterdir():
                if item.is_dir() and (
                    item.name.endswith(".dist-info") or item.name.endswith(".egg-info")
                ):
                    # Parse package name and version from dist-info name
                    dist_name = item.name
                    if item.name.endswith(".dist-info"):
                        dist_name = dist_name[:-10]  # Remove .dist-info
                    elif item.name.endswith(".egg-info"):
                        dist_name = dist_name[:-9]  # Remove .egg-info

                    # Try to parse name-version format
                    parts = dist_name.split("-")
                    if len(parts) >= 2:
                        candidate_name = parts[0]
                        candidate_version = parts[1]

                        # Check if name matches (accounting for name normalization)
                        normalized_package = package_name.replace("-", "_").lower()
                        normalized_candidate = candidate_name.replace("-", "_").lower()

                        if normalized_package == normalized_candidate:
                            package_name = candidate_name
                            package_version = candidate_version
                            break

        return PackageInfo(
            name=package_name,
            version=package_version,
            path=package_path,
            package_type=PACKAGE_TYPE_INSTALLED,
            size_bytes=self._calculate_directory_size(package_path),
        )

    def _detect_source_info(self, source_path: Path) -> PackageInfo:
        """Extract package information from source directory.

        Args:
            source_path: Path to source directory

        Returns:
            Package information extracted from source
        """
        # Try to find pyproject.toml first
        pyproject_path = source_path / PYPROJECT_TOML_FILENAME
        if pyproject_path.exists():
            return self._extract_from_pyproject(pyproject_path, source_path)

        # Fallback to setup.py
        setup_path = source_path / SETUP_PY_FILENAME
        if setup_path.exists():
            return self._extract_from_setup_py(setup_path, source_path)

        # Fallback to directory name
        return PackageInfo(
            name=source_path.name,
            version="unknown",
            path=source_path,
            package_type=PACKAGE_TYPE_SOURCE,
            size_bytes=self._calculate_directory_size(source_path),
        )

    def _is_installed_package(self, package_path: Path) -> bool:
        """Check if path is an installed package (e.g., in site-packages).

        Args:
            package_path: Path to check

        Returns:
            True if this appears to be an installed package
        """
        # Check if path is in site-packages or similar
        path_str = str(package_path)
        site_indicators = ["site-packages", "dist-packages", ".venv", "venv"]

        if any(indicator in path_str for indicator in site_indicators):
            return True

        # Check for .dist-info or .egg-info directories (installed package indicators)
        if package_path.is_dir():
            for item in package_path.parent.iterdir():
                if item.is_dir() and (
                    item.name.endswith(".dist-info") or item.name.endswith(".egg-info")
                ):
                    # Check if the package name matches
                    package_name = package_path.name
                    if item.name.startswith(package_name.replace("-", "_")):
                        return True

        return False

    def _is_development_source(self, package_path: Path) -> bool:
        """Check if path is a development source directory.

        Args:
            package_path: Path to check

        Returns:
            True if this appears to be a development source directory
        """
        if not package_path.is_dir():
            return False

        # Check for build configuration files
        build_files = [
            PYPROJECT_TOML_FILENAME,
            "setup.py",
            "setup.cfg",
            "Cargo.toml",  # Rust projects with Python bindings
            "CMakeLists.txt",  # C/C++ projects with Python bindings
        ]

        return any((package_path / build_file).exists() for build_file in build_files)

    def _extract_from_pyproject(
        self, pyproject_path: Path, source_path: Path
    ) -> PackageInfo:
        """Extract package info from pyproject.toml.

        Args:
            pyproject_path: Path to pyproject.toml
            source_path: Path to source directory

        Returns:
            Package information from pyproject.toml
        """
        try:
            import tomllib
        except ImportError:
            # Python < 3.11 fallback
            try:
                import tomli as tomllib  # type: ignore
            except ImportError:
                logger.warning("No TOML parser available, using directory name")
                return PackageInfo(
                    name=source_path.name,
                    version="unknown",
                    path=source_path,
                    package_type=PACKAGE_TYPE_SOURCE,
                    size_bytes=self._calculate_directory_size(source_path),
                )

        try:
            with open(pyproject_path, "rb") as f:
                data = tomllib.load(f)

            project = data.get("project", {})
            name = project.get("name", source_path.name)
            version = project.get("version", "unknown")

            return PackageInfo(
                name=name,
                version=version,
                path=source_path,
                package_type=PACKAGE_TYPE_SOURCE,
                size_bytes=self._calculate_directory_size(source_path),
            )
        except Exception as e:
            logger.warning(f"Failed to parse pyproject.toml: {e}")
            return PackageInfo(
                name=source_path.name,
                version="unknown",
                path=source_path,
                package_type=PACKAGE_TYPE_SOURCE,
                size_bytes=self._calculate_directory_size(source_path),
            )

    def _extract_from_setup_py(
        self, setup_path: Path, source_path: Path
    ) -> PackageInfo:
        """Extract package info from setup.py (basic extraction).

        Args:
            setup_path: Path to setup.py
            source_path: Path to source directory

        Returns:
            Package information from setup.py
        """
        # For now, just use directory name as parsing setup.py is complex
        # In a full implementation, we could use ast to parse setup.py safely
        logger.info("Found setup.py, using directory name for package info")

        return PackageInfo(
            name=source_path.name,
            version="unknown",
            path=source_path,
            package_type=PACKAGE_TYPE_SOURCE,
            size_bytes=self._calculate_directory_size(source_path),
        )

    def _calculate_directory_size(self, directory: Path) -> int:
        """Calculate total size of directory in bytes.

        Args:
            directory: Directory to calculate size for

        Returns:
            Total size in bytes
        """
        total_size = 0
        try:
            for file_path in directory.rglob("*"):
                if file_path.is_file():
                    total_size += file_path.stat().st_size
        except (OSError, PermissionError) as e:
            logger.warning(f"Could not calculate directory size: {e}")

        return total_size
