"""Data models for wheel discovery system."""

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any, Dict, Optional

from pydantic import BaseModel, Field


class DiscoveryStrategy(StrEnum):
    """Available wheel discovery strategies."""

    PIP_CACHE = "pip_cache"
    DIST_INFO = "dist_info"
    DOWNLOAD = "download"
    MANUAL = "manual"


class WheelDiscoveryStatus(StrEnum):
    """Status of wheel discovery attempt."""

    FOUND = "found"
    NOT_FOUND = "not_found"
    DOWNLOAD_SUCCESS = "download_success"
    DOWNLOAD_FAILED = "download_failed"
    ERROR = "error"


@dataclass
class WheelDiscoveryResult:
    """Result of wheel discovery attempt.

    Attributes:
        status: Discovery status
        wheel_path: Path to discovered/downloaded wheel (if successful)
        strategy_used: Strategy that found the wheel
        error_message: Error details if discovery failed
        metadata: Additional discovery metadata
    """

    status: WheelDiscoveryStatus
    wheel_path: Optional[Path] = None
    strategy_used: Optional[DiscoveryStrategy] = None
    error_message: Optional[str] = None
    metadata: Dict[str, Any] = None

    def __post_init__(self) -> None:
        """Initialize metadata if not provided."""
        if self.metadata is None:
            self.metadata = {}

    @property
    def is_success(self) -> bool:
        """Check if discovery was successful."""
        return self.status in [
            WheelDiscoveryStatus.FOUND,
            WheelDiscoveryStatus.DOWNLOAD_SUCCESS,
        ]

    @property
    def was_downloaded(self) -> bool:
        """Check if wheel was downloaded rather than found locally."""
        return self.status == WheelDiscoveryStatus.DOWNLOAD_SUCCESS


class PackageIdentifier(BaseModel):
    """Package identification information for wheel discovery.

    This model consolidates package information needed to find
    the corresponding wheel file.
    """

    name: str = Field(
        ...,
        description="Package name (normalized)",
        examples=["click", "pydantic", "mkdocs"],
    )

    version: Optional[str] = Field(
        None,
        description="Package version if known",
        examples=["8.1.3", "2.5.0", "1.6.1"],
    )

    installed_path: Path = Field(..., description="Path to installed package directory")

    dist_info_path: Optional[Path] = Field(
        None, description="Path to .dist-info directory if found"
    )

    model_config = {"arbitrary_types_allowed": True}

    @classmethod
    def from_installed_path(cls, installed_path: Path) -> "PackageIdentifier":
        """Create PackageIdentifier from an installed package path.

        Args:
            installed_path: Path to installed package directory

        Returns:
            PackageIdentifier with extracted information
        """
        package_name = installed_path.name

        # Look for dist-info directory
        site_packages = installed_path.parent
        dist_info_path = None
        version = None

        # Search for matching dist-info
        for path in site_packages.glob("*.dist-info"):
            # Extract name and version from dist-info directory name
            dist_info_name = path.name
            if "-" in dist_info_name:
                # Handle cases like "package-1.0.0.dist-info"
                name_part, remaining = dist_info_name.split("-", 1)
                if ".dist-info" in remaining:
                    version_part = remaining.replace(".dist-info", "")
                else:
                    # Multiple dashes, take last part as version
                    parts = dist_info_name.replace(".dist-info", "").split("-")
                    name_part = "-".join(parts[:-1])
                    version_part = parts[-1]

                # Normalize names for comparison (replace _ with -, lowercase)
                normalized_name = name_part.lower().replace("_", "-")
                normalized_package = package_name.lower().replace("_", "-")

                if normalized_name == normalized_package:
                    dist_info_path = path
                    version = version_part
                    break

        return cls(
            name=package_name,
            version=version,
            installed_path=installed_path,
            dist_info_path=dist_info_path,
        )
