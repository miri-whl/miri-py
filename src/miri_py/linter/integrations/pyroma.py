"""Integration with pyroma for metadata quality assessment.

pyroma rates Python packages based on their metadata quality and
provides suggestions for improvement.
"""

import logging
import shutil
import subprocess
from pathlib import Path
from typing import Any, Final

logger = logging.getLogger(__name__)

# pyroma announces its rating on a line reading "Your package scores 8/10".
SCORE_MARKER: Final[str] = "Your package scores"
SCORE_SEPARATOR: Final[str] = "/"

# The words that mark an output line as a finding rather than prose.
ISSUE_MARKERS: Final[frozenset[str]] = frozenset(
    {"missing", "should", "could", "warning"}
)

# pyroma reads source distributions and directories, not wheels.
WHEEL_SUFFIX: Final[str] = ".whl"

TOOL_TIMEOUT_SECONDS: Final[int] = 30

# The rating treated as a pass, and how many findings are tolerated when
# the run itself succeeded.
PASSING_SCORE: Final[int] = 7
TOLERATED_ISSUES: Final[int] = 2
NO_SCORE: Final[int] = 0

ERROR_PREFIX: Final[str] = "Error: "


def _score_in(line: str) -> int | None:
    """The rating a pyroma output line announces, if it announces one.

    Args:
        line: One line of pyroma's stdout.

    Returns:
        The score, or None when the line is not the rating line or
        carries no readable number. The loop this replaces used
        `enumerate` and never read the index, and wrapped the parse in a
        bare `except (ValueError, IndexError): pass`.
    """
    if SCORE_MARKER not in line:
        return None

    for part in line.split():
        if SCORE_SEPARATOR not in part:
            continue
        try:
            return int(part.split(SCORE_SEPARATOR)[0])
        except ValueError:
            return None

    return None


def _is_issue(line: str) -> bool:
    """Whether an output line reports a finding.

    Args:
        line: One stripped line of pyroma's stdout.

    Returns:
        True when the line names one of the finding markers.
    """
    lowered = line.lower()
    return any(marker in lowered for marker in ISSUE_MARKERS)


def _parse_output(stdout: str) -> tuple[int, list[str]]:
    """The rating and the findings in pyroma's stdout.

    Args:
        stdout: pyroma's raw stdout.

    Returns:
        The score, and the lines that report findings. The rating line
        is never itself a finding, as in the chain this replaces.
    """
    score = NO_SCORE
    issues: list[str] = []

    for raw_line in stdout.strip().split("\n"):
        line = raw_line.strip()
        if not line:
            continue

        if SCORE_MARKER in line:
            found = _score_in(line)
            if found is not None:
                score = found
            continue

        if _is_issue(line):
            issues.append(line)

    return score, issues


def _stderr_issues(stderr: str) -> list[str]:
    """Findings taken from pyroma's stderr.

    Args:
        stderr: pyroma's raw stderr.

    Returns:
        One entry per non-empty line.
    """
    return [
        f"{ERROR_PREFIX}{line.strip()}"
        for line in stderr.strip().split("\n")
        if line.strip()
    ]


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
        # Unannotated, mypy narrowed this to None and called the
        # cached-availability assignment below a type error.
        self._available: bool | None = None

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

    def validate(self, wheel_path: Path) -> dict[str, Any]:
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
                "score": NO_SCORE,
            }

        # Check if this is a wheel file - pyroma doesn't support wheels
        if wheel_path.suffix.lower() == WHEEL_SUFFIX:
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
            result = subprocess.run(
                [self.tool_name, str(wheel_path)],
                capture_output=True,
                text=True,
                timeout=TOOL_TIMEOUT_SECONDS,
                check=False,
            )

            score, issues = _parse_output(result.stdout)
            issues.extend(_stderr_issues(result.stderr))

            passed = score >= PASSING_SCORE or (
                result.returncode == 0 and len(issues) <= TOLERATED_ISSUES
            )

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
                "issues": [
                    f"Validation timed out after {TOOL_TIMEOUT_SECONDS} seconds"
                ],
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
