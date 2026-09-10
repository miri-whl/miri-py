"""The parts of AST analysis that are not orchestration.

`parsers/ast_parser.py` was 876 lines around a 769-line class. Four
concerns came out — classifying imports, measuring complexity, reading a
single node, and analyzing class and function definitions — and none of
them read parser state, so all of them are plain functions. Nothing here
is a mixin and nothing here needs an `Any`-typed contract to describe
what it borrows from a host.
"""

from .complexity import (
    ComplexityVisitor,
    calculate_complexity,
    calculate_function_complexity,
)
from .definitions import (
    analyze_async_function,
    analyze_async_method,
    analyze_class,
    analyze_function,
    analyze_method,
    analyze_parameters,
)
from .imports import (
    ImportCategory,
    ImportKind,
    ImportRecord,
    analyze_import,
    categorize_import,
    is_standard_library,
)
from .nodes import (
    AnalysisDocument,
    AnalyzedParameter,
    AnalyzedValue,
    ConstantValue,
    NameValue,
    OpaqueValue,
    ParameterKind,
    SequenceValue,
    describe_value,
    dotted_name,
    has_decorator,
    type_annotation,
    type_parameters,
)
from .results import (
    AnnotatedVariable,
    ApiSurface,
    ClassAnalysis,
    DirectoryAnalysis,
    DirectorySummary,
    FailedAnalysis,
    FileAnalysis,
    FileInfo,
    FunctionAnalysis,
    ImportsByCategory,
    MethodType,
    ModuleVariable,
)

__all__ = [
    "DirectoryAnalysis",
    "DirectorySummary",
    "ModuleVariable",
    "MethodType",
    "ImportsByCategory",
    "FunctionAnalysis",
    "FileInfo",
    "FileAnalysis",
    "FailedAnalysis",
    "ClassAnalysis",
    "ApiSurface",
    "AnnotatedVariable",
    "AnalysisDocument",
    "AnalyzedParameter",
    "AnalyzedValue",
    "ComplexityVisitor",
    "ImportCategory",
    "ImportKind",
    "ImportRecord",
    "ConstantValue",
    "NameValue",
    "OpaqueValue",
    "ParameterKind",
    "SequenceValue",
    "analyze_async_function",
    "analyze_async_method",
    "analyze_class",
    "analyze_function",
    "analyze_import",
    "analyze_method",
    "analyze_parameters",
    "calculate_complexity",
    "calculate_function_complexity",
    "categorize_import",
    "describe_value",
    "dotted_name",
    "has_decorator",
    "is_standard_library",
    "type_annotation",
    "type_parameters",
]
