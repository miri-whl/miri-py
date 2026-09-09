"""Base analyzer class for real quality analysis tools."""

import logging
import shutil
import subprocess
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ...core.models import AppConfig

logger = logging.getLogger(__name__)


@dataclass
class AnalysisResult:
    """Base class for analysis results."""

    tool_name: str
    success: bool
    error_message: str | None = None
    raw_output: str | None = None
    # Declared as `dict[str, Any] = None` and repaired in
    # `__post_init__`, which is the mutable-default dance a
    # `default_factory` exists to remove — and it made the declared type
    # a lie that mypy called unreachable.
    metrics: dict[str, Any] = field(default_factory=dict)


class BaseAnalyzer(ABC):
    """Base class for all quality analyzers.

    Provides common functionality for running external tools,
    handling errors, and parsing results.
    """

    def __init__(self, config: AppConfig | None = None) -> None:
        """Initialize the analyzer.

        Args:
            config: The linter's configuration. Declared as
                `dict[str, Any] | None` while every caller passed an
                `AppConfig`, which no analyzer noticed because none of
                them reads it — it is stored and never consulted. The
                annotation now says what is actually passed; whether the
                field earns its keep is a separate question.
        """
        self.config = config
        self.logger = logging.getLogger(self.__class__.__name__)

    @property
    @abstractmethod
    def tool_name(self) -> str:
        """Name of the external tool this analyzer uses."""
        pass

    @property
    @abstractmethod
    def required_commands(self) -> list[str]:
        """List of commands that must be available for this analyzer."""
        pass

    def is_available(self) -> bool:
        """Check if the required tools are available.

        Returns:
            True if all required commands are available, False otherwise
        """
        for command in self.required_commands:
            if not shutil.which(command):
                self.logger.debug(f"Command '{command}' not found for {self.tool_name}")
                return False
        return True

    def get_installation_instructions(self) -> str:
        """Get installation instructions for missing tools.

        Returns:
            Human-readable installation instructions
        """
        return f"Install {self.tool_name}: pip install {self.tool_name}"

    def run_command(
        self, command: list[str], cwd: Path | None = None, timeout: int = 300
    ) -> subprocess.CompletedProcess:
        """Run a command and return the result.

        Args:
            command: Command and arguments to run
            cwd: Working directory for the command
            timeout: Timeout in seconds

        Returns:
            CompletedProcess result

        Raises:
            subprocess.TimeoutExpired: If command times out
            subprocess.CalledProcessError: If command fails
        """
        self.logger.debug(f"Running command: {' '.join(command)}")

        try:
            result = subprocess.run(
                command,
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,  # Don't raise on non-zero exit
            )

            self.logger.debug(f"Command exit code: {result.returncode}")
            if result.stdout:
                self.logger.debug(f"Command stdout: {result.stdout[:500]}...")
            if result.stderr:
                self.logger.debug(f"Command stderr: {result.stderr[:500]}...")

            return result

        except subprocess.TimeoutExpired:
            self.logger.error(
                f"Command timed out after {timeout}s: {' '.join(command)}"
            )
            raise
        except Exception as e:
            self.logger.error(f"Error running command {' '.join(command)}: {e}")
            raise

    @abstractmethod
    def analyze(self, package_path: Path) -> AnalysisResult:
        """Analyze the package and return results.

        Args:
            package_path: Path to the package to analyze

        Returns:
            Analysis results
        """
        pass

    def create_error_result(self, error_message: str) -> AnalysisResult:
        """Create an error result.

        Args:
            error_message: Error description

        Returns:
            AnalysisResult indicating failure
        """
        return AnalysisResult(
            tool_name=self.tool_name, success=False, error_message=error_message
        )

    def create_success_result(
        self, metrics: dict[str, Any], raw_output: str | None = None
    ) -> AnalysisResult:
        """Create a success result.

        Args:
            metrics: Analysis metrics
            raw_output: Optional raw tool output

        Returns:
            AnalysisResult indicating success
        """
        return AnalysisResult(
            tool_name=self.tool_name,
            success=True,
            metrics=metrics,
            raw_output=raw_output,
        )
