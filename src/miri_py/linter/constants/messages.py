"""Message templates and error constants for the MIRI linter."""

from typing import Final

# Error Messages - File Operations
ERROR_PACKAGE_NOT_FOUND: Final[str] = "Package not found: {path}"
ERROR_DIRECTORY_NOT_FOUND: Final[str] = "Directory not found: {path}"

# Error Messages - Validation
ERROR_VALIDATION_FAILED: Final[str] = "Validation failed for {package}"


WARNING_INCOMPLETE_METADATA: Final[str] = "Incomplete metadata in {file}"
WARNING_DEPRECATED_FEATURE: Final[str] = "Deprecated feature detected: {feature}"

# Info Messages
INFO_PROCESSING_PACKAGE: Final[str] = "Processing package: {package}"
INFO_RUNNING_VALIDATION_LAYER: Final[str] = "Running validation layer: {layer}"

# Wheel Discovery Messages
INFO_WHEEL_DISCOVERY_START: Final[str] = "Starting wheel discovery for: {path}"
INFO_WHEEL_FOUND_CACHE: Final[str] = "Found wheel in cache: {path}"
INFO_WHEEL_NOT_FOUND: Final[str] = "No wheel found for package: {package}"
INFO_WHEEL_DOWNLOAD_START: Final[str] = "Downloading wheel for {package} v{version}"
INFO_WHEEL_DOWNLOAD_SUCCESS: Final[str] = "Successfully downloaded wheel: {path}"


# Installation Validation Messages - RED FLAGS
INSTALLATION_DIST_INFO_MISSING: Final[str] = (
    "🚨 RED FLAG: .dist-info directory missing - indicates improper installation"
)
