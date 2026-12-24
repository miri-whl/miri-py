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
        pathlib.Path("src/miri_py/features/score/engine/probes/discovery_apis.py"),
    }
)
RAW = ("dict[str, JsonValue]", "dict[str, Any]", "Dict[str, JsonValue]")

# `_miri.py` is the discovery module generate writes into every producer's
# package, from `templates/discovery_module.py.tmpl`; these two copies are
# its output. It runs in packages that do not depend on miri, so it cannot
# import miri's aliases and defines its own `JsonValue`; its
# `dict[str, JsonValue]` is the template's, which has a test of its own
# (tests/unit/core/generation/test_templates.py). So the copies are not
# counted here, as in `bare_generic_audit.py`, `untyped_audit.py` and
# `house-rules.toml`.
GENERATED = frozenset({"_miri.py"})

# The three spellings above are substring-matched, which is why a fourth
# shape walked past this gate for as long as it existed: a str-keyed
# dict whose value is a union of plain scalars. `dict[str, str | int]`
# is not "some mapping of strings to strings" — a union in the value
# position means the keys are not interchangeable, which is a record
# with its field names written as strings. The report template was
# handed a `list[dict[str, str | int]]` of label/value/percent/tier and
# read it by dot access beside five typed models doing the same job.
#
# A union of model types is left alone: `dict[str, FileAnalysis |
# FailedAnalysis]` is a genuine mapping whose values happen to have two
# shapes. The signal is scalars, so only these count as leaves.
SCALARS = frozenset({"str", "int", "float", "bool", "bytes", "None", "complex"})

# `@model_serializer` returns are exempt, and not as a special case:
# this file's own docstring names serialised output as one of the three
# honest boundaries. Pydantic requires that method to return a mapping,
# and the one in `parsers/analysis/nodes.py` annotates it
# `dict[str, str | bool]` because that is exactly what the model's three
# fields serialise to. Replacing it with an alias would lose precision
# to satisfy a gate that was meant to protect precision.
SERIALIZER_DECORATORS = frozenset({"model_serializer", "field_serializer"})


@dataclass(frozen=True)
class Site:
    """One raw mapping annotation."""

    path: str
    line: int
    text: str


def _union_leaves(node: ast.expr) -> list[str]:
    """Every member of a union annotation, flattened.

    Args:
        node: The value side of a `dict[str, ...]` annotation.

    Returns:
        The union's members as source text, or a single-item list when
        the annotation is not a union.
    """
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return _union_leaves(node.left) + _union_leaves(node.right)
    if isinstance(node, ast.Subscript) and ast.unparse(node.value).endswith("Union"):
        inner = node.slice
        parts = inner.elts if isinstance(inner, ast.Tuple) else [inner]
        return [leaf for part in parts for leaf in _union_leaves(part)]
    return [ast.unparse(node)]


def _is_scalar_record(annotation: ast.expr) -> bool:
    """Whether this annotates a str-keyed dict of unioned scalars.

    Args:
        annotation: Any annotation node.

    Returns:
        True for `dict[str, <scalar> | <scalar>]` at any nesting depth,
        which is a record with its field names spelled as strings.
    """
    for node in ast.walk(annotation):
        if not isinstance(node, ast.Subscript):
            continue
        if ast.unparse(node.value) not in {"dict", "Dict"}:
            continue
        if not isinstance(node.slice, ast.Tuple) or len(node.slice.elts) != 2:
            continue
        key, value = node.slice.elts
        if ast.unparse(key) != "str":
            continue
        leaves = _union_leaves(value)
        if len(leaves) > 1 and all(leaf in SCALARS for leaf in leaves):
            return True
    return False


def _serializers(tree: ast.Module) -> set[int]:
    """Line numbers of functions Pydantic calls to serialise a model.

    Args:
        tree: The parsed module.

    Returns:
        The `lineno` of every decorated serializer, so its return
        annotation and its locals can be skipped.
    """
    # `getattr`, because `ast.walk` yields nodes with no position of
    # their own — `ast.arguments` and the operator singletons among them.
    return {
        line
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
        and any(
            _decorator_name(d) in SERIALIZER_DECORATORS for d in node.decorator_list
        )
        for child in ast.walk(node)
        if (line := getattr(child, "lineno", None)) is not None
    }


def _decorator_name(decorator: ast.expr) -> str:
    """A decorator's bare name, however it is written.

    `@model_serializer`, `@model_serializer(mode="wrap")` and
    `@pydantic.model_serializer` all name the same thing, and the
    middle form is the one that matters: unparsing it yields
    `model_serializer(mode='wrap')`, so matching the text against a
    set of names silently never fires.

    Args:
        decorator: The decorator expression.

    Returns:
        Its final attribute name, with any call arguments dropped.
    """
    node = decorator.func if isinstance(decorator, ast.Call) else decorator
    if isinstance(node, ast.Attribute):
        return node.attr
    return node.id if isinstance(node, ast.Name) else ""


def _sites() -> list[Site]:
    """Every raw mapping annotation outside the alias and generated modules."""
    found: list[Site] = []
    for path in sorted([f for root in ROOTS for f in root.rglob("*.py")]):
        if path in ALIAS_HOMES or path.name in GENERATED:
            continue
        tree = ast.parse(path.read_text())
        serialising = _serializers(tree)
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
            if (
                any(raw in text for raw in RAW)
                or node.lineno not in serialising
                and _is_scalar_record(annotation)
            ):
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
