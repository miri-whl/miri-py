"""Integration with twine check for metadata validation.

twine check validates package metadata and ensures it will render
correctly on PyPI.
"""

import logging
import shutil
import subprocess
from pathlib import Path
from typing import Any

from ..constants.integrations import (
    DEFAULT_TOOL_TIMEOUT,
    RESULT_KEY_ERROR,
    RESULT_KEY_ISSUES,
    RESULT_KEY_OUTPUT,
    RESULT_KEY_PASSED,
    TOOL_TWINE,
    TWINE_CHECK_COMMAND,
    TWINE_CHECK_SUCCESS_PATTERN,
)

logger = logging.getLogger(__name__)


class TwineCheckIntegration:
    """Integration with twine check for package metadata validation.

    twine check validates package metadata to ensure it will render correctly
    on PyPI and follows Python packaging standards. It checks for issues like
    invalid reStructuredText in descriptions, missing required fields, and
    other metadata problems that could prevent successful PyPI uploads.

    The tool is part of twine and must be installed separately:
        pip install twine

    Attributes:
        tool_name (str): Name of the external tool
        _available (Optional[bool]): Cached availability status
    """

    def __init__(self) -> None:
        """Initialize the twine check integration.

        Sets up the integration but does not check tool availability until needed.
        Tool availability is cached after first check for performance.
        """
        self.tool_name = TOOL_TWINE
        # Unannotated, mypy narrows this to None and calls the
        # cached-availability assignment a type error.
        self._available: bool | None = None

    def is_available(self) -> bool:
        """Check if twine tool is available in PATH.

        Performs a one-time check for tool availability and caches the result
        for subsequent calls to avoid repeated system calls.

        Returns:
            bool: True if twine is available in PATH, False otherwise

        Note:
            The availability check is cached. If twine is installed after
            the first check, create a new instance to re-check availability.
        """
        if self._available is None:
            self._available = shutil.which(self.tool_name) is not None
            if not self._available:
                logger.info("twine not found in PATH")

        return self._available

    def validate(self, wheel_path: Path) -> dict[str, Any]:
        """Validate package metadata using twine check command.

        Runs 'twine check' to validate that package metadata will render
        correctly on PyPI and follows Python packaging standards.

        Args:
            wheel_path: Path to the wheel file (.whl) to validate

        Returns:
            Dict[str, Any]: Validation results containing:
                - passed (bool): Whether validation passed
                - error (str): Error message if tool unavailable
                - issues (List[str]): List of validation issues found
                - stdout (str): Raw stdout from twine check
                - stderr (str): Raw stderr from twine check
                - returncode (int): Exit code from twine check

        Raises:
            subprocess.TimeoutExpired: If validation takes longer than 30 seconds
            OSError: If there are issues running the external tool

        Example:
            >>> integration = TwineCheckIntegration()
            >>> result = integration.validate(Path("package-1.0.0-py3-none-any.whl"))
            >>> if result[RESULT_KEY_PASSED]:
            ...     print("Metadata validation passed!")
            >>> else:
            ...     print(f"Metadata issues: {result['issues']}")
        """
        if not self.is_available():
            return {
                RESULT_KEY_PASSED: False,
                RESULT_KEY_ERROR: "twine not available",
                RESULT_KEY_ISSUES: ["Tool not installed"],
            }

        try:
            # Run twine check
            result = subprocess.run(
                [self.tool_name, TWINE_CHECK_COMMAND, str(wheel_path)],
                capture_output=True,
                text=True,
                timeout=DEFAULT_TOOL_TIMEOUT,
            )

            # Parse results
            passed = result.returncode == 0
            issues = []

            if result.stdout:
                # Parse stdout for issues
                lines = result.stdout.strip().split("\n")
                for line in lines:
                    if line.strip() and "PASSED" not in line:
                        # Skip the "Checking..." lines and success messages
                        if (
                            not line.startswith(TWINE_CHECK_SUCCESS_PATTERN)
                            and line.strip()
                        ):
                            issues.append(line.strip())

            if result.stderr:
                # Parse stderr for errors
                error_lines = result.stderr.strip().split("\n")
                for line in error_lines:
                    if line.strip():
                        issues.append(f"Error: {line.strip()}")

            return {
                RESULT_KEY_PASSED: passed,
                RESULT_KEY_ISSUES: issues,
                RESULT_KEY_OUTPUT: result.stdout,
                RESULT_KEY_ERROR: result.stderr,
                "returncode": result.returncode,
            }

        except subprocess.TimeoutExpired:
            logger.warning("twine check timed out")
            return {
                RESULT_KEY_PASSED: False,
                RESULT_KEY_ERROR: "Tool timed out",
                "issues": ["Validation timed out after 30 seconds"],
            }
        except Exception as e:
            logger.warning(f"twine check failed: {e}")
            return {
                "passed": False,
                "error": str(e),
                "issues": [f"Tool execution failed: {e}"],
            }

    def install_instructions(self) -> str:
        """Get installation instructions for the twine tool.

        Provides the command needed to install twine for package validation.

        Returns:
            str: Installation command for twine

        Example:
            >>> integration = TwineCheckIntegration()
            >>> if not integration.is_available():
            ...     print(f"Install with: {integration.install_instructions()}")
        """
        return "pip install twine"
