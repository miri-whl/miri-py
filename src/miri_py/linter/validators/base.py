"""Base validator class for all validation layers."""

import logging
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Generic, TypeVar

from ...core.models import AppConfig
from ...core.wheel_path import is_readable_wheel
from ..models.results import PackageInfo, ValidationResult

logger = logging.getLogger(__name__)

# The result type each layer produces.
T = TypeVar("T", bound=ValidationResult)


class BaseValidator(ABC, Generic[T]):
    """Abstract base class for all validation layers.

    Provides common functionality and interface for all validators
    in the 4-layer validation system.

    Generic in the result type. `T` was declared and used as
    `validate`'s return type while this class was not generic, so `T`
    appeared only in a return position and bound to nothing — which
    makes it "whatever the caller asks for", and no concrete subclass
    return type can satisfy that. Every one of the six subclasses was
    reported as an incompatible override. Parameterising the base is
    what the TypeVar was for.
    """

    def __init__(self, config: AppConfig) -> None:
        """Initialize the validator.

        Args:
            config: Validation configuration
        """
        self.config = config
        self.logger = logging.getLogger(self.__class__.__name__)

    @abstractmethod
    def validate(self, package_path: Path, package_info: PackageInfo) -> T:
        """Validate a package and return results.

        Args:
            package_path: Path to package file or directory
            package_info: Package information

        Returns:
            Validation results specific to this layer
        """
        pass

    def _is_wheel_file(self, package_path: Path) -> bool:
        """Check if the package is a wheel file.

        Args:
            package_path: Path to check

        Returns:
            True if path is a wheel file
        """
        return is_readable_wheel(package_path)

    def _is_source_directory(self, package_path: Path) -> bool:
        """Check if the package is a source directory.

        Args:
            package_path: Path to check

        Returns:
            True if path is a source directory
        """
        return package_path.is_dir()

    def _find_python_files(self, directory: Path) -> list[Path]:
        """Find all Python files in a directory.

        Args:
            directory: Directory to search

        Returns:
            List of Python file paths
        """
        return list(directory.rglob("*.py"))

    def _calculate_score(self, passed_checks: int, total_checks: int) -> float:
        """Calculate a percentage score from passed/total checks.

        Args:
            passed_checks: Number of checks that passed
            total_checks: Total number of checks

        Returns:
            Score as percentage (0-100)
        """
        if total_checks == 0:
            return 100.0

        return (passed_checks / total_checks) * 100.0
