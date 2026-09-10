"""Integration with twine check for metadata validation.

twine check validates package metadata and ensures it will render
correctly on PyPI.
"""

import logging
import shutil
import subprocess
from pathlib import Path
from typing import Final

from ..constants.integrations import (
    DEFAULT_TOOL_TIMEOUT,
    TOOL_TWINE,
    TWINE_CHECK_COMMAND,
    TWINE_CHECK_SUCCESS_PATTERN,
)
from .protocol import REASON_TIMED_OUT, ExternalToolResult

# twine marks a file it is happy with.
TWINE_PASSED_MARKER: Final[str] = "PASSED"

TWINE_INSTALL_HINT: Final[str] = "pip install twine"

logger = logging.getLogger(__name__)


class TwineCheckIntegration:
    """Integration with twine check for package metadata validation.

    twine check validates package metadata to ensure it will render correctly
    on PyPI and follows Python packaging standards. It checks for issues like
    invalid reStructuredText in descriptions, missing required fields, and
    other metadata problems that could prevent successful PyPI uploads.

    The tool is part of twine and must be installed separately:
        pip install twine

    Attributes:
        tool_name (str): Name of the external tool
        _available (Optional[bool]): Cached availability status
    """

    def __init__(self) -> None:
        """Initialize the twine check integration.

        Sets up the integration but does not check tool availability until needed.
        Tool availability is cached after first check for performance.
        """
        self.tool_name = TOOL_TWINE
        # Unannotated, mypy narrows this to None and calls the
        # cached-availability assignment a type error.
        self._available: bool | None = None

    def is_available(self) -> bool:
        """Check if twine tool is available in PATH.

        Performs a one-time check for tool availability and caches the result
        for subsequent calls to avoid repeated system calls.

        Returns:
            bool: True if twine is available in PATH, False otherwise

        Note:
            The availability check is cached. If twine is installed after
            the first check, create a new instance to re-check availability.
        """
        if self._available is None:
            self._available = shutil.which(self.tool_name) is not None
            if not self._available:
                logger.info("twine not found in PATH")

        return self._available

    def validate(self, wheel_path: Path) -> ExternalToolResult:
        """Validate package metadata using twine check command.

        Runs 'twine check' to validate that package metadata will render
        correctly on PyPI and follows Python packaging standards.

        Args:
            wheel_path: Path to the wheel file (.whl) to validate

        Returns:
            What twine reported. The raw stdout, stderr and exit code
            ride along as extras, which `ExternalToolResult` allows and
            the report carries.

        Example:
            >>> integration = TwineCheckIntegration()
            >>> result = integration.validate(Path("pkg-1.0-py3-none-any.whl"))
            >>> if result.passed:
            ...     print("Metadata validation passed!")
        """
        if not self.is_available():
            return ExternalToolResult.not_installed(TWINE_INSTALL_HINT)

        try:
            result = subprocess.run(
                [self.tool_name, TWINE_CHECK_COMMAND, str(wheel_path)],
                capture_output=True,
                text=True,
                timeout=DEFAULT_TOOL_TIMEOUT,
            )
        except subprocess.TimeoutExpired:
            logger.warning("twine check timed out")
            return ExternalToolResult(
                passed=False,
                reason=REASON_TIMED_OUT,
                error=REASON_TIMED_OUT,
                issues=[f"Validation timed out after {DEFAULT_TOOL_TIMEOUT} seconds"],
            )
        except (OSError, subprocess.SubprocessError) as error:
            logger.warning(f"twine check failed: {error}")
            return ExternalToolResult(
                passed=False,
                reason=str(error),
                error=str(error),
                issues=[f"Tool execution failed: {error}"],
            )

        return ExternalToolResult(
            passed=result.returncode == 0,
            issues=[
                *_reported_issues(result.stdout),
                *(f"Error: {line}" for line in _nonblank(result.stderr)),
            ],
            output=result.stdout,
            error=result.stderr,
            returncode=result.returncode,
        )

    def install_instructions(self) -> str:
        """Get installation instructions for the twine tool.

        Provides the command needed to install twine for package validation.

        Returns:
            str: Installation command for twine

        Example:
            >>> integration = TwineCheckIntegration()
            >>> if not integration.is_available():
            ...     print(f"Install with: {integration.install_instructions()}")
        """
        return "pip install twine"


def _nonblank(text: str) -> list[str]:
    """The non-blank lines of a tool's output, stripped.

    Args:
        text: What the tool wrote.

    Returns:
        Its meaningful lines.
    """
    return [line.strip() for line in text.strip().splitlines() if line.strip()]


def _reported_issues(stdout: str) -> list[str]:
    """The lines of twine's stdout that report a problem.

    twine writes a "Checking ..." line per file and a PASSED marker, and
    the rest is what it objects to. The condition this replaces tested
    `line.strip()` twice, once in the outer `if` and again in the inner
    one.

    Args:
        stdout: twine's standard output.

    Returns:
        The problem lines.
    """
    return [
        line
        for line in _nonblank(stdout)
        if TWINE_PASSED_MARKER not in line
        and not line.startswith(TWINE_CHECK_SUCCESS_PATTERN)
    ]
