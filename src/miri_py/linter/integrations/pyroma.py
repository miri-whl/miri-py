"""Integration with pyroma for metadata quality assessment.

pyroma rates Python packages based on their metadata quality and
provides suggestions for improvement.
"""

import logging
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict

logger = logging.getLogger(__name__)


class PyromaIntegration:
    """Integration with pyroma for metadata quality assessment."""

    def __init__(self) -> None:
        """Initialize the pyroma integration."""
        self.tool_name = "pyroma"
        self._available = None

    def is_available(self) -> bool:
        """Check if pyroma is available.

        Returns:
            True if tool is available
        """
        if self._available is None:
            self._available = shutil.which(self.tool_name) is not None
            if not self._available:
                logger.info("pyroma not found in PATH")

        return self._available

    def validate(self, wheel_path: Path) -> Dict[str, Any]:
        """Validate metadata quality using pyroma.

                Args:
                    wheel_path: Path to wheel file

        Returns:
                    Validation results dictionary
        """
        if not self.is_available():
            return {
                "passed": False,
                "error": "pyroma not available",
                "issues": ["Tool not installed"],
                "score": 0,
            }

        try:
            # Run pyroma
            result = subprocess.run(
                [self.tool_name, str(wheel_path)],
                capture_output=True,
                text=True,
                timeout=30,
            )

            # Parse results
            issues = []
            score = 0

            if result.stdout:
                lines = result.stdout.strip().split("\n")
                for line in lines:
                    if line.strip():
                        # Look for score line
                        if "Your package scores" in line:
                            try:
                                # Extract score (e.g., "Your package scores 8/10")
                                parts = line.split()
                                for i, part in enumerate(parts):
                                    if "/" in part:
                                        score_part = part.split("/")[0]
                                        score = int(score_part)
                                        break
                            except (ValueError, IndexError):
                                pass

                        # Look for issues/suggestions
                        elif any(
                            indicator in line.lower()
                            for indicator in ["missing", "should", "could", "warning"]
                        ):
                            issues.append(line.strip())

            if result.stderr:
                error_lines = result.stderr.strip().split("\n")
                for line in error_lines:
                    if line.strip():
                        issues.append(f"Error: {line.strip()}")

            # Consider it passed if score is decent (7+/10) or no major issues
            passed = score >= 7 or (result.returncode == 0 and len(issues) <= 2)

            return {
                "passed": passed,
                "issues": issues,
                "score": score,
                "stdout": result.stdout,
                "stderr": result.stderr,
                "returncode": result.returncode,
            }

        except subprocess.TimeoutExpired:
            logger.warning("pyroma timed out")
            return {
                "passed": False,
                "error": "Tool timed out",
                "issues": ["Validation timed out after 30 seconds"],
                "score": 0,
            }
        except Exception as e:
            logger.warning(f"pyroma failed: {e}")
            return {
                "passed": False,
                "error": str(e),
                "issues": [f"Tool execution failed: {e}"],
                "score": 0,
            }

    def install_instructions(self) -> str:
        """Get installation instructions for the tool.

        Returns:
            Installation instructions
        """
        return "pip install pyroma"
