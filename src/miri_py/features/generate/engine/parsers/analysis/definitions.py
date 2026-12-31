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

from miri_framework.mcp.aliases import AliasTable

from .complexity import calculate_function_complexity
from .nodes import (
    AnalyzedParameter,
    ParameterKind,
    describe_value,
    dotted_name,
    has_decorator,
    type_annotation,
    type_parameters,
)
from .results import (
    AnnotatedVariable,
    ClassAnalysis,
    FunctionAnalysis,
    MethodType,
)

# Both definition forms. They carry the same fields this module reads,
# and analyzing them differently is what let async callables lose four
# of their flags.
Callable_ = ast.FunctionDef | ast.AsyncFunctionDef


def analyze_class(
    node: ast.ClassDef, aliases: AliasTable | None = None
) -> ClassAnalysis:
    """Analyze a class AST node with comprehensive information.

    Bases and decorators are recorded under the name they were
    IMPORTED as, not the name written at the use site.
    `openapi-python-client` writes `from attrs import define as
    _attrs_define` on every model it emits, and the generator compared
    `_attrs_define` against a table holding `define`, so none of them
    was a field-constructed class.

    The consumer half of miri learned to resolve imports a release
    earlier and the producer did not, so the two halves read one
    shared table by two different rules and disagreed about 306
    classes in one SDK (reported as X2). Resolved here, at the parse,
    so everything downstream sees one answer.

    Args:
        node: The class definition.
        aliases: Local name to the name it was imported under, for
            this module. Omitted when the caller has not read the
            module's imports, in which case the written names stand.

    Returns:
        Its analysis.
    """
    resolved = aliases or AliasTable()

    def named(expression: ast.expr) -> str:
        """One base or decorator under its imported name.

        Args:
            expression: The base or decorator node.

        Returns:
            The resolved dotted name.
        """
        written = dotted_name(expression)
        return resolved.resolve(written)

    analysis = ClassAnalysis(
        name=node.name,
        docstring=ast.get_docstring(node),
        line_number=node.lineno,
        bases=[named(base) for base in node.bases],
        decorators=[named(dec) for dec in node.decorator_list],
        is_abstract=is_abstract_class(node),
        is_dataclass=has_decorator(node, "dataclass")
        or any(
            name.rsplit(".", 1)[-1] == "dataclass"
            for name in [named(dec) for dec in node.decorator_list]
        ),
        metaclass=get_metaclass(node),
        type_parameters=type_parameters(node),
        method_resolution_order=analyze_method_resolution_order(node),
    )

    for item in node.body:
        _record_member(analysis, item)

    return analysis


def _record_member(analysis: ClassAnalysis, item: ast.stmt) -> None:
    """Record one statement from a class body.

    Args:
        analysis: The analysis being filled in.
        item: One statement from the body.
    """
    if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef):
        # One branch, not two. The async branch recorded the method but
        # never checked for `property`, so an async property was
        # `is_property=True` on its own record and absent from the
        # class's `properties` map — the same fact, disagreed on in two
        # places. `analyze_function` already decides it, so the second
        # `has_decorator` call is gone too.
        method = analyze_method(item)
        analysis.methods[item.name] = method
        if method.is_property:
            analysis.properties[item.name] = method
        return

    if isinstance(item, ast.Assign):
        for target in item.targets:
            if isinstance(target, ast.Name):
                analysis.class_variables[target.id] = describe_value(item.value)
        return

    if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
        analysis.class_variables[item.target.id] = AnnotatedVariable(
            type_annotation=type_annotation(item.annotation),
            value=describe_value(item.value) if item.value else None,
        )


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


def analyze_function(node: Callable_) -> FunctionAnalysis:
    """Analyze a function or method definition.

    Takes both `FunctionDef` and `AsyncFunctionDef`. There used to be a
    second builder, `analyze_function_base`, that async callables went
    through — and it set eight fields where this one sets twelve, so
    `async def` was analyzed without `is_generator`, `is_property`,
    `is_staticmethod` or `is_classmethod`. An async property was
    therefore never reported as a property. One builder now, and `async`
    is a flag rather than a separate path.

    Args:
        node: The definition to analyze.

    Returns:
        Its analysis.
    """
    return FunctionAnalysis(
        name=node.name,
        docstring=ast.get_docstring(node),
        line_number=node.lineno,
        return_type=type_annotation(node.returns) if node.returns else None,
        decorators=[dotted_name(dec) for dec in node.decorator_list],
        is_async=isinstance(node, ast.AsyncFunctionDef),
        is_generator=is_generator_function(node),
        is_property=has_decorator(node, "property"),
        is_staticmethod=has_decorator(node, "staticmethod"),
        is_classmethod=has_decorator(node, "classmethod"),
        complexity=calculate_function_complexity(node),
        parameters=analyze_parameters(node.args),
        type_parameters=type_parameters(node),
    )


def method_type_of(name: str) -> MethodType:
    """What role a method name signals.

    Args:
        name: The method name.

    Returns:
        Its role on the class.
    """
    if name == "__init__":
        return MethodType.CONSTRUCTOR
    if name.startswith("__") and name.endswith("__"):
        return MethodType.DUNDER
    if name.startswith("_"):
        return MethodType.PRIVATE
    return MethodType.PUBLIC


def analyze_method(node: Callable_) -> FunctionAnalysis:
    """Analyze a callable defined inside a class.

    Args:
        node: The method definition.

    Returns:
        Its analysis, marked as a method and labelled with its role.
    """
    analysis = analyze_function(node)
    analysis.is_method = True
    analysis.method_type = method_type_of(analysis.name)
    return analysis


def analyze_async_function(node: ast.AsyncFunctionDef) -> FunctionAnalysis:
    """Analyze an async function.

    Args:
        node: The definition.

    Returns:
        Its analysis.
    """
    return analyze_function(node)


def analyze_async_method(node: ast.AsyncFunctionDef) -> FunctionAnalysis:
    """Analyze an async method.

    Args:
        node: The definition.

    Returns:
        Its analysis, marked as a method.
    """
    return analyze_method(node)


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


def is_generator_function(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    """Whether a function body yields.

    Accepts async definitions too: `AsyncFunctionDef` is a sibling of
    `FunctionDef`, not a subclass, and an async generator is exactly as
    much a generator. The walk below never cared about the distinction;
    only the annotation did.

    Args:
        node: The function definition, sync or async.

    Returns:
        True when the body contains a yield.
    """
    return any(isinstance(child, ast.Yield | ast.YieldFrom) for child in ast.walk(node))
