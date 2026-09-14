"""Integration with pyroma for metadata quality assessment.

pyroma rates Python packages based on their metadata quality and
provides suggestions for improvement.
"""

import logging
import shutil
import subprocess
from pathlib import Path
from typing import Final

from .protocol import (
    REASON_NOT_INSTALLED,
    ExternalToolResult,
)

logger = logging.getLogger(__name__)

# pyroma reads a project, not a built wheel.
ERROR_WHEELS_UNSUPPORTED: Final[str] = "pyroma does not support wheel files"
REASON_WHEELS_UNSUPPORTED: Final[str] = (
    "pyroma only supports source distributions (.tar.gz) and directories"
)
SUGGESTION_USE_SOURCE: Final[str] = (
    "Use pyroma on the source package or installed package directory"
)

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


# pyroma's own published key. `ExternalToolResult` allows extras by
# design — its docstring names "pyroma's score" as one — so the field
# is attached rather than declared on the shared model, and the name is
# written once here rather than at each of the four sites that set it.
_FIELD_SCORE: Final[str] = "score"


def _scored(result: ExternalToolResult, score: int = NO_SCORE) -> ExternalToolResult:
    """One shared-factory result, carrying pyroma's score.

    Args:
        result: The result a shared factory built.
        score: pyroma's score, defaulting to none.

    Returns:
        The same result with `score` attached.
    """
    return result.model_copy(update={_FIELD_SCORE: score})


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

    def validate(self, wheel_path: Path) -> ExternalToolResult:
        """Validate package metadata quality using pyroma tool.

        pyroma does not support wheel files — only source distributions
        and directories — so a wheel is reported unavailable rather than
        failed.

        Args:
            wheel_path: Path to the file to validate

        Returns:
            What pyroma reported, with its score and raw output as
            extras.

        Example:
            >>> integration = PyromaIntegration()
            >>> result = integration.validate(Path("pkg-1.0.tar.gz"))
            >>> if result.passed:
            ...     print("Metadata quality is good")
        """
        if not self.is_available():
            return ExternalToolResult(
                passed=False,
                available=False,
                reason=REASON_NOT_INSTALLED,
                error="pyroma not available",
                suggestion=self.install_instructions(),
                issues=[REASON_NOT_INSTALLED],
                score=NO_SCORE,
            )

        if wheel_path.suffix.lower() == WHEEL_SUFFIX:
            return ExternalToolResult(
                passed=False,
                available=False,
                reason=REASON_WHEELS_UNSUPPORTED,
                error=ERROR_WHEELS_UNSUPPORTED,
                suggestion=SUGGESTION_USE_SOURCE,
                issues=["Wheel files not supported by pyroma"],
                score=NO_SCORE,
            )

        try:
            result = subprocess.run(
                [self.tool_name, str(wheel_path)],
                capture_output=True,
                text=True,
                timeout=TOOL_TIMEOUT_SECONDS,
                check=False,
            )
        except subprocess.TimeoutExpired:
            logger.warning("pyroma timed out")
            return _scored(ExternalToolResult.timed_out(TOOL_TIMEOUT_SECONDS))
        except (OSError, subprocess.SubprocessError) as error:
            logger.warning(f"pyroma failed: {error}")
            return _scored(ExternalToolResult.execution_failed(error))

        score, issues = _parse_output(result.stdout)
        issues.extend(_stderr_issues(result.stderr))
        passed = score >= PASSING_SCORE or (
            result.returncode == 0 and len(issues) <= TOLERATED_ISSUES
        )

        return ExternalToolResult(
            passed=passed,
            issues=issues,
            score=score,
            stdout=result.stdout,
            stderr=result.stderr,
            returncode=result.returncode,
        )

    def install_instructions(self) -> str:
        """Get installation instructions for the tool.

        Returns:
            Installation instructions
        """
        return "pip install pyroma"
