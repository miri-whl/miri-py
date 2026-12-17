"""Working out what kind of artifact is being linted.

Wheel, source tree, or installed distribution — and the name and version
that go with it. Split out of a 1275-line module: this is the step that
runs before any checking, and it answers a different question from the
validators it feeds.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Final

from ...constants.files import EGG_INFO_SUFFIX, ProjectDirectory
from ...constants.metadata import (
    DIST_INFO_SUFFIX,
    INFO_SUFFIXES,
    MIN_DISTRIBUTION_PARTS,
    SITE_PACKAGES_DIR,
    VERSION_SEPARATOR,
    VERSION_UNKNOWN,
)
from ...core.naming import same_distribution
from ...core.pyproject import PyprojectDocument
from ...core.wheel_filename import WheelFilename
from ...core.wheel_path import is_readable_wheel
from ..constants.files import PYPROJECT_TOML_FILENAME, SETUP_PY_FILENAME
from ..constants.validation import (
    PACKAGE_TYPE_INSTALLED,
    PACKAGE_TYPE_SOURCE,
    PACKAGE_TYPE_WHEEL,
)
from ..models.results import PackageInfo
from ..wheel_discovery import DistributionIdentity

logger = logging.getLogger(__name__)

# Path fragments that mean a package was installed rather than
# checked out.
INSTALLED_PATH_MARKERS: Final[tuple[str, ...]] = (
    SITE_PACKAGES_DIR,
    "dist-packages",
    ProjectDirectory.VENV,
    "venv",
)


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

        if not package_path.is_dir():
            raise ValueError(f"Unsupported package format: {package_path}")

        if self._is_installed_package(package_path):
            return self._detect_installed_package_info(package_path)

        # `_is_development_source` was asked here, and both its branches
        # called `_detect_source_info` — the question decided nothing.
        # It stays a public predicate because the source-vs-installed
        # distinction is real and tested; it just has no say in this
        # dispatch.
        return self._detect_source_info(package_path)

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
        identity = self._installed_distribution(package_path)

        return PackageInfo(
            name=identity.name,
            version=identity.version,
            path=package_path,
            package_type=PACKAGE_TYPE_INSTALLED,
            size_bytes=self._calculate_directory_size(package_path),
        )

    def _installed_distribution(self, package_path: Path) -> DistributionIdentity:
        """The distribution an installed package's metadata declares.

        The comparison this replaces was
        `name.replace("-", "_").lower()`, which is not PEP 503: it maps
        to underscore rather than hyphen and leaves dots alone. A dotted
        distribution such as `zope.interface` installs as
        `zope_interface-x.y.dist-info`, so the match never fired and the
        package reported version "unknown" with its metadata sitting
        right there. This is the second site with that comparison;
        `validators/installed_package.py` carried the other.

        The suffixes were also stripped by hardcoded slice widths —
        `dist_name[:-10]  # Remove .dist-info` — which say nothing about
        what they remove and are wrong the moment the suffix changes.

        Args:
            package_path: Path to the installed package directory.

        Returns:
            Its name and version, falling back to the directory name and
            `VERSION_UNKNOWN` when no metadata directory declares them.
        """
        fallback = DistributionIdentity(name=package_path.name, version=VERSION_UNKNOWN)
        parent = package_path.parent
        if not parent.exists():
            return fallback

        try:
            entries = sorted(parent.iterdir())
        except OSError:
            return fallback

        for item in entries:
            if not item.is_dir():
                continue
            if not item.name.endswith(INFO_SUFFIXES):
                continue

            distribution = item.name.removesuffix(DIST_INFO_SUFFIX).removesuffix(
                EGG_INFO_SUFFIX
            )
            parts = distribution.split(VERSION_SEPARATOR)
            if len(parts) < MIN_DISTRIBUTION_PARTS:
                continue

            candidate = DistributionIdentity(name=parts[0], version=parts[1])
            if same_distribution(candidate.name, package_path.name):
                return candidate

        return fallback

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
        return self._source_package(source_path)

    def _is_installed_package(self, package_path: Path) -> bool:
        """Check if path is an installed package (e.g., in site-packages).

        Args:
            package_path: Path to check

        Returns:
            True if this appears to be an installed package
        """
        if any(marker in str(package_path) for marker in INSTALLED_PATH_MARKERS):
            return True

        if not package_path.is_dir():
            return False

        try:
            siblings = sorted(package_path.parent.iterdir())
        except OSError:
            return False

        return any(
            self._names_this_package(item, package_path.name) for item in siblings
        )

    def _names_this_package(self, item: Path, package_name: str) -> bool:
        """Whether a sibling directory is this package's metadata.

        The comparison was `item.name.startswith(name.replace("-", "_"))`
        — the same not-PEP-503 normalisation this codebase has now
        corrected in two other places.

        Args:
            item: A sibling of the package directory.
            package_name: The package's directory name.

        Returns:
            True when `item` is a metadata directory for this package.
        """
        if not item.is_dir() or not item.name.endswith(INFO_SUFFIXES):
            return False

        distribution = item.name.removesuffix(DIST_INFO_SUFFIX).removesuffix(
            EGG_INFO_SUFFIX
        )
        return same_distribution(distribution.split(VERSION_SEPARATOR)[0], package_name)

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

        The body opened with `try: import tomllib / except ImportError:
        try: import tomli`, and a third branch logging "No TOML parser
        available". None of it can run: `tomllib` is standard from 3.11
        and this project requires 3.11, so the fallback was two dead
        branches guarding an import that cannot fail. Parsing now goes
        through the shared boundary model, which is the only place in
        the codebase that reads this file.

        Args:
            pyproject_path: Path to pyproject.toml
            source_path: Path to source directory

        Returns:
            Package information from pyproject.toml, or the directory
            name when the file cannot be read.
        """
        document = PyprojectDocument.read(pyproject_path.parent)
        if document is None:
            logger.warning("Failed to parse %s", pyproject_path)
            return self._source_package(source_path)

        project = document.project
        if project is None:
            return self._source_package(source_path)

        return self._source_package(
            source_path,
            name=project.name or source_path.name,
            version=project.version or VERSION_UNKNOWN,
        )

    def _source_package(
        self,
        source_path: Path,
        name: str = "",
        version: str = VERSION_UNKNOWN,
    ) -> PackageInfo:
        """A source-directory package record.

        Written out four times in this method's neighbourhood, three of
        them as the identical "we could not read it" fallback.

        Args:
            source_path: The source directory.
            name: The declared name; the directory name when empty.
            version: The declared version.

        Returns:
            The record.
        """
        return PackageInfo(
            name=name or source_path.name,
            version=version,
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

        return self._source_package(source_path)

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
