"""Data models for wheel discovery system."""

from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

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


@dataclass(frozen=True)
class DistInfoFacts:
    """What a `.dist-info` directory tells the discovery about a wheel.

    Was a dict literal that mypy inferred as `dict[str, str]` from its
    first two entries, so `metadata["files_present"].append(...)` on the
    next line was appending to a `str` as far as the type checker could
    tell, and the two later `metadata["installer"] = ...` writes were
    adding keys nothing declared.

    Attributes:
        dist_info_path: Where the directory is.
        files_present: What it contains.
        installer: What installed the distribution, when INSTALLER says.
        wheel_info: The WHEEL file's contents, when it is readable.
    """

    dist_info_path: str = ""
    files_present: tuple[str, ...] = ()
    installer: str | None = None
    wheel_info: str | None = None


@dataclass(frozen=True)
class PipCacheFacts:
    """What the pip-cache strategy found.

    Attributes:
        cache_dir: The cache it searched.
        total_matches: How many wheels matched the package.
        selected_wheel: The one it chose.
    """

    cache_dir: str = ""
    total_matches: int = 0
    selected_wheel: str = ""


@dataclass(frozen=True)
class DownloadFacts:
    """What the download strategy did.

    Attributes:
        download_dir: Where the wheel was written.
        package_spec: The pinned requirement it asked pip for.
    """

    download_dir: str = ""
    package_spec: str = ""


@dataclass(frozen=True)
class DiscoveredPackageFacts:
    """The package a successful discovery was about.

    Attributes:
        name: The distribution name.
        version: Its version, when the installation declares one.
        installed_path: Where it is installed.
        dist_info_path: Its metadata directory, when it has one.
    """

    name: str = ""
    version: str | None = None
    installed_path: str = ""
    dist_info_path: str | None = None


@dataclass(frozen=True)
class DiscoveryAttempt:
    """One strategy's turn at finding a wheel.

    Attributes:
        strategy: Which strategy ran.
        status: How it ended.
        error: What went wrong, when something did.
    """

    strategy: DiscoveryStrategy
    status: WheelDiscoveryStatus
    error: str | None = None


@dataclass(frozen=True)
class DiscoveryCapabilities:
    """What the discovery engine can currently do.

    Attributes:
        pip_cache_available: Whether pip's cache directory exists.
        download_available: Whether downloading is possible.
        cache_directories: The directories in play, keyed by the
            strategy that owns each. Was keyed by a bare string, so
            `"pip"` and `DiscoveryStrategy.PIP_CACHE` named the same
            thing two ways and neither knew about the other.
    """

    pip_cache_available: bool = False
    download_available: bool = True
    cache_directories: dict[DiscoveryStrategy, str] = field(default_factory=dict)


@dataclass
class WheelDiscoveryResult:
    """Result of wheel discovery attempt.

    Attributes:
        status: Discovery status
        wheel_path: Path to discovered/downloaded wheel (if successful)
        strategy_used: Strategy that found the wheel
        error_message: Error details if discovery failed
        dist_info: What the .dist-info directory said, when the
            dist-info strategy found the wheel.
        package: The package a successful discovery was about.
        attempts: Every strategy that ran, in order.
    """

    status: WheelDiscoveryStatus
    wheel_path: Path | None = None
    strategy_used: DiscoveryStrategy | None = None
    error_message: str | None = None
    # Was `dict[str, Any] = None` — a field declared non-optional and
    # defaulted to a value its own annotation forbids, then patched
    # in `__post_init__`. A default factory says the same thing
    # without the two-step.
    # One field per strategy rather than one untyped `metadata` dict:
    # the three strategies wrote three different key sets into it,
    # and a reader had no way to know which it was holding.
    dist_info: DistInfoFacts | None = None
    pip_cache: PipCacheFacts | None = None
    download: DownloadFacts | None = None
    package: DiscoveredPackageFacts | None = None
    attempts: tuple[DiscoveryAttempt, ...] = ()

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

    version: str | None = Field(
        None,
        description="Package version if known",
        examples=["8.1.3", "2.5.0", "1.6.1"],
    )

    installed_path: Path = Field(..., description="Path to installed package directory")

    dist_info_path: Path | None = Field(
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
