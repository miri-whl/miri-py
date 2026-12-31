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
from typing import Final, NamedTuple

from pydantic import TypeAdapter

from miri_framework.documents import ExpectedEntry, InstalledSurface
from miri_framework.json_types import JsonValue

from ..constants import FILE_SDK_MANIFEST
from ..context import AGENT_METADATA_DIR, WheelContext
from ..findings import CheckOutcome, SkipReason, Violation
from ..models import CheckDefinition
from ..probes import discovery_apis, runtime_warnings
from ..subprocess_runner import extract_wheel, run_probe, run_untrusted_code
from ._shared import _single_violation, _unprovisioned
from ._surface_gap import surface_gap_violation
from .deprecation import _wheel_deprecation_markers

#: Where the names MIRI-PY-036 looks for are written for its probe. A
#: file, because an argument may not hold a large index: Linux stops one
#: at 128 KB.
EXPECTED_ENTRIES_FILE: Final[str] = "expected-entries.json"
_EXPECTED_ENTRIES: Final[TypeAdapter[tuple[ExpectedEntry, ...]]] = TypeAdapter(
    tuple[ExpectedEntry, ...]
)

ERROR_MANIFEST_UNREADABLE: Final[str] = (
    f"{FILE_SDK_MANIFEST} unreadable in installed package"
)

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
#
# UPPERCASE and word-bounded, which is narrower than it looks and much
# narrower than it was. The pattern was case-INSENSITIVE and matched
# anywhere, so `tokenize`, `for token in tokens`, `secrets.token_hex()`
# and the phrase "token bucket" in a docstring all bought an exemption.
# One reporter had all 72 of their examples exempt and none executed
# (miri-py #50).
#
# The check's own example of a documented placeholder is `YOUR_API_KEY`,
# which is the convention this matches: a credential placeholder is
# written as an uppercase identifier, and prose about tokens is not.
# It still cannot see an example that hides its credential need behind
# a helper, and no text match can; that wants a declaration from the
# producer, which is the other half of #50 and not ours to invent.
_CREDENTIAL_PATTERN: Final[re.Pattern[str]] = re.compile(
    r"\b[A-Z0-9_]*(?:API_KEY|TOKEN|SECRET|PASSWORD|CREDENTIAL)[A-Z0-9_]*\b"
)

# Miri-specific dist-info files stripped for the degradation test.
_MIRI_DIST_INFO_FILES: Final[tuple[str, ...]] = (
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
    population = definition.severity.population(len(examples))
    if not examples:
        return _single_violation(definition, context, ["no examples to execute"])
    violations: list[Violation] = []
    # Counted, because "every example exits zero" says nothing when the
    # number of examples that ran is zero. 015 reported pass, T1 and
    # full weight on a package where all 72 were exempt (miri-py #50).
    executed: list[str] = []
    exempt: list[str] = []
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
                exempt.append(member)
                continue  # external-credentials exemption: compile-only
            executed.append(member)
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
        # These build their own outcome rather than going through
        # `_single_violation`, so the dependency guard is applied here
        # too: code that cannot import a module the WHEEL declares has
        # found nothing wrong with the wheel (#42).
        unprovisioned = _unprovisioned(
            definition, context, [v.message for v in violations]
        )
        if unprovisioned is not None:
            return unprovisioned
        return CheckOutcome.failed(definition, violations, population=population)
    if exempt and not executed:
        # Nothing ran, so execution established nothing. Passing here is
        # the vacuous conformance this project reports to the committee
        # about other clauses, and a pass is what it did.
        return CheckOutcome.unimplemented(
            definition,
            blocker=(
                f"all {len(exempt)} example(s) are exempt from execution "
                f"under the external-credentials clause, so none ran and T1 "
                f"is unassessed; this linter decides the exemption by "
                f"matching the source for an uppercase credential "
                f"placeholder and offers a producer no way to declare it"
            ),
        )
    # A pass says how much of the population it rests on. "3 of 74 ran"
    # and "74 of 74 ran" are both a clean T1 under the clause, and a
    # producer gating a release on the pass cannot act on the first the
    # way they would on the second (miri-py #50, second round: the
    # narrowed pattern took one reporter from 0 executed to 3 of 74, and
    # the report still read the same as a full run).
    ran = f"{len(executed)} of {len(examples)} example(s) executed"
    return CheckOutcome.passed(
        definition,
        evidence=f"{ran}, {len(exempt)} exempt" if exempt else ran,
    )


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
    population = definition.severity.population(len(markers))
    targets: list[JsonValue] = [marker.qualified_name for marker in markers]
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
        # These build their own outcome rather than going through
        # `_single_violation`, so the dependency guard is applied here
        # too: code that cannot import a module the WHEEL declares has
        # found nothing wrong with the wheel (#42).
        unprovisioned = _unprovisioned(
            definition, context, [v.message for v in violations]
        )
        if unprovisioned is not None:
            return unprovisioned
        return CheckOutcome.failed(definition, violations, population=population)
    return CheckOutcome.passed(definition)


def _discovery_outcome(
    definition: CheckDefinition,
    context: WheelContext,
    problems: list[str],
    gap: Violation | None,
) -> CheckOutcome:
    """Fold both halves of MIRI-PY-036 into one outcome.

    The violation unit is "the discovery API surface", so a package
    that both omits definitions and ships a phantom entry has one
    defective surface rather than two violations. The location follows
    the evidence: where the index is the only thing at fault the
    finding names `api_index`, because the golden is explicit that a
    missing definition is missing FROM the index rather than wrong in
    the module it lives in.

    Args:
        definition: The standard definition of MIRI-PY-036.
        context: The wheel under analysis.
        problems: Findings from the probe, if it ran.
        gap: The reverse-direction violation, when there is one.

    Returns:
        A failed outcome, or a passed one when nothing was found.
    """
    if gap is None and not problems:
        return CheckOutcome.passed(definition)
    if gap is None:
        return _single_violation(definition, context, problems)
    if not problems:
        return CheckOutcome.failed(definition, [gap])
    return CheckOutcome.failed(
        definition,
        [
            Violation.for_check(
                definition,
                "; ".join([*problems, gap.message]),
                location=context.wheel_path.name,
            )
        ],
    )


class _IndexClaims(NamedTuple):
    """What the extracted package's manifest says the package has.

    Attributes:
        entries: Each `api_index` entry to look for.
        problems: What is wrong with the manifest itself.
    """

    entries: tuple[ExpectedEntry, ...] = ()
    problems: tuple[str, ...] = ()


def _index_claims(package_root: Path) -> _IndexClaims:
    """Read the manifest an installed package would carry.

    From the package's own folder, so a namespace package, whose manifest
    sits in a package below it, claims nothing here.

    Args:
        package_root: The top-level package in the extracted wheel.

    Returns:
        Its claims; none when it ships no manifest.
    """
    manifest = package_root / AGENT_METADATA_DIR / FILE_SDK_MANIFEST
    if not manifest.exists():
        return _IndexClaims()
    try:
        surface = InstalledSurface.read(
            json.loads(manifest.read_text(encoding="utf-8"))
        )
    except ValueError:
        surface = None
    if surface is None:
        return _IndexClaims(problems=(ERROR_MANIFEST_UNREADABLE,))
    return _IndexClaims(surface.expected())


def check_discovery_apis(
    context: WheelContext, definition: CheckDefinition
) -> CheckOutcome:
    """MIRI-PY-036: discovery functions and api_index, in both directions.

    Three clauses. The §6.1 discovery functions must be importable and
    return coherent data; every api_index entry must resolve against
    the installed package, with listed method parameters agreeing with
    the object's actual ``inspect.signature``; and — added at 0.8.0 —
    every public definition the package exposes must have an entry
    reaching it, unless a declared `surface_scope` excludes it.

    The first two need `execution`. The third does not, and the
    definition says so outright, so it runs on every pass. What the
    capability decides is only what happens when the static half comes
    back clean: with execution the probe settles the rest, and without
    it the check FORFEITS rather than passing on half the evidence.
    Both halves run when both can, because short-circuiting on the
    static one hides every phantom entry behind a missing definition.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of this check.

    Returns:
        The check outcome (pass, fail with violations, or skip).
    """
    manifest = context.shipped.manifest
    gap = (
        None
        if manifest is None
        else surface_gap_violation(context, definition, manifest)
    )
    if not context.execution_allowed:
        if gap is not None:
            return CheckOutcome.failed(definition, [gap])
        return CheckOutcome.skipped(definition, SkipReason.EXECUTION_DISABLED)
    package = _top_level_package(context)
    if package is None:
        return _discovery_outcome(
            definition, context, ["no importable package found"], gap
        )
    with tempfile.TemporaryDirectory(prefix="miri-exec-") as staging:
        wheel_root = extract_wheel(context.wheel_path, Path(staging) / "wheel")
        claims = _index_claims(wheel_root / package)
        expected = Path(staging) / EXPECTED_ENTRIES_FILE
        expected.write_bytes(_EXPECTED_ENTRIES.dump_json(claims.entries))
        result = run_probe(
            discovery_apis,
            wheel_root,
            [package, list(DISCOVERY_FUNCTIONS), list(claims.problems), str(expected)],
        )
    if not result.ok:
        return _discovery_outcome(
            definition,
            context,
            [f"discovery probe failed: {result.failure_reason}"],
            gap,
        )
    return _discovery_outcome(
        definition, context, json.loads(result.stdout or "[]"), gap
    )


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
