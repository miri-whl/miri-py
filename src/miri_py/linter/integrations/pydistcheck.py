"""Integration with pydistcheck for distribution analysis.

pydistcheck inspects Python package distributions for common issues
and provides detailed analysis of package contents.
"""

import logging
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict

logger = logging.getLogger(__name__)


class PyDistCheckIntegration:
    """Integration with pydistcheck for distribution analysis."""

    def __init__(self) -> None:
        """Initialize the pydistcheck integration."""
        self.tool_name = "pydistcheck"
        self._available = None

    def is_available(self) -> bool:
        """Check if pydistcheck is available.

        Returns:
            True if tool is available
        """
        if self._available is None:
            self._available = shutil.which(self.tool_name) is not None
            if not self._available:
                logger.info("pydistcheck not found in PATH")

        return self._available

    def validate(self, wheel_path: Path) -> Dict[str, Any]:
        """Validate distribution using pydistcheck.

        Args:
            wheel_path: Path to wheel file

        Returns:
            Validation results dictionary
        """
        if not self.is_available():
            return {
                "passed": False,
                "error": "pydistcheck not available",
                "issues": ["Tool not installed"],
            }

        try:
            # Run pydistcheck
            result = subprocess.run(
                [self.tool_name, str(wheel_path)],
                capture_output=True,
                text=True,
                timeout=60,
            )

            # pydistcheck returns 0 for success, non-zero for issues
            passed = result.returncode == 0
            issues = []

            if result.stdout:
                # Parse stdout for analysis results
                lines = result.stdout.strip().split("\n")
                for line in lines:
                    if line.strip():
                        # Look for warning/error indicators
                        if any(
                            indicator in line.lower()
                            for indicator in ["warning", "error", "issue", "problem"]
                        ):
                            issues.append(line.strip())
                        elif line.startswith("  ") and line.strip():
                            # Indented lines often contain details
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
            logger.warning("pydistcheck timed out")
            return {
                "passed": False,
                "error": "Tool timed out",
                "issues": ["Validation timed out after 60 seconds"],
            }
        except Exception as e:
            logger.warning(f"pydistcheck failed: {e}")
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
        return "pip install pydistcheck"
