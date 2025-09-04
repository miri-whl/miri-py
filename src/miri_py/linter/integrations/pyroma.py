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
    """Integration with pyroma for Python package metadata quality assessment.

    pyroma rates Python packages based on their metadata quality and provides
    suggestions for improvement. It checks for completeness of package metadata,
    proper classifiers, documentation links, and other quality indicators.

    The tool must be installed separately:
        pip install pyroma

    Attributes:
        tool_name (str): Name of the external tool
        _available (Optional[bool]): Cached availability status
    """

    def __init__(self) -> None:
        """Initialize the pyroma integration.

        Sets up the integration but does not check tool availability until needed.
        Tool availability is cached after first check for performance.
        """
        self.tool_name = "pyroma"
        self._available = None

    def is_available(self) -> bool:
        """Check if pyroma tool is available in PATH.

        Performs a one-time check for tool availability and caches the result
        for subsequent calls to avoid repeated system calls.

        Returns:
            bool: True if pyroma is available in PATH, False otherwise

        Note:
            The availability check is cached. If pyroma is installed after
            the first check, create a new instance to re-check availability.
        """
        if self._available is None:
            self._available = shutil.which(self.tool_name) is not None
            if not self._available:
                logger.info("pyroma not found in PATH")

        return self._available

    def validate(self, wheel_path: Path) -> Dict[str, Any]:
        """Validate package metadata quality using pyroma tool.

        Runs pyroma to assess the quality of package metadata and provide
        a rating with suggestions for improvement.

        Note: pyroma does not support wheel files (.whl), only source distributions
        and directories. For wheel files, this returns a "not available" result.

        Args:
            wheel_path: Path to the wheel file (.whl) to validate

        Returns:
            Dict[str, Any]: Validation results containing:
                - passed (bool): Whether validation passed
                - available (bool): Whether tool can validate this file type
                - error (str): Error message if tool unavailable
                - reason (str): Explanation for unavailability
                - suggestion (str): Suggestion for alternative validation
                - issues (List[str]): List of validation issues found
                - score (Optional[int]): Pyroma quality score (0-10)
                - stdout (str): Raw stdout from pyroma
                - stderr (str): Raw stderr from pyroma
                - returncode (int): Exit code from pyroma

        Raises:
            subprocess.TimeoutExpired: If validation takes longer than 30 seconds
            OSError: If there are issues running the external tool

        Example:
            >>> integration = PyromaIntegration()
            >>> result = integration.validate(Path("package-1.0.0-py3-none-any.whl"))
            >>> if result["passed"]:
            ...     print(f"Metadata quality score: {result['score']}/10")
            >>> else:
            ...     print(f"Quality issues: {result['issues']}")
        """
        if not self.is_available():
            return {
                "passed": False,
                "available": False,
                "error": "pyroma not available",
                "reason": "Tool not installed",
                "suggestion": "Install with: pip install pyroma",
                "issues": ["Tool not installed"],
                "score": 0,
            }

        # Check if this is a wheel file - pyroma doesn't support wheels
        if wheel_path.suffix.lower() == ".whl":
            return {
                "passed": False,
                "available": False,
                "error": "pyroma does not support wheel files",
                "reason": "pyroma only supports source distributions (.tar.gz) and directories",
                "suggestion": "Use pyroma on the source package or installed package directory",
                "issues": ["Wheel files not supported by pyroma"],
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
                                for _i, part in enumerate(parts):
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
