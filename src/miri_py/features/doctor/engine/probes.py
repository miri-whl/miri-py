"""The seven probes `miri doctor` runs.

Each was a private method on a `SystemDiagnostics` class that read
nothing off `self`: the class carried a console, a verbosity flag and a
fix flag, and not one probe touched any of them. They are functions, and
the doctor service's `run_diagnostics` runs them in order.

Every probe takes the run it is recording into and returns nothing: a
probe records its findings under its own `Section`, and reports an
issue, a recommendation, or a failure through the run's own methods.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
import tomllib
from pathlib import Path
from typing import Final

from miri_framework.cli.doctor import DiagnosticCheck, DiagnosticResult, Section

from ....constants.validation import REQUIRED_DIRECTORIES
from ....core.pyproject import PyprojectDocument
from ....core.version_manager import VersionManager
from .catalog import (
    CORE_MODULES,
    DEPENDENCIES,
    EXTERNAL_TOOLS,
    TOOL_PROBE_TIMEOUT_SECONDS,
    TOOL_VERSION_FLAG,
    Dependency,
)

# Said once rather than on each side of the pass/warn choice.
VENV_MESSAGE: Final[str] = "Virtual environment recommended for isolation"

# How long importing the package may take before it is worth mentioning.
# Both were bare numbers with the value restated in a trailing comment.
FAST_IMPORT_MS: Final[int] = 100
ACCEPTABLE_IMPORT_MS: Final[int] = 500

# The import is timed in a fresh interpreter: timing it in this one
# measures a `sys.modules` lookup, because `miri_py` is already imported
# by the command that is asking.
IMPORT_PROBE_TIMEOUT_SECONDS: Final[int] = 30

# A second copy of the version, if a project keeps one.
VERSION_FILENAME: Final[str] = "VERSION"
IMPORT_PROBE_ARGUMENT: Final[str] = "import miri_py"
MILLISECONDS_PER_SECOND: Final[float] = 1000.0


def check_python_environment(result: DiagnosticResult) -> None:
    """Check Python environment and version."""
    checks: list[DiagnosticCheck] = []

    # Python version
    python_version = sys.version_info
    version_str = (
        f"{python_version.major}.{python_version.minor}.{python_version.micro}"
    )

    if python_version >= (3, 8):
        checks.append(
            DiagnosticCheck.passing(
                "python_version",
                version_str,
                "Python version is supported",
            )
        )
    else:
        checks.append(
            DiagnosticCheck.failing(
                "python_version",
                version_str,
                "Python 3.8+ required",
            )
        )
        result.fail("Python version too old (3.8+ required)")

    # Virtual environment
    in_venv = hasattr(sys, "real_prefix") or (
        hasattr(sys, "base_prefix") and sys.base_prefix != sys.prefix
    )

    checks.append(
        DiagnosticCheck.passing(
            "virtual_environment",
            "Active",
            VENV_MESSAGE,
        )
        if in_venv
        else DiagnosticCheck.warning(
            "virtual_environment",
            "Not detected",
            VENV_MESSAGE,
        )
    )

    if not in_venv:
        result.recommend("Consider using a virtual environment")

    # Python executable
    python_exe = sys.executable
    checks.append(
        DiagnosticCheck.passing(
            "python_executable",
            python_exe,
            "Python executable located",
        )
    )

    result.record(Section.PYTHON_ENVIRONMENT, checks)


def check_miri_installation(result: DiagnosticResult) -> None:
    """Check MIRI installation and core components."""
    checks: list[DiagnosticCheck] = []

    # MIRI version
    try:
        miri_version = VersionManager.get_version()
        checks.append(
            DiagnosticCheck.passing(
                "miri_version",
                miri_version,
                "MIRI version detected",
            )
        )
    except Exception as e:
        checks.append(
            DiagnosticCheck.failing(
                "miri_version",
                "Unknown",
                f"Cannot determine MIRI version: {e}",
            )
        )
        result.fail("MIRI version not detected")

    for module in CORE_MODULES:
        try:
            __import__(module)
            checks.append(
                DiagnosticCheck.passing(
                    f"module_{module}",
                    "Available",
                    f"Module {module} imported successfully",
                )
            )
        except ImportError as e:
            checks.append(
                DiagnosticCheck.failing(
                    f"module_{module}",
                    "Missing",
                    f"Cannot import {module}: {e}",
                )
            )
            result.fail(f"Core module {module} not available")

    result.record(Section.MIRI_INSTALLATION, checks)


def check_dependencies(result: DiagnosticResult) -> None:
    """Check required dependencies."""
    checks: list[DiagnosticCheck] = []

    for dependency in DEPENDENCIES:
        checks.append(probe_dependency(dependency, result))

    result.record(Section.DEPENDENCIES, checks)


def probe_dependency(
    dependency: Dependency, result: DiagnosticResult
) -> DiagnosticCheck:
    """Import one dependency and report what happened.

    Two loops did this — one for required packages and one for
    optional ones — differing only in the check-name prefix, the
    severity, the message suffix, and whether a miss is an issue or
    a recommendation. All four now come off `Dependency.required`.

    Args:
        dependency: What to import.
        result: The run, for recording an issue or a recommendation.

    Returns:
        The finding.
    """
    prefix = "dep" if dependency.required else "optional"
    name = f"{prefix}_{dependency.module}"

    try:
        __import__(dependency.module)
    except ImportError:
        if dependency.required:
            result.fail(f"Required dependency {dependency.module} missing")
            return DiagnosticCheck.failing(
                name, "Missing", f"{dependency.description} not available"
            )
        result.recommend(
            f"Consider installing {dependency.module} " f"for {dependency.description}"
        )
        return DiagnosticCheck.warning(
            name,
            "Missing",
            f"{dependency.description} not available (optional)",
        )

    return DiagnosticCheck.passing(
        name, "Available", f"{dependency.description} available"
    )


def check_external_tools(result: DiagnosticResult) -> None:
    """Check availability of external tools."""
    checks: list[DiagnosticCheck] = []

    for tool in EXTERNAL_TOOLS:
        try:
            result_cmd = subprocess.run(
                [tool.command, TOOL_VERSION_FLAG],
                capture_output=True,
                text=True,
                timeout=TOOL_PROBE_TIMEOUT_SECONDS,
            )

            if result_cmd.returncode == 0:
                version = result_cmd.stdout.strip().split("\n")[0]
                checks.append(
                    DiagnosticCheck.passing(
                        f"tool_{tool.command}",
                        version,
                        f"{tool.description} available",
                    )
                )
            else:
                checks.append(
                    DiagnosticCheck.warning(
                        f"tool_{tool.command}",
                        "Not working",
                        f"{tool.description} not responding correctly",
                    )
                )
                result.recommend(f"Check {tool.command} installation")

        except (subprocess.TimeoutExpired, FileNotFoundError):
            checks.append(
                DiagnosticCheck.warning(
                    f"tool_{tool.command}",
                    "Not found",
                    f"{tool.description} not available",
                )
            )
            result.recommend(f"Install {tool.command} for {tool.description}")

    result.record(Section.EXTERNAL_TOOLS, checks)


def check_configuration(result: DiagnosticResult) -> None:
    """Check MIRI configuration files and settings."""
    checks: list[DiagnosticCheck] = []

    # Check for pyproject.toml
    pyproject_path = Path("pyproject.toml")
    if pyproject_path.exists():
        checks.append(
            DiagnosticCheck.passing(
                "pyproject_toml",
                "Found",
                "pyproject.toml configuration file exists",
            )
        )

        # Validate TOML syntax. This read `import tomli` inside the same
        # `try` as the parse and caught bare `Exception`, so on any 3.11+
        # machine without that optional package — which is every machine,
        # since nothing here installs it — a missing import was reported
        # as "pyproject.toml syntax error" and failed the run. The
        # standard library's `tomllib` is what the rest of the package
        # parses with.
        try:
            with pyproject_path.open("rb") as handle:
                tomllib.load(handle)
        except (OSError, tomllib.TOMLDecodeError) as error:
            checks.append(
                DiagnosticCheck.failing(
                    "pyproject_syntax",
                    "Invalid",
                    f"pyproject.toml syntax error: {error}",
                )
            )
            result.fail("Invalid pyproject.toml syntax")
        else:
            checks.append(
                DiagnosticCheck.passing(
                    "pyproject_syntax",
                    "Valid",
                    "pyproject.toml syntax is valid",
                )
            )
    else:
        checks.append(
            DiagnosticCheck.warning(
                "pyproject_toml",
                "Not found",
                "No pyproject.toml found in current directory",
            )
        )
        result.recommend("Create pyproject.toml for project configuration")

    # Check that the project declares a version, and declares it once.
    # This probed for a `VERSION` file and recommended "Consider using
    # centralized VERSION file" when it was absent — advice this project
    # itself no longer follows, and advice that adds a second copy of a
    # number `pyproject.toml` already carries. A version belongs in the
    # declaration the build backend reads.
    declared = _declared_project_version(pyproject_path)
    if declared:
        checks.append(
            DiagnosticCheck.passing(
                "version_declared",
                declared,
                "pyproject.toml declares a version",
            )
        )
    else:
        checks.append(
            DiagnosticCheck.warning(
                "version_declared",
                "Not declared",
                "pyproject.toml declares no version",
            )
        )
        result.recommend("Declare the version in pyproject.toml")

    if Path(VERSION_FILENAME).exists():
        checks.append(
            DiagnosticCheck.informational(
                "version_file",
                "Found",
                f"{VERSION_FILENAME} is a second copy of the version; "
                "pyproject.toml is the one the build reads",
            )
        )

    result.record(Section.CONFIGURATION, checks)


def _declared_project_version(pyproject_path: Path) -> str:
    """The version a project's pyproject declares.

    Args:
        pyproject_path: Path to the file.

    Returns:
        The declared version, or "" when the file is unreadable or
        declares none.
    """
    document = PyprojectDocument.read(pyproject_path.parent)
    if document is None or document.project is None:
        return ""
    return document.project.version


def check_file_system(result: DiagnosticResult) -> None:
    """Check file system permissions and structure."""
    checks: list[DiagnosticCheck] = []

    # Current directory permissions
    current_dir = Path.cwd()

    # Read permission
    if current_dir.is_dir():
        checks.append(
            DiagnosticCheck.passing(
                "current_dir_read",
                "Readable",
                "Current directory is readable",
            )
        )
    else:
        checks.append(
            DiagnosticCheck.failing(
                "current_dir_read",
                "Not readable",
                "Cannot read current directory",
            )
        )
        result.fail("Current directory not readable")

    # Write permission, asked of the OS rather than tested by writing.
    # The probe wrote and deleted a fixed `.miri_test_write` in the
    # caller's directory, so two runs at once raced: one deleted the
    # file the other had just written, and the second reported a
    # writable directory as unwritable and failed the run. A diagnostic
    # also has no business writing into the directory it inspects.
    if os.access(current_dir, os.W_OK):
        checks.append(
            DiagnosticCheck.passing(
                "current_dir_write",
                "Writable",
                "Current directory is writable",
            )
        )
    else:
        checks.append(
            DiagnosticCheck.failing(
                "current_dir_write",
                "Not writable",
                "Cannot write to current directory",
            )
        )
        result.fail("Current directory not writable")

    # Check common directories
    # `REQUIRED_DIRECTORIES` already declared these three.
    common_dirs = REQUIRED_DIRECTORIES
    for dir_name in common_dirs:
        dir_path = current_dir / dir_name
        if dir_path.exists():
            checks.append(
                DiagnosticCheck.passing(
                    f"dir_{dir_name}",
                    "Found",
                    f"{dir_name}/ directory exists",
                )
            )
        else:
            checks.append(
                DiagnosticCheck.informational(
                    f"dir_{dir_name}",
                    "Not found",
                    f"{dir_name}/ directory not found (optional)",
                )
            )

    result.record(Section.FILE_SYSTEM, checks)


def check_performance(result: DiagnosticResult) -> None:
    """Time how long importing the package takes.

    The check used to read:

        start_time = time.time()
        try:
            import_time = (time.time() - start_time) * 1000

    — two clock reads with nothing between them. It measured the cost of
    subtracting two floats, reported it as MIRI's import time, and could
    only ever pass; the `except` around it guarded code that cannot
    raise. The import is timed where it can actually be timed: in a
    fresh interpreter.

    Args:
        result: The run to record into.
    """
    checks: list[DiagnosticCheck] = []
    elapsed_ms = _import_milliseconds()

    if elapsed_ms is None:
        checks.append(
            DiagnosticCheck.failing(
                "import_performance",
                "Error",
                "Cannot test import performance: the import did not complete",
            )
        )
        # Fails the run with nothing listed — see `mark_unhealthy`.
        result.mark_unhealthy()
        result.record(Section.PERFORMANCE, checks)
        return

    reading = f"{elapsed_ms:.1f}ms"
    if elapsed_ms < FAST_IMPORT_MS:
        checks.append(
            DiagnosticCheck.passing(
                "import_performance", reading, "MIRI imports quickly"
            )
        )
    elif elapsed_ms < ACCEPTABLE_IMPORT_MS:
        checks.append(
            DiagnosticCheck.warning(
                "import_performance", reading, "MIRI imports slowly"
            )
        )
        result.recommend("Consider optimizing import performance")
    else:
        checks.append(
            DiagnosticCheck.failing(
                "import_performance", reading, "MIRI imports very slowly"
            )
        )
        # Listed without failing the run — see `note_issue`.
        result.note_issue("Poor import performance")

    result.record(Section.PERFORMANCE, checks)


def _import_milliseconds() -> float | None:
    """How long a fresh interpreter takes to import the package.

    Returns:
        The elapsed milliseconds, or None when the import could not be
        run at all — a missing interpreter or one that never returned.
    """
    started = time.perf_counter()
    try:
        completed = subprocess.run(
            [sys.executable, "-c", IMPORT_PROBE_ARGUMENT],
            capture_output=True,
            text=True,
            timeout=IMPORT_PROBE_TIMEOUT_SECONDS,
        )
    except (subprocess.TimeoutExpired, OSError):
        return None
    if completed.returncode != 0:
        return None
    return (time.perf_counter() - started) * MILLISECONDS_PER_SECOND
