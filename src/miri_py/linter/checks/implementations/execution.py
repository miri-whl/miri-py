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
from ..subprocess_runner import extract_wheel, run_untrusted_code
from ._shared import _single_violation
from .deprecation import _wheel_deprecation_markers

# The package-level discovery functions the wheel-extensions spec §6.1
# requires in the main __init__.py.
DISCOVERY_FUNCTIONS: Final[tuple] = (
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

    Args:
        context: The wheel under analysis.

    Returns:
        The dist-info top_level.txt entry when present, else the first
        top-level directory carrying an __init__.py; None when neither.
    """
    if context.dist_info is not None:
        text = context.read_text(f"{context.dist_info}/top_level.txt")
        if text:
            names = [line.strip() for line in text.splitlines() if line.strip()]
            if names:
                return names[0]
    for name in sorted(context.names):
        parts = name.split("/")
        if len(parts) == 2 and parts[1] == "__init__.py":
            return parts[0]
    return None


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
    examples = context.example_files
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
            result = run_untrusted_code(
                f"import runpy; runpy.run_path({str(wheel_root / member)!r})",
                wheel_root,
            )
            if not result.ok:
                reason = (
                    "timed out"
                    if result.timed_out
                    else (
                        result.stderr.strip().splitlines()[-1]
                        if result.stderr.strip()
                        else f"exit {result.returncode}"
                    )
                )
                violations.append(
                    Violation.for_check(
                        definition, f"fails to execute: {reason}", location=member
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
    payload = f"""
import importlib
import json
import warnings

silent = []
for qualified in {targets!r}:
    # Resolve the longest importable module prefix, then walk the remaining
    # attributes: 'pkg.mod.Class.method' imports 'pkg.mod' and walks
    # Class.method (rpartition would try to import 'pkg.mod.Class').
    parts = qualified.split(".")
    module = None
    attributes = []
    for cut in range(len(parts), 0, -1):
        try:
            module = importlib.import_module(".".join(parts[:cut]))
            attributes = parts[cut:]
            break
        except Exception:
            continue
    if module is None:
        silent.append([qualified, "unresolvable: no importable module prefix"])
        continue
    # Attribute access happens inside the recording context: PEP 702
    # deprecations on module attributes and properties warn at access time,
    # not call time.
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        resolution_error = None
        target = module
        try:
            for attribute in attributes:
                target = getattr(target, attribute)
        except Exception as exc:
            resolution_error = f"unresolvable: {{exc}}"
        if resolution_error is None and callable(target):
            try:
                target()
            except Exception:
                pass  # the warning fires before the body; call errors are fine
    if resolution_error is not None:
        silent.append([qualified, resolution_error])
    elif not any(issubclass(w.category, DeprecationWarning) for w in caught):
        silent.append([qualified, "no DeprecationWarning emitted"])
print(json.dumps(silent))
"""
    with tempfile.TemporaryDirectory(prefix="miri-exec-") as staging:
        wheel_root = extract_wheel(context.wheel_path, Path(staging))
        result = run_untrusted_code(payload, wheel_root)
    if not result.ok:
        return _single_violation(
            definition,
            context,
            [f"could not probe deprecated interfaces: {result.stderr.strip()[:200]}"],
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
    payload = f"""
import importlib
import inspect
import json
import pathlib

problems = []


def _resolve(package, entry_name, entry):
    module = package
    file_path = entry.get("file", "")
    if file_path.endswith(".py"):
        dotted = file_path[:-3].replace("/", ".")
        if dotted.endswith(".__init__"):
            dotted = dotted[: -len(".__init__")]
        candidate = package.__name__ + ("." + dotted if dotted else "")
        try:
            module = importlib.import_module(candidate)
        except Exception:
            module = package
    return getattr(module, entry_name, getattr(package, entry_name, None))


def _signature_names(target):
    try:
        return set(inspect.signature(target).parameters)
    except (TypeError, ValueError):
        return None


def _check_parameters(owner_label, declared, target):
    actual = _signature_names(target)
    if actual is None:
        return
    for parameter in declared or []:
        declared_name = parameter.get("name")
        if declared_name and declared_name not in actual and declared_name != "self":
            problems.append(
                f"{{owner_label}}: declared parameter "
                f"{{declared_name!r}} not in actual signature"
            )


try:
    package = importlib.import_module({package!r})
except Exception as exc:
    problems.append(f"package import failed: {{exc}}")
else:
    for name in {list(DISCOVERY_FUNCTIONS)!r}:
        function = getattr(package, name, None)
        if not callable(function):
            problems.append(f"{{name}} missing or not callable")
    if not problems:
        try:
            if not isinstance(package.get_agent_metadata(), dict):
                problems.append("get_agent_metadata() did not return a dict")
            if not isinstance(package.list_examples(), list):
                problems.append("list_examples() did not return a list")
        except Exception as exc:
            problems.append(f"discovery call failed: {{exc}}")

    # v0.2 manifest↔surface verification: api_index entries must exist.
    manifest_path = (
        pathlib.Path(package.__file__).parent / "agent-metadata" / "sdk-manifest.json"
    )
    if manifest_path.exists():
        try:
            manifest = json.loads(manifest_path.read_text())
        except ValueError:
            manifest = None
            problems.append("sdk-manifest.json unreadable in installed package")
        for entry_name, entry in ((manifest or {{}}).get("api_index") or {{}}).items():
            if not isinstance(entry, dict):
                continue
            target = _resolve(package, entry_name, entry)
            if target is None:
                problems.append(
                    f"api_index entry {{entry_name!r}} does not resolve "
                    "against the installed package"
                )
                continue
            if entry.get("type") == "function":
                _check_parameters(entry_name, entry.get("parameters"), target)
            elif entry.get("type") == "class":
                for method_name, method in (entry.get("methods") or {{}}).items():
                    method_target = getattr(target, method_name, None)
                    if method_target is None:
                        problems.append(
                            f"api_index {{entry_name}}.{{method_name}} not "
                            "present on the installed class"
                        )
                        continue
                    _check_parameters(
                        f"{{entry_name}}.{{method_name}}",
                        (method or {{}}).get("parameters"),
                        method_target,
                    )
print(json.dumps(problems))
"""
    with tempfile.TemporaryDirectory(prefix="miri-exec-") as staging:
        wheel_root = extract_wheel(context.wheel_path, Path(staging))
        result = run_untrusted_code(payload, wheel_root)
    if not result.ok:
        return _single_violation(
            definition,
            context,
            [f"discovery probe failed: {result.stderr.strip()[:200]}"],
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
        detail = (
            result.stderr.strip().splitlines()[-1]
            if result.stderr.strip()
            else "import failed"
        )
        return _single_violation(
            definition,
            context,
            [f"import fails with Miri metadata stripped: {detail}"],
        )
    return CheckOutcome.passed(definition)
