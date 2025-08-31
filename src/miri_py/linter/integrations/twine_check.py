"""Integration with twine check for metadata validation.

twine check validates package metadata and ensures it will render
correctly on PyPI.
"""

import logging
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict

logger = logging.getLogger(__name__)


class TwineCheckIntegration:
    """Integration with twine check for metadata validation."""

    def __init__(self) -> None:
        """Initialize the twine check integration."""
        self.tool_name = "twine"
        self._available = None

    def is_available(self) -> bool:
        """Check if twine is available.

        Returns:
            True if tool is available
        """
        if self._available is None:
            self._available = shutil.which(self.tool_name) is not None
            if not self._available:
                logger.info("twine not found in PATH")

        return self._available

    def validate(self, wheel_path: Path) -> Dict[str, Any]:
        """Validate package metadata using twine check.

        Args:
            wheel_path: Path to wheel file

        Returns:
            Validation results dictionary
        """
        if not self.is_available():
            return {
                "passed": False,
                "error": "twine not available",
                "issues": ["Tool not installed"],
            }

        try:
            # Run twine check
            result = subprocess.run(
                [self.tool_name, "check", str(wheel_path)],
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
                    if line.strip() and "PASSED" not in line:
                        # Skip the "Checking..." lines and success messages
                        if not line.startswith("Checking") and line.strip():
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
            logger.warning("twine check timed out")
            return {
                "passed": False,
                "error": "Tool timed out",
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
        """Get installation instructions for the tool.

        Returns:
            Installation instructions
        """
        return "pip install twine"
