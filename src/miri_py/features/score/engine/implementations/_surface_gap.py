"""MIRI-PY-036's reverse direction: what `api_index` fails to describe.

Until 0.8.0 the check ran one way only — every index entry had to
resolve against the installed package — so an index describing half its
package passed cleanly, and the first signal was a consumer failing to
find a symbol that exists. This module is the other direction: every
public definition the package ships must have an entry reaching it.

It needs no `execution` capability and says so in the check definition:
"the wheel carries its own sources and the comparison is a pure static
one. It sits in this check for cohesion". So it is evaluated whether or
not the run may execute code, and `MIRI-PY-036` is listed among the
policy's offline fallbacks for that reason. A linter that skipped the
whole check for want of a capability one clause does not need would
report ignorance where it had the evidence in hand.
"""

from __future__ import annotations

import re
from fnmatch import fnmatchcase
from typing import Final

from miri_framework.json_types import JsonObject, JsonValue

from .....constants.metadata import KEY_METHOD_PATTERN, SurfaceCoverage
from ..constants import (
    FIELD_API_INDEX,
    FIELD_EXCLUDE,
    FIELD_KEY_METHODS,
    FIELD_MEMBERS,
    FIELD_SURFACE_COVERAGE,
    FIELD_SURFACE_SCOPE,
)
from ..context import WheelContext
from ..findings import Violation
from ..models import CheckDefinition
from ..surface import PublicDefinition

#: Where a missing definition is missing FROM. The golden's evidence
#: note is explicit that the finding must name the index rather than
#: the module: "The module is not the defect; its absence from the
#: index is."
INDEX_LOCATION: Final[str] = "sdk-manifest.json:api_index"

#: How many names a message lists before it counts the rest. A package
#: with a wholly undescribed subtree produces hundreds, and a finding a
#: reader cannot hold is a finding they skip.
NAMES_SHOWN: Final[int] = 8


_CONSOLE_SCRIPTS_SECTION: Final[str] = "[console_scripts]"
_ENTRY_POINTS_FILE: Final[str] = "entry_points.txt"


def addressable_names(api_index: JsonObject) -> frozenset[str]:
    """Every name the index can take a consumer to.

    A top-level key addresses itself; a `module`-typed entry addresses
    its `members`, and a class entry its `key_methods`, both qualified
    by the key that reaches them. That is the walk Agent Metadata §5.4
    prescribes and the one `MIRI-PY-031` already performs for
    `key_methods`.

    Args:
        api_index: The manifest's index, as read from the wheel.

    Returns:
        Every addressable name, dotted where nesting qualifies it.
    """
    names: set[str] = set()

    def descend(prefix: str, entry: JsonValue) -> None:
        if not isinstance(entry, dict):
            return
        for field in (FIELD_MEMBERS, FIELD_KEY_METHODS):
            nested = entry.get(field)
            if not isinstance(nested, dict):
                continue
            for name, child in nested.items():
                qualified = f"{prefix}.{name}"
                names.add(qualified)
                descend(qualified, child)

    for key, entry in api_index.items():
        names.add(key)
        descend(key, entry)
    return frozenset(names)


def _spellings(definition: PublicDefinition, package: str) -> frozenset[str]:
    """The index keys that would reach one definition.

    Three spellings are live at once, and a conformant linter has to
    accept all of them.

    Bare name, because every index written before 0.8.0 keyed that way
    and the dotted keys were added backward-compatibly ("bare-name
    lookup is unaffected and no existing consumer migrates"). Holding
    those indexes to the new spelling would fail every conforming
    package in the field.

    Package-RELATIVE dotted, which is how §5.4 writes its example
    (`api.tenants.list_tenants`), and package-QUALIFIED dotted, which
    is how the committee's own `members` fixture writes its module key
    (`greetlib.formatting`). The standard's key pattern admits both and
    its own material uses both, so neither can be the one true form.

    Args:
        definition: One public definition.
        package: The import package name (`greetlib`).

    Returns:
        The keys any of which reaches it.
    """
    candidates = {definition.dotted, definition.name}
    if definition.owner:
        candidates.add(f"{definition.owner}.{definition.name}")
    if package:
        candidates.add(f"{package}.{definition.dotted}")
    return frozenset(candidates)


def console_script_targets(context: WheelContext) -> frozenset[tuple[str, str]]:
    """The (module, name) pairs the wheel declares as console scripts.

    The CLI surface belongs in the CLI standard's `--describe` and MUST
    be excluded from `api_index` (§5.4), so a console-script target
    having no entry is the required state rather than a gap.

    Args:
        context: The wheel under analysis.

    Returns:
        One pair per declared target, with the module dotted relative
        to the import package — `("app.cli", "main")` for
        `miri_py.app.cli:main`.
    """
    text = context.dist_info_text(_ENTRY_POINTS_FILE)
    root = context.described_package_root.rstrip("/")
    if not text or not root:
        return frozenset()
    targets: set[tuple[str, str]] = set()
    in_section = False
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("["):
            in_section = line == _CONSOLE_SCRIPTS_SECTION
            continue
        if not in_section or "=" not in line:
            continue
        _, _, target = line.partition("=")
        module, _, attribute = target.strip().partition(":")
        if not module.startswith(root):
            continue
        relative = module[len(root) :].lstrip(".")
        targets.add((relative, attribute.split(".", 1)[0]))
    return frozenset(targets)


def _declared_scope(manifest: JsonObject) -> tuple[bool, tuple[str, ...]]:
    """What the manifest says about how much of the package it covers.

    Args:
        manifest: The parsed sdk-manifest document.

    Returns:
        Whether the producer declared a narrower surface, and the
        patterns they declared. An absent `surface_coverage` means
        `complete`, so every manifest written before 0.8.0 keeps its
        meaning.
    """
    coverage = manifest.get(FIELD_SURFACE_COVERAGE, SurfaceCoverage.COMPLETE)
    if coverage != SurfaceCoverage.DECLARED:
        return False, ()
    scope = manifest.get(FIELD_SURFACE_SCOPE)
    if not isinstance(scope, dict):
        return True, ()
    patterns = scope.get(FIELD_EXCLUDE)
    if not isinstance(patterns, list):
        return True, ()
    return True, tuple(str(pattern) for pattern in patterns)


def _excluded(
    definition: PublicDefinition, root: str, patterns: tuple[str, ...]
) -> bool:
    """Whether a declared scope puts this definition out of bounds.

    `fnmatch`, not `pathlib`: the schema fixes the dialect because two
    implementations diverge here silently otherwise, and because
    `PurePath.full_match` arrived in 3.13 and is unavailable to a
    producer supporting 3.11. A `*` therefore crosses directory
    separators, so `api/*` matches `api/a/b.py`.

    Args:
        definition: One public definition.
        root: The import package prefix (`greetlib/`).
        patterns: The declared exclude patterns.

    Returns:
        True when a pattern matches the file the definition lives in.
    """
    relative = definition.member[len(root) :]
    return any(fnmatchcase(relative, pattern) for pattern in patterns)


def _unkeyable_method(definition: PublicDefinition) -> bool:
    """Whether the schema has nowhere to put this method.

    `key_methods` admits `^[a-z_][a-z0-9_]*$` and forbids anything
    else, so `visit_AsyncFor` — the name `ast.NodeVisitor` prescribes —
    cannot be written into a conforming manifest. Reporting it as
    undescribed would demand a document the schema refuses, and a check
    that cannot be satisfied is not a check. It is left out here and
    reported upstream rather than worked around silently.

    Args:
        definition: One public definition.

    Returns:
        True for a method whose name `key_methods` cannot key.
    """
    if definition.is_module_level:
        return False
    return not re.match(KEY_METHOD_PATTERN, definition.name)


def undescribed_definitions(
    context: WheelContext, manifest: JsonObject
) -> tuple[PublicDefinition, ...]:
    """Public definitions no `api_index` entry reaches.

    Args:
        context: The wheel under analysis.
        manifest: The parsed sdk-manifest document.

    Returns:
        The definitions the index fails to describe, in source order.
        Empty where the index covers the package, where a declared
        scope accounts for every omission, or where the manifest ships
        no index at all.
    """
    api_index = manifest.get(FIELD_API_INDEX)
    if not isinstance(api_index, dict):
        return ()
    root = context.described_package_root
    package = root.rstrip("/")
    reachable = addressable_names(api_index)
    _, patterns = _declared_scope(manifest)
    scripts = console_script_targets(context)
    missing: list[PublicDefinition] = []
    for definition in context.public_surface.definitions:
        if _spellings(definition, package) & reachable:
            continue
        if patterns and _excluded(definition, root, patterns):
            continue
        if (definition.module, definition.name) in scripts:
            continue
        if _unkeyable_method(definition):
            continue
        missing.append(definition)
    return tuple(missing)


def surface_gap_violation(
    context: WheelContext, definition: CheckDefinition, manifest: JsonObject
) -> Violation | None:
    """The one violation the reverse-direction clause reports, if any.

    One violation rather than one per name: the check's violation unit
    is "the discovery API surface", so a package whose index omits four
    hundred definitions has one defective surface, not four hundred.

    Args:
        context: The wheel under analysis.
        definition: The standard definition of MIRI-PY-036.
        manifest: The parsed sdk-manifest document.

    Returns:
        The violation, or None when the index describes the package.
    """
    missing = undescribed_definitions(context, manifest)
    if not missing:
        return None
    names = sorted({entry.dotted for entry in missing})
    shown = ", ".join(names[:NAMES_SHOWN])
    if len(names) > NAMES_SHOWN:
        shown = f"{shown}, and {len(names) - NAMES_SHOWN} more"
    return Violation.for_check(
        definition,
        f"{len(names)} public definition(s) the package exposes have no "
        f"api_index entry reaching them ({shown}). Describe them, or "
        f"declare the narrower surface with surface_coverage: declared "
        f"and surface_scope.exclude",
        location=INDEX_LOCATION,
    )
