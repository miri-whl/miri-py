"""Integration with pydistcheck for distribution analysis.

pydistcheck inspects Python package distributions for common issues
and provides detailed analysis of package contents.
"""

import logging
import shutil
import subprocess
from pathlib import Path
from typing import Final

from .protocol import REASON_TIMED_OUT, ExternalToolResult

logger = logging.getLogger(__name__)

# The words that mark an output line as a finding rather than prose.
ISSUE_MARKERS: Final[frozenset[str]] = frozenset(
    {"warning", "error", "issue", "problem"}
)

# pydistcheck indents the detail lines under a finding.
DETAIL_INDENT: Final[str] = "  "

TOOL_TIMEOUT_SECONDS: Final[int] = 60

ERROR_PREFIX: Final[str] = "Error: "


def _is_finding(line: str) -> bool:
    """Whether an output line reports something.

    Args:
        line: One stripped line of stdout.

    Returns:
        True when it names a marker.
    """
    lowered = line.lower()
    return any(marker in lowered for marker in ISSUE_MARKERS)


def _stdout_issues(stdout: str) -> list[str]:
    """The findings in pydistcheck's stdout.

    Args:
        stdout: Its raw stdout.

    Returns:
        One entry per finding or detail line.
    """
    issues: list[str] = []

    for raw_line in stdout.strip().split("\n"):
        line = raw_line.strip()
        if not line:
            continue

        # The `elif` here also re-tested `line.strip()`, which the guard
        # above had already guaranteed.
        if _is_finding(line) or raw_line.startswith(DETAIL_INDENT):
            issues.append(line)

    return issues


def _stderr_issues(stderr: str) -> list[str]:
    """Findings taken from pydistcheck's stderr.

    Args:
        stderr: Its raw stderr.

    Returns:
        One entry per non-empty line.
    """
    return [
        f"{ERROR_PREFIX}{line.strip()}"
        for line in stderr.strip().split("\n")
        if line.strip()
    ]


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
        # Unannotated, mypy narrowed this to None and called the
        # cached-availability assignment a type error.
        self._available: bool | None = None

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

    def validate(self, wheel_path: Path) -> ExternalToolResult:
        """Validate Python distribution using pydistcheck tool.

        Runs pydistcheck to analyze the wheel file for common
        distribution issues, structural problems, and packaging
        inconsistencies.

        Args:
            wheel_path: Path to the wheel file (.whl) to validate

        Returns:
            What pydistcheck reported, with its raw output as extras.

        Example:
            >>> integration = PyDistCheckIntegration()
            >>> result = integration.validate(Path("pkg-1.0-py3-none-any.whl"))
            >>> if result.passed:
            ...     print("Distribution validation passed!")
        """
        if not self.is_available():
            return ExternalToolResult.not_installed(self.install_instructions())

        try:
            result = subprocess.run(
                [self.tool_name, str(wheel_path)],
                capture_output=True,
                text=True,
                timeout=TOOL_TIMEOUT_SECONDS,
                check=False,
            )
        except subprocess.TimeoutExpired:
            logger.warning("pydistcheck timed out")
            return ExternalToolResult(
                passed=False,
                reason=REASON_TIMED_OUT,
                error=REASON_TIMED_OUT,
                issues=[f"Validation timed out after {TOOL_TIMEOUT_SECONDS} seconds"],
            )
        except (OSError, subprocess.SubprocessError) as error:
            logger.warning(f"pydistcheck failed: {error}")
            return ExternalToolResult(
                passed=False,
                reason=str(error),
                error=str(error),
                issues=[f"Tool execution failed: {error}"],
            )

        return ExternalToolResult(
            passed=result.returncode == 0,
            issues=[*_stdout_issues(result.stdout), *_stderr_issues(result.stderr)],
            error=result.stderr,
            stdout=result.stdout,
            stderr=result.stderr,
            returncode=result.returncode,
        )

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
