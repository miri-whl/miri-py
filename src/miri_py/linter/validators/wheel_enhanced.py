"""Enhanced wheel validator with discovery and 3-tier analysis."""

import logging
from pathlib import Path

from ...core.models import AppConfig
from ...core.wheel_path import names_a_wheel
from ..constants.messages import (
    INFO_WHEEL_DISCOVERY_START,
    INFO_WHEEL_FOUND_CACHE,
    INFO_WHEEL_NOT_FOUND,
    INSTALLATION_DIST_INFO_MISSING,
)
from ..constants.validation import PackageType
from ..discovery_policy import ProvidedWheel
from ..models.layers import StandardWHLResult
from ..models.results import PackageInfo
from ..wheel_discovery import WheelDiscoveryEngine, WheelDiscoveryResult
from .standard_whl import StandardWHLValidator


class EnhancedWheelValidator(StandardWHLValidator):
    """Enhanced wheel validator with discovery capabilities and 3-tier analysis.

    Extends StandardWHLValidator to support:
    1. Wheel discovery for installed packages
    2. 3-tier analysis (wheel + package + dist-info)
    3. RED FLAG detection for installation issues
    """

    def __init__(self, config: AppConfig, logger: logging.Logger | None = None) -> None:
        """Initialize enhanced wheel validator.

        The single argument here was a logger, forwarded to
        `StandardWHLValidator.__init__`, which takes an `AppConfig` —
        so the logger would have been stored as `self.config` and every
        later `self.config.<field>` raised AttributeError. Nothing
        constructs this class today, which is why it went unnoticed.

        Args:
            config: Validation configuration, for the base validator.
            logger: Optional logger for discovery operations.
        """
        super().__init__(config)
        self.wheel_discovery = WheelDiscoveryEngine(logger)

    def validate_with_discovery(
        self,
        package_path: Path,
        package_info: PackageInfo,
        download_if_missing: bool = False,
        cache_dir: Path | None = None,
    ) -> tuple[StandardWHLResult, WheelDiscoveryResult | None]:
        """Validate package with wheel discovery and 3-tier analysis.

        Args:
            package_path: Path to the package
            package_info: Package information
            download_if_missing: Whether to download wheel if not found
            cache_dir: Custom cache directory for downloaded wheels

        Returns:
            Tuple of (validation_result, wheel_discovery_result)
        """
        wheel_discovery_result = None

        # If it's already a wheel file, validate directly
        if names_a_wheel(package_path):
            self.logger.info(f"Direct wheel validation: {package_path}")
            validation_result = self.validate(package_path, package_info)
            return validation_result, None

        # For installed packages, try wheel discovery
        if package_info.package_type == PackageType.INSTALLED:
            self.logger.info(INFO_WHEEL_DISCOVERY_START.format(path=package_path))
            wheel_discovery_result = self.wheel_discovery.find_wheel_for_package(
                package_path, download_if_missing, cache_dir
            )

            # Check for RED FLAGs
            if wheel_discovery_result.dist_info_missing:
                self.logger.warning(INSTALLATION_DIST_INFO_MISSING)

            # If wheel was found, validate both wheel and installed package
            if wheel_discovery_result.wheel_path:
                self.logger.info(
                    INFO_WHEEL_FOUND_CACHE.format(
                        path=wheel_discovery_result.wheel_path
                    )
                )
                # Validate the discovered wheel
                wheel_validation_result = self.validate(
                    wheel_discovery_result.wheel_path, package_info
                )

                # Enhance the result with discovery information
                wheel_validation_result.wheel_source = wheel_discovery_result.source
                wheel_validation_result.wheel_discovery_result = (
                    wheel_discovery_result.summary()
                )

                return wheel_validation_result, wheel_discovery_result
            else:
                self.logger.info(INFO_WHEEL_NOT_FOUND.format(package=package_info.name))

        # Fallback to standard validation without wheel
        validation_result = self.validate(package_path, package_info)

        # Add discovery information to the result
        if wheel_discovery_result:
            validation_result.wheel_discovery_result = wheel_discovery_result.summary()

            # Add RED FLAG warnings to the result
            if wheel_discovery_result.dist_info_missing:
                validation_result.add_error(INSTALLATION_DIST_INFO_MISSING)

        return validation_result, wheel_discovery_result

    def cleanup_discovered_wheel(
        self, wheel_discovery_result: WheelDiscoveryResult | ProvidedWheel | None
    ) -> bool:
        """Clean up a discovered wheel if needed.

        Args:
            wheel_discovery_result: Result from wheel discovery

        Returns:
            True if cleanup was successful or not needed
        """
        if wheel_discovery_result is None or not wheel_discovery_result.cleanup_needed:
            return True

        if not isinstance(wheel_discovery_result, WheelDiscoveryResult):
            # A caller-supplied wheel is the caller's file. Removing it
            # would delete something this process did not create, and
            # `ProvidedWheel` never asks for cleanup anyway.
            return True

        return self.wheel_discovery.cleanup_wheel(wheel_discovery_result)
