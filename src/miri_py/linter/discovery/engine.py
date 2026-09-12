"""Main wheel discovery engine orchestrating different strategies."""

from dataclasses import replace
from pathlib import Path

from .models import (
    DiscoveredPackageFacts,
    DiscoveryAttempt,
    DiscoveryCapabilities,
    DiscoveryStrategy,
    PackageIdentifier,
    WheelDiscoveryResult,
    WheelDiscoveryStatus,
)
from .strategies import (
    BaseDiscoveryStrategy,
    DistInfoStrategy,
    DownloadStrategy,
    PipCacheStrategy,
)


class WheelDiscoveryEngine:
    """Main engine for discovering wheel files for installed packages.

    The engine tries multiple strategies in order until a wheel is found
    or all strategies are exhausted.
    """

    def __init__(
        self,
        pip_cache_dir: Path | None = None,
        download_dir: Path | None = None,
        cleanup_downloads: bool = True,
    ) -> None:
        """Initialize wheel discovery engine.

        Args:
            pip_cache_dir: Custom pip cache directory
            download_dir: Custom download directory for wheels
            cleanup_downloads: Whether to clean up downloaded wheels after use
        """
        self.pip_cache_dir = pip_cache_dir
        self.download_dir = download_dir
        self.cleanup_downloads = cleanup_downloads

        # Initialize strategies
        self.strategies: dict[DiscoveryStrategy, BaseDiscoveryStrategy] = {
            DiscoveryStrategy.PIP_CACHE: PipCacheStrategy(pip_cache_dir),
            DiscoveryStrategy.DIST_INFO: DistInfoStrategy(),
            DiscoveryStrategy.DOWNLOAD: DownloadStrategy(download_dir),
        }

    def find_wheel_for_package(
        self,
        package_path: Path,
        strategies: list[DiscoveryStrategy] | None = None,
        download_if_needed: bool = False,
    ) -> WheelDiscoveryResult:
        """Find wheel file for an installed package.

        Args:
            package_path: Path to installed package directory
            strategies: Specific strategies to try (defaults to all except download)
            download_if_needed: Whether to try downloading if not found locally

        Returns:
            Discovery result with wheel path if found
        """
        # Create package identifier
        package = PackageIdentifier.from_installed_path(package_path)

        # Default strategies
        if strategies is None:
            strategies = [DiscoveryStrategy.PIP_CACHE, DiscoveryStrategy.DIST_INFO]
            if download_if_needed:
                strategies.append(DiscoveryStrategy.DOWNLOAD)

        # Track all attempts for debugging
        all_attempts = []

        # Try each strategy
        for strategy in strategies:
            if strategy not in self.strategies:
                continue

            result = self.strategies[strategy].discover_wheel(package)
            all_attempts.append(
                DiscoveryAttempt(
                    strategy=strategy,
                    status=result.status,
                    error=result.error_message,
                )
            )

            # Return successful result immediately
            if result.is_success:
                return replace(
                    result,
                    package=DiscoveredPackageFacts(
                        name=package.name,
                        version=package.version,
                        installed_path=str(package.installed_path),
                        dist_info_path=(
                            str(package.dist_info_path)
                            if package.dist_info_path
                            else None
                        ),
                    ),
                    attempts=tuple(all_attempts),
                )

        # No strategy succeeded
        return WheelDiscoveryResult(
            status=WheelDiscoveryStatus.NOT_FOUND,
            error_message="All discovery strategies failed",
            package=DiscoveredPackageFacts(
                name=package.name,
                version=package.version,
                installed_path=str(package.installed_path),
                dist_info_path=(
                    str(package.dist_info_path) if package.dist_info_path else None
                ),
            ),
            attempts=tuple(all_attempts),
        )

    def download_wheel_for_package(
        self, package_name: str, version: str, download_dir: Path | None = None
    ) -> WheelDiscoveryResult:
        """Download wheel for a specific package version.

        Args:
            package_name: Name of package to download
            version: Version to download
            download_dir: Override download directory

        Returns:
            Discovery result with downloaded wheel path
        """
        # Create a minimal package identifier for download
        package = PackageIdentifier(
            name=package_name,
            version=version,
            installed_path=Path("/dev/null"),  # Not used for download
        )

        # Use custom download directory if provided
        strategy: BaseDiscoveryStrategy = (
            DownloadStrategy(download_dir)
            if download_dir
            else self.strategies[DiscoveryStrategy.DOWNLOAD]
        )

        return strategy.discover_wheel(package)

    def cleanup_downloaded_wheel(self, wheel_path: Path) -> bool:
        """Clean up a downloaded wheel file.

        Args:
            wheel_path: Path to wheel file to delete

        Returns:
            True if successfully deleted, False otherwise
        """
        if not self.cleanup_downloads:
            return False

        try:
            if wheel_path.exists():
                wheel_path.unlink()
                return True
        except Exception:
            pass

        return False

    def get_discovery_stats(self) -> DiscoveryCapabilities:
        """What the discovery engine can currently do.

        Returns:
            Its capabilities. This built a dict whose `cache_directories`
            value mypy inferred as `dict[Never, Never]` from the empty
            literal, so both writes into it were errors nothing reported.
        """
        cache_directories: dict[DiscoveryStrategy, str] = {}
        pip_cache_available = False

        # `isinstance`, not `hasattr`. The map is declared as the base
        # strategy, so reaching a subclass field needed narrowing — and
        # `hasattr` narrows by *name*, which is the mistake it looks
        # like a guard against: rename `cache_dir` and this stops
        # reporting the cache rather than failing, so the capability
        # quietly reads as unavailable.
        pip_strategy = self.strategies[DiscoveryStrategy.PIP_CACHE]
        if isinstance(pip_strategy, PipCacheStrategy) and pip_strategy.cache_dir:
            pip_cache_available = pip_strategy.cache_dir.exists()
            cache_directories[DiscoveryStrategy.PIP_CACHE] = str(pip_strategy.cache_dir)

        download_strategy = self.strategies[DiscoveryStrategy.DOWNLOAD]
        if isinstance(download_strategy, DownloadStrategy):
            cache_directories[DiscoveryStrategy.DOWNLOAD] = str(
                download_strategy.download_dir
            )

        return DiscoveryCapabilities(
            pip_cache_available=pip_cache_available,
            cache_directories=cache_directories,
        )
