"""Integration with check-wheel-contents tool.

check-wheel-contents is a tool for validating the contents of Python wheels
to ensure they follow best practices and contain expected files.
"""

import logging
import shutil
import subprocess
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class CheckWheelContentsIntegration:
    """Integration with check-wheel-contents tool for wheel validation.

    check-wheel-contents is a tool that validates the contents of Python wheels
    to ensure they follow best practices and contain expected files. It checks
    for common issues like missing files, incorrect permissions, and packaging
    problems.

    The tool must be installed separately:
        pip install check-wheel-contents

    Attributes:
        tool_name (str): Name of the external tool
        _available (Optional[bool]): Cached availability status
    """

    def __init__(self) -> None:
        """Initialize the check-wheel-contents integration.

        Sets up the integration but does not check tool availability until needed.
        Tool availability is cached after first check for performance.
        """
        self.tool_name = "check-wheel-contents"
        # Unannotated, mypy narrows this to None and calls the
        # cached-availability assignment a type error.
        self._available: bool | None = None

    def is_available(self) -> bool:
        """Check if check-wheel-contents tool is available in PATH.

        Performs a one-time check for tool availability and caches the result
        for subsequent calls to avoid repeated system calls.

        Returns:
            bool: True if check-wheel-contents is available in PATH, False otherwise

        Note:
            The availability check is cached. If the tool is installed after
            the first check, create a new instance to re-check availability.
        """
        if self._available is None:
            self._available = shutil.which(self.tool_name) is not None
            if not self._available:
                logger.info("check-wheel-contents not found in PATH")

        return self._available

    def validate(self, wheel_path: Path) -> dict[str, Any]:
        """Validate wheel contents using check-wheel-contents tool.

        Runs the check-wheel-contents tool to validate that the wheel file
        follows Python packaging best practices and contains expected files.

        Args:
            wheel_path: Path to the wheel file (.whl) to validate

        Returns:
            Dict[str, Any]: Validation results containing:
                - passed (bool): Whether validation passed
                - error (str): Error message if tool unavailable
                - issues (List[str]): List of validation issues found

        Raises:
            subprocess.TimeoutExpired: If validation takes longer than 30 seconds
            OSError: If there are issues running the external tool

        Example:
            >>> integration = CheckWheelContentsIntegration()
            >>> result = integration.validate(Path("package-1.0.0-py3-none-any.whl"))
            >>> if result["passed"]:
            ...     print("Wheel validation passed!")
            >>> else:
            ...     print(f"Issues found: {result['issues']}")
        """
        if not self.is_available():
            return {
                "passed": False,
                "error": "check-wheel-contents not available",
                "issues": ["Tool not installed"],
            }

        try:
            # Run check-wheel-contents
            result = subprocess.run(
                [self.tool_name, str(wheel_path)],
                capture_output=True,
                text=True,
                timeout=30,
            )

            # Parse results
            passed = result.returncode == 0
            issues = []

            if result.stdout:
                # Parse stdout for issues
                lines = result.stdout.strip().split("\n")
                for line in lines:
                    if line.strip() and not line.startswith("checking"):
                        issues.append(line.strip())

            if result.stderr:
                # Parse stderr for errors
                error_lines = result.stderr.strip().split("\n")
                for line in error_lines:
                    if line.strip():
                        issues.append(f"Error: {line.strip()}")

            return {
                "passed": passed,
                "issues": issues,
                "stdout": result.stdout,
                "stderr": result.stderr,
                "returncode": result.returncode,
            }

        except subprocess.TimeoutExpired:
            logger.warning("check-wheel-contents timed out")
            return {
                "passed": False,
                "error": "Tool timed out",
                "issues": ["Validation timed out after 30 seconds"],
            }
        except Exception as e:
            logger.warning(f"check-wheel-contents failed: {e}")
            return {
                "passed": False,
                "error": str(e),
                "issues": [f"Tool execution failed: {e}"],
            }

    def install_instructions(self) -> str:
        """Get installation instructions for the tool.

        Returns:
            Installation instructions
        """
        return "pip install check-wheel-contents"
