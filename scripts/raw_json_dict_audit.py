"""Fail on a raw `dict[str, JsonValue]` written out at a call site.

A mapping spelled inline says only "some mapping". `JsonObject` and
`JsonDocument` say *why* it is one, and `core/json_types.py` states the
three boundaries where that is the honest answer — serialised output, a
foreign document, a protocol payload. Everywhere else, the keys are a
class's field names written as strings.

This does not stop anyone using a mapping. It stops the choice being
invisible: the alias has to be imported, which puts it in the diff.

Run: `python scripts/raw_json_dict_audit.py [--ceiling N]`
"""

from __future__ import annotations

import argparse
import ast
import pathlib
import sys
from dataclasses import dataclass

ROOTS = (pathlib.Path("src/miri_py"), pathlib.Path("miri-framework/src/miri_framework"))

# Where the aliases themselves are declared. `core/json_types.py` is the
# canonical one and should stay the only one; the probe is here because
# it physically cannot import it. A probe module runs inside the child
# process with the *target wheel* first on `sys.path`, so `import
# miri_py` there resolves against the wheel under analysis -- see
# `linter/checks/probes/__init__.py`. It therefore declares the alias a
# second time rather than leaving a bare `dict` in its signatures.
#
# Adding to this set is not a way past the guard. Every other file must
# import an alias, never declare one, because a locally-declared alias
# spreads a raw mapping to every site that uses the name -- which is
# exactly what this audit exists to catch.
ALIAS_HOMES = frozenset(
    {
        pathlib.Path("miri-framework/src/miri_framework/json_types.py"),
        pathlib.Path("src/miri_py/linter/checks/probes/discovery_apis.py"),
    }
)
RAW = ("dict[str, JsonValue]", "dict[str, Any]", "Dict[str, JsonValue]")


@dataclass(frozen=True)
class Site:
    """One raw mapping annotation."""

    path: str
    line: int
    text: str


def _sites() -> list[Site]:
    """Every raw mapping annotation outside the alias modules."""
    found: list[Site] = []
    for path in sorted([f for root in ROOTS for f in root.rglob("*.py")]):
        if path in ALIAS_HOMES:
            continue
        tree = ast.parse(path.read_text())
        rel = str(path.relative_to(path.parts[0] + "/" + path.parts[1]))
        for node in ast.walk(tree):
            annotation = None
            if isinstance(node, ast.AnnAssign):
                # A type alias hides on the VALUE side:
                # `PatternRecord: TypeAlias = dict[str, Any]` annotates
                # the name as `TypeAlias` and puts the mapping in the
                # assignment. Reading only `node.annotation` walked past
                # every alias — which is where a raw mapping is least
                # visible, because the name then spreads it to every
                # site that uses it. This audit had that hole until an
                # alias it should have caught turned up by hand.
                annotation = node.annotation
                if ast.unparse(annotation) == "TypeAlias" and node.value:
                    annotation = node.value
            elif isinstance(node, ast.Assign) and len(node.targets) == 1:
                # And the bare form: `PatternRecord = dict[str, Any]`.
                if isinstance(node.targets[0], ast.Name):
                    annotation = node.value
            elif isinstance(node, ast.arg):
                annotation = node.annotation
            elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                annotation = node.returns
            if annotation is None:
                continue
            text = ast.unparse(annotation)
            if any(raw in text for raw in RAW):
                found.append(Site(rel, node.lineno, text[:60]))
    return found


def main() -> None:
    """Report, and fail above the ceiling."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ceiling", type=int, default=None)
    args = parser.parse_args()

    sites = _sites()
    print(f"  RAW STR-KEYED MAPPING ANNOTATIONS: {len(sites)}")
    for site in sites:
        print(f"    {site.path}:{site.line}  {site.text}")

    if args.ceiling is None:
        return
    if len(sites) > args.ceiling:
        print(
            f"\n  Above the ceiling ({len(sites)} > {args.ceiling}). Use a "
            "model, or `JsonObject` / `JsonDocument` from "
            "`core/json_types.py` — which says which boundary this is.",
            file=sys.stderr,
        )
        raise SystemExit(1)
    if len(sites) < args.ceiling:
        print(f"  Under the ceiling ({len(sites)} < {args.ceiling}) - lower it.")
        return
    print(f"  Holds at {args.ceiling}.")


if __name__ == "__main__":
    main()
