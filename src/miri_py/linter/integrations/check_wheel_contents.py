"""Integration with check-wheel-contents tool.

check-wheel-contents is a tool for validating the contents of Python wheels
to ensure they follow best practices and contain expected files.
"""

import logging
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict

logger = logging.getLogger(__name__)


class CheckWheelContentsIntegration:
    """Integration with check-wheel-contents tool for wheel validation."""

    def __init__(self) -> None:
        """Initialize the check-wheel-contents integration."""
        self.tool_name = "check-wheel-contents"
        self._available = None

    def is_available(self) -> bool:
        """Check if check-wheel-contents is available.

        Returns:
            True if tool is available
        """
        if self._available is None:
            self._available = shutil.which(self.tool_name) is not None
            if not self._available:
                logger.info("check-wheel-contents not found in PATH")

        return self._available

    def validate(self, wheel_path: Path) -> Dict[str, Any]:
        """Validate wheel contents using check-wheel-contents.

        Args:
            wheel_path: Path to wheel file

        Returns:
            Validation results dictionary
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
