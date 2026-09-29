"""Execution-required checks (MIRI-PY-015, 035, 036, 040).

These run wheel code in a child process (NOT a security boundary; see
subprocess_runner) and therefore execute only
when the run has the ``execution`` capability; otherwise the runner skips
them with ``execution_disabled`` per the standard's requirements field.
"""

from __future__ import annotations

import json
import re
import shutil
import tempfile
from pathlib import Path
from typing import Final

from ..context import AGENT_METADATA_DIR, WheelContext
from ..findings import CheckOutcome, SkipReason, Violation
from ..models import CheckDefinition
from ..probes import discovery_apis, runtime_warnings
from ..subprocess_runner import extract_wheel, run_probe, run_untrusted_code
from ._shared import _single_violation
from .deprecation import _wheel_deprecation_markers

# The package-level discovery functions the wheel-extensions spec §6.1
# requires in the main __init__.py.
DISCOVERY_FUNCTIONS: Final[tuple[str, ...]] = (
    "get_examples_dir",
    "get_docs_dir",
    "get_templates_dir",
    "get_agent_metadata",
    "list_examples",
    "show_quickstart",
    "get_usage_guide",
)

# Examples whose source references external credentials are exempt from
# execution per the check's own wording ("except external credentials").
_CREDENTIAL_PATTERN: Final[re.Pattern[str]] = re.compile(
    r"(?:API_KEY|TOKEN|SECRET|PASSWORD|CREDENTIAL)", re.IGNORECASE
)

# Miri-specific dist-info files stripped for the degradation test.
_MIRI_DIST_INFO_FILES: Final[tuple] = (
    "AGENT_EXAMPLES.json",
    "TEMPLATES.json",
    "USAGE_PATTERNS.md",
    "API_REFERENCE.json",
    "AGENT_GUIDE.md",
)


def _top_level_package(context: WheelContext) -> str | None:
    """The wheel's main importable package name.

    Delegates to the context's multi-package-aware resolution — the
    candidate matching the declared distribution name wins, so a wheel
    shipping an extra library package (as miri-py ships miri_framework)
    probes its product package, not whichever name sorts first.

    Args:
        context: The wheel under analysis.

    Returns:
        The import name, or None when the wheel ships none.
    """
    return context.package_import_name or None


def check_examples_runnable(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-015: every example compiles and executes in the child process.

    Credential-requiring examples are compile-checked but exempt from
    execution, per the check's wording.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    examples = context.discoverable_example_files
    population = (
        len(examples) if definition.severity.population_unit is not None else None
    )
    if not examples:
        return _single_violation(definition, context, ["no examples to execute"])
    violations: list[Violation] = []
    with tempfile.TemporaryDirectory(prefix="miri-exec-") as staging:
        wheel_root = extract_wheel(context.wheel_path, Path(staging))
        for member in examples:
            source = context.read_text(member) or ""
            try:
                compile(source, member, "exec")
            except SyntaxError as exc:
                violations.append(
                    Violation.for_check(
                        definition, f"does not compile: {exc}", location=member
                    )
                )
                continue
            if _CREDENTIAL_PATTERN.search(source):
                continue  # external-credentials exemption: compile-only
            # Two details decide whether this check means anything.
            # run_name: without it runpy sets __name__ to '<run_path>',
            # every `if __name__ == "__main__"` guard stays shut, and the
            # check passes on nothing but a clean import.
            # sys.argv: the bootstrap is invoked as `python -c <src> <root>
            # <payload>`, so an example reading argv would find the
            # linter's own internals sitting where its arguments go. The
            # contract promises no argv, so argv is what a bare
            # `python example.py` would give: the script path alone.
            script = str(wheel_root / member)
            result = run_untrusted_code(
                f"import runpy, sys; sys.argv = [{script!r}]; "
                f"runpy.run_path({script!r}, run_name='__main__')",
                wheel_root,
            )
            if not result.ok:
                violations.append(
                    Violation.for_check(
                        definition,
                        f"fails to execute: {result.failure_reason}",
                        location=member,
                    )
                )
    if violations:
        return CheckOutcome.failed(definition, violations, population=population)
    return CheckOutcome.passed(definition)


def check_runtime_warnings(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-035: calling deprecated interfaces emits DeprecationWarning.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    markers = _wheel_deprecation_markers(context)
    if not markers:
        # Conditional: nothing is marked deprecated, so no runtime
        # warning is expected to fire.
        return CheckOutcome.skipped(definition, SkipReason.CONDITION_NOT_APPLICABLE)
    population = (
        len(markers) if definition.severity.population_unit is not None else None
    )
    targets = [marker.qualified_name for marker in markers]
    with tempfile.TemporaryDirectory(prefix="miri-exec-") as staging:
        wheel_root = extract_wheel(context.wheel_path, Path(staging))
        result = run_probe(runtime_warnings, wheel_root, [targets])
    if not result.ok:
        return _single_violation(
            definition,
            context,
            [f"could not probe deprecated interfaces: {result.failure_reason}"],
        )
    silent = json.loads(result.stdout or "[]")
    violations = [
        Violation.for_check(definition, detail, location=qualified)
        for qualified, detail in silent
    ]
    if violations:
        return CheckOutcome.failed(definition, violations, population=population)
    return CheckOutcome.passed(definition)


def check_discovery_apis(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-036: discovery functions importable and returning coherent data.

    Also implements the v0.2 manifest↔surface clause: every sdk-manifest
    api_index entry must resolve against the installed package, and listed
    method parameters must agree with the object's actual
    ``inspect.signature`` — the manifest may not describe an API the wheel
    does not ship.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    package = _top_level_package(context)
    if package is None:
        return _single_violation(definition, context, ["no importable package found"])
    with tempfile.TemporaryDirectory(prefix="miri-exec-") as staging:
        wheel_root = extract_wheel(context.wheel_path, Path(staging))
        result = run_probe(
            discovery_apis, wheel_root, [package, list(DISCOVERY_FUNCTIONS)]
        )
    if not result.ok:
        return _single_violation(
            definition,
            context,
            [f"discovery probe failed: {result.failure_reason}"],
        )
    problems = json.loads(result.stdout or "[]")
    if problems:
        return _single_violation(definition, context, problems)
    return CheckOutcome.passed(definition)


def check_graceful_degradation(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-040: the package imports with all Miri metadata stripped.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    package = _top_level_package(context)
    if package is None:
        return _single_violation(definition, context, ["no importable package found"])
    with tempfile.TemporaryDirectory(prefix="miri-exec-") as staging:
        wheel_root = extract_wheel(context.wheel_path, Path(staging))
        for path in list(wheel_root.rglob(AGENT_METADATA_DIR)):
            if path.is_dir():
                shutil.rmtree(path)
        for path in list(wheel_root.rglob("examples")) + list(
            wheel_root.rglob("templates")
        ):
            if path.is_dir():
                shutil.rmtree(path)
        for basename in _MIRI_DIST_INFO_FILES:
            for path in wheel_root.rglob(basename):
                path.unlink(missing_ok=True)
        result = run_untrusted_code(f"import {package}", wheel_root)
    if not result.ok:
        return _single_violation(
            definition,
            context,
            [f"import fails with Miri metadata stripped: {result.failure_reason}"],
        )
    return CheckOutcome.passed(definition)
