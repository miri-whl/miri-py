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
    """Integration with pydistcheck for Python distribution analysis.

    pydistcheck inspects Python package distributions for common issues
    and provides detailed analysis of package contents, structure, and
    metadata. It can detect problems like missing files, incorrect
    permissions, and packaging inconsistencies.

    The tool must be installed separately:
        pip install pydistcheck

    Attributes:
        tool_name (str): Name of the external tool
        _available (Optional[bool]): Cached availability status
    """

    def __init__(self) -> None:
        """Initialize the pydistcheck integration.

        Sets up the integration but does not check tool availability until needed.
        Tool availability is cached after first check for performance.
        """
        self.tool_name = "pydistcheck"
        self._available = None

    def is_available(self) -> bool:
        """Check if pydistcheck tool is available in PATH.

        Performs a one-time check for tool availability and caches the result
        for subsequent calls to avoid repeated system calls.

        Returns:
            bool: True if pydistcheck is available in PATH, False otherwise

        Note:
            The availability check is cached. If pydistcheck is installed after
            the first check, create a new instance to re-check availability.
        """
        if self._available is None:
            self._available = shutil.which(self.tool_name) is not None
            if not self._available:
                logger.info("pydistcheck not found in PATH")

        return self._available

    def validate(self, wheel_path: Path) -> Dict[str, Any]:
        """Validate Python distribution using pydistcheck tool.

        Runs pydistcheck to analyze the wheel file for common distribution
        issues, structural problems, and packaging inconsistencies.

        Args:
            wheel_path: Path to the wheel file (.whl) to validate

        Returns:
            Dict[str, Any]: Validation results containing:
                - passed (bool): Whether validation passed
                - error (str): Error message if tool unavailable
                - issues (List[str]): List of validation issues found
                - stdout (str): Raw stdout from pydistcheck
                - stderr (str): Raw stderr from pydistcheck
                - returncode (int): Exit code from pydistcheck

        Raises:
            subprocess.TimeoutExpired: If validation takes longer than 30 seconds
            OSError: If there are issues running the external tool

        Example:
            >>> integration = PyDistCheckIntegration()
            >>> result = integration.validate(Path("package-1.0.0-py3-none-any.whl"))
            >>> if result["passed"]:
            ...     print("Distribution validation passed!")
            >>> else:
            ...     print(f"Distribution issues: {result['issues']}")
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
        """Get installation instructions for the pydistcheck tool.

        Provides the command needed to install pydistcheck for distribution analysis.

        Returns:
            str: Installation command for pydistcheck

        Example:
            >>> integration = PyDistCheckIntegration()
            >>> if not integration.is_available():
            ...     print(f"Install with: {integration.install_instructions()}")
        """
        return "pip install pydistcheck"
