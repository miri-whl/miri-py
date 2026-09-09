"""Analyzing the classes and functions a module defines.

The eleven routines that turn one `ast.ClassDef` or `ast.FunctionDef`
into the analysis the metadata is built from — 268 lines of a 769-line
parser class.

These were briefly a mixin, on the belief that they needed the parser's
shared helpers. They did not: all five of those helpers
(`_get_name`, `_get_type_annotation`, `_has_decorator`,
`_analyze_value`, `_get_type_parameters`) read no parser state either,
and now live in `nodes.py` as functions. Nothing here touches a parser,
so nothing here is a method, and the five `Any`-typed attributes that
declared the mixin's contract are gone with it.
"""

from __future__ import annotations

import ast

from .complexity import calculate_function_complexity
from .nodes import (
    AnalysisDocument,
    AnalyzedParameter,
    ParameterKind,
    describe_value,
    dotted_name,
    has_decorator,
    type_annotation,
    type_parameters,
)


def analyze_class(node: ast.ClassDef) -> AnalysisDocument:
    """Analyze a class AST node with comprehensive information."""
    class_info: AnalysisDocument = {
        "name": node.name,
        "docstring": ast.get_docstring(node),
        "line_number": node.lineno,
        "methods": {},
        "class_variables": {},
        "instance_variables": {},
        "properties": {},
        "bases": [dotted_name(base) for base in node.bases],
        "decorators": [dotted_name(dec) for dec in node.decorator_list],
        "is_abstract": is_abstract_class(node),
        "is_dataclass": has_decorator(node, "dataclass"),
        "metaclass": get_metaclass(node),
        "type_parameters": (
            type_parameters(node) if hasattr(node, "type_params") else []
        ),
    }

    # Analyze class body
    for item in node.body:
        if isinstance(item, ast.FunctionDef):
            method_info = analyze_method(item)
            class_info["methods"][item.name] = method_info

            # Check if it's a property
            if has_decorator(item, "property"):
                class_info["properties"][item.name] = method_info

        elif isinstance(item, ast.AsyncFunctionDef):
            method_info = analyze_async_method(item)
            class_info["methods"][item.name] = method_info

        elif isinstance(item, ast.Assign):
            # Class variables
            for target in item.targets:
                if isinstance(target, ast.Name):
                    class_info["class_variables"][target.id] = describe_value(
                        item.value
                    )

        elif isinstance(item, ast.AnnAssign):
            # Annotated class variables
            if isinstance(item.target, ast.Name):
                class_info["class_variables"][item.target.id] = {
                    "type_annotation": type_annotation(item.annotation),
                    "value": (describe_value(item.value) if item.value else None),
                }

    # Analyze inheritance hierarchy
    class_info["mro"] = analyze_method_resolution_order(node)

    return class_info


def is_abstract_class(node: ast.ClassDef) -> bool:
    """Check if a class is abstract (has ABC as base or abstractmethod decorators)."""
    # Check if inherits from ABC
    for base in node.bases:
        base_name = dotted_name(base)
        if "ABC" in base_name or "Abstract" in base_name:
            return True

    # Check for abstractmethod decorators
    for item in node.body:
        if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef):
            if has_decorator(item, "abstractmethod"):
                return True

    return False


def get_metaclass(node: ast.ClassDef) -> str | None:
    """Extract metaclass from class definition."""
    for keyword in node.keywords:
        if keyword.arg == "metaclass":
            return dotted_name(keyword.value)
    return None


def analyze_method_resolution_order(node: ast.ClassDef) -> list[str]:
    """Analyze method resolution order (simplified)."""
    mro = [node.name]
    for base in node.bases:
        base_name = dotted_name(base)
        if base_name not in mro:
            mro.append(base_name)
    return mro


def analyze_function(node: ast.FunctionDef) -> AnalysisDocument:
    """Analyze a function AST node with comprehensive signature information."""
    func_info: AnalysisDocument = {
        "name": node.name,
        "docstring": ast.get_docstring(node),
        "line_number": node.lineno,
        "return_type": (type_annotation(node.returns) if node.returns else None),
        "decorators": [dotted_name(dec) for dec in node.decorator_list],
        "is_async": False,
        "is_generator": is_generator_function(node),
        "is_property": has_decorator(node, "property"),
        "is_staticmethod": has_decorator(node, "staticmethod"),
        "is_classmethod": has_decorator(node, "classmethod"),
        "complexity": calculate_function_complexity(node),
    }

    # One implementation, not two. This held a 60-line inline walk of
    # `node.args` that duplicated `analyze_parameters` — and the two
    # copies had already diverged: this one missed positional-only
    # parameters and left `position` off everything but the plain
    # positionals, while `analyze_parameters` (which methods reach
    # through `analyze_function_base`) read `args.args` alone. So a
    # function and a method with identical signatures were described
    # differently, and neither matched inspect.signature.
    func_info["parameters"] = analyze_parameters(node.args)

    return func_info


def analyze_method(node: ast.FunctionDef) -> AnalysisDocument:
    """Analyze a method (function inside a class)."""
    method_info = analyze_function(node)
    method_info["is_method"] = True

    # Determine method type
    if method_info["name"] == "__init__":
        method_info["method_type"] = "constructor"
    elif method_info["name"].startswith("__") and method_info["name"].endswith("__"):
        method_info["method_type"] = "dunder"
    elif method_info["name"].startswith("_"):
        method_info["method_type"] = "private"
    else:
        method_info["method_type"] = "public"

    return method_info


def analyze_async_function(node: ast.AsyncFunctionDef) -> AnalysisDocument:
    """Analyze an async function."""
    # Convert to regular function analysis and mark as async
    func_info = analyze_function_base(node)
    func_info["is_async"] = True
    return func_info


def analyze_async_method(node: ast.AsyncFunctionDef) -> AnalysisDocument:
    """Analyze an async method."""
    method_info = analyze_async_function(node)
    method_info["is_method"] = True
    return method_info


def analyze_function_base(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
) -> AnalysisDocument:
    """Base function analysis for both sync and async functions."""
    return {
        "name": node.name,
        "docstring": ast.get_docstring(node),
        "line_number": node.lineno,
        "parameters": analyze_parameters(node.args),
        "return_type": (type_annotation(node.returns) if node.returns else None),
        "decorators": [dotted_name(dec) for dec in node.decorator_list],
        "is_async": isinstance(node, ast.AsyncFunctionDef),
        "complexity": calculate_function_complexity(node),
    }


def analyze_parameters(args: ast.arguments) -> list[AnalyzedParameter]:
    """Every parameter of a callable, in signature order.

    Previously this read `args.args` alone and called itself
    comprehensive. For `def f(a, /, b, *args, c=1, **kwargs)` it
    recorded one parameter of six — positional-only, `*args`,
    keyword-only and `**kwargs` were all dropped. MIRI-PY-036 checks
    manifest entries against `inspect.signature`, so every callable
    using a keyword-only argument produced a mismatch the author never
    made.

    Args:
        args: The callable's argument node.

    Returns:
        Its parameters, in the order `inspect.signature` reports them.
    """
    analyzed: list[AnalyzedParameter] = []

    def record(
        arg: ast.arg, kind: ParameterKind, default: ast.expr | None = None
    ) -> None:
        """Append one parameter, numbering it by signature position."""
        analyzed.append(
            AnalyzedParameter(
                name=arg.arg,
                type_annotation=(
                    type_annotation(arg.annotation) if arg.annotation else None
                ),
                kind=kind,
                position=len(analyzed),
                default=describe_value(default) if default is not None else None,
            )
        )

    # Positional-only and positional share one defaults list, which is
    # right-aligned against their concatenation.
    positional = list(args.posonlyargs) + list(args.args)
    first_with_default = len(positional) - len(args.defaults)
    for index, arg in enumerate(positional):
        kind = (
            ParameterKind.POSITIONAL_ONLY
            if index < len(args.posonlyargs)
            else ParameterKind.POSITIONAL
        )
        default = (
            args.defaults[index - first_with_default]
            if index >= first_with_default
            else None
        )
        record(arg, kind, default)

    if args.vararg is not None:
        record(args.vararg, ParameterKind.VAR_POSITIONAL)

    # Keyword-only defaults align one-to-one, and may individually be
    # None for a keyword-only argument that is required.
    for arg, default in zip(args.kwonlyargs, args.kw_defaults, strict=True):
        record(arg, ParameterKind.KEYWORD_ONLY, default)

    if args.kwarg is not None:
        record(args.kwarg, ParameterKind.VAR_KEYWORD)

    return analyzed


def is_generator_function(node: ast.FunctionDef) -> bool:
    """Check if function is a generator (contains yield)."""
    return any(isinstance(child, ast.Yield | ast.YieldFrom) for child in ast.walk(node))
