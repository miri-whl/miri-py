"""Integration with check-wheel-contents tool.

check-wheel-contents is a tool for validating the contents of Python wheels
to ensure they follow best practices and contain expected files.
"""

import logging
import shutil
import subprocess
from pathlib import Path
from typing import Final

from .protocol import REASON_TIMED_OUT, ExternalToolResult

logger = logging.getLogger(__name__)

# How long the tool is given, in seconds. Was a bare `30` in the
# call and the number 30 again in the timeout message.
CHECK_TIMEOUT_SECONDS: Final[int] = 30

# The tool announces each file it looks at on its own line.
CHECKING_LINE_PREFIX: Final[str] = "checking"


class CheckWheelContentsIntegration:
    """Integration with check-wheel-contents tool for wheel validation.

    check-wheel-contents is a tool that validates the contents of Python wheels
    to ensure they follow best practices and contain expected files. It checks
    for common issues like missing files, incorrect permissions, and packaging
    problems.

    The tool must be installed separately:
        pip install check-wheel-contents

    Attributes:
        tool_name (str): Name of the external tool
        _available (Optional[bool]): Cached availability status
    """

    def __init__(self) -> None:
        """Initialize the check-wheel-contents integration.

        Sets up the integration but does not check tool availability until needed.
        Tool availability is cached after first check for performance.
        """
        self.tool_name = "check-wheel-contents"
        # Unannotated, mypy narrows this to None and calls the
        # cached-availability assignment a type error.
        self._available: bool | None = None

    def is_available(self) -> bool:
        """Check if check-wheel-contents tool is available in PATH.

        Performs a one-time check for tool availability and caches the result
        for subsequent calls to avoid repeated system calls.

        Returns:
            bool: True if check-wheel-contents is available in PATH, False otherwise

        Note:
            The availability check is cached. If the tool is installed after
            the first check, create a new instance to re-check availability.
        """
        if self._available is None:
            self._available = shutil.which(self.tool_name) is not None
            if not self._available:
                logger.info("check-wheel-contents not found in PATH")

        return self._available

    def validate(self, wheel_path: Path) -> ExternalToolResult:
        """Validate wheel contents using the check-wheel-contents tool.

        Args:
            wheel_path: Path to the wheel file (.whl) to validate

        Returns:
            What the tool reported, with its raw output as extras.
        """
        if not self.is_available():
            return ExternalToolResult.not_installed(self.install_instructions())

        try:
            result = subprocess.run(
                [self.tool_name, str(wheel_path)],
                capture_output=True,
                text=True,
                timeout=CHECK_TIMEOUT_SECONDS,
            )
        except subprocess.TimeoutExpired:
            logger.warning("check-wheel-contents timed out")
            return ExternalToolResult(
                passed=False,
                reason=REASON_TIMED_OUT,
                error=REASON_TIMED_OUT,
                issues=[f"Validation timed out after {CHECK_TIMEOUT_SECONDS} seconds"],
            )
        except (OSError, subprocess.SubprocessError) as error:
            logger.warning(f"check-wheel-contents failed: {error}")
            return ExternalToolResult(
                passed=False,
                reason=str(error),
                error=str(error),
                issues=[f"Tool execution failed: {error}"],
            )

        return ExternalToolResult(
            passed=result.returncode == 0,
            issues=[
                *(
                    line
                    for line in _nonblank(result.stdout)
                    if not line.startswith(CHECKING_LINE_PREFIX)
                ),
                *(f"Error: {line}" for line in _nonblank(result.stderr)),
            ],
            error=result.stderr,
            stdout=result.stdout,
            stderr=result.stderr,
            returncode=result.returncode,
        )

    def install_instructions(self) -> str:
        """Get installation instructions for the tool.

        Returns:
            Installation instructions
        """
        return "pip install check-wheel-contents"


def _nonblank(text: str) -> list[str]:
    """The non-blank lines of a tool's output, stripped.

    Args:
        text: What the tool wrote.

    Returns:
        Its meaningful lines.
    """
    return [line.strip() for line in text.strip().splitlines() if line.strip()]
