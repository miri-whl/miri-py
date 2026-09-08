"""
AST parser for MIRI Standard

Comprehensive Python source code analysis using AST to extract API signatures,
class hierarchies, function signatures, import dependencies, and code complexity metrics.
"""

import ast
from pathlib import Path
from typing import Any

from ..core.models import CodeComplexity


class MiriASTParser:
    """Comprehensive Python source code analysis for MIRI metadata extraction.

    Provides detailed analysis of Python code including:
    - API signature extraction with complete type information
    - Class hierarchy and inheritance analysis
    - Import dependency mapping and resolution
    - Decorator and annotation processing
    - Code complexity metrics and structure analysis
    """

    def __init__(
        self, include_private: bool = False, analyze_complexity: bool = True
    ) -> None:
        """Initialize AST parser with analysis options.

        Args:
            include_private: Whether to include private methods/functions (starting with _)
            analyze_complexity: Whether to calculate code complexity metrics
        """
        self.include_private = include_private
        self.analyze_complexity = analyze_complexity
        self._current_file: Path | None = None
        self._current_module: str | None = None

    def analyze_file(self, file_path: Path) -> dict[str, Any]:
        """Analyze a Python file using comprehensive AST analysis.

        Args:
            file_path: Path to Python file

        Returns:
            Comprehensive analysis results including classes, functions, imports,
            complexity metrics, and structural information
        """
        self._current_file = file_path
        self._current_module = self._get_module_name(file_path)

        try:
            with open(file_path, encoding="utf-8") as f:
                content = f.read()

            tree = ast.parse(content, filename=str(file_path))

            # Initialize comprehensive analysis structure
            analysis: dict[str, Any] = {
                "file_info": {
                    "path": str(file_path),
                    "module": self._current_module,
                    "lines_of_code": len(content.splitlines()),
                    "encoding": "utf-8",
                },
                "module_docstring": ast.get_docstring(tree),
                "classes": {},
                "functions": {},
                "imports": {
                    "standard_library": [],
                    "third_party": [],
                    "local": [],
                    "relative": [],
                },
                "constants": {},
                "global_variables": {},
                "decorators_used": set(),
                "complexity": None,
                "api_surface": {
                    "public_classes": [],
                    "public_functions": [],
                    "exported_names": [],
                },
            }

            # Analyze top-level nodes in order
            for node in tree.body:
                self._analyze_top_level_node(node, analysis)

            # Post-process analysis
            analysis["decorators_used"] = list(analysis["decorators_used"])

            # Calculate complexity metrics if enabled
            if self.analyze_complexity:
                analysis["complexity"] = self._calculate_complexity(tree, content)

            # Determine API surface
            self._determine_api_surface(analysis)

            return analysis

        except SyntaxError as e:
            return {
                "error": f"Syntax error in {file_path}: {e}",
                "error_type": "SyntaxError",
                "line": getattr(e, "lineno", None),
                "column": getattr(e, "offset", None),
            }
        except Exception as e:
            return {
                "error": f"Analysis error in {file_path}: {e}",
                "error_type": type(e).__name__,
            }
        finally:
            self._current_file = None
            self._current_module = None

    def analyze_directory(
        self, directory_path: Path, pattern: str = "*.py"
    ) -> dict[str, Any]:
        """Analyze all Python files in a directory.

        Args:
            directory_path: Path to directory to analyze
            pattern: File pattern to match (default: "*.py")

        Returns:
            Combined analysis results for all files
        """
        results = {
            "directory": str(directory_path),
            "files": {},
            "summary": {
                "total_files": 0,
                "total_classes": 0,
                "total_functions": 0,
                "total_lines": 0,
            },
        }

        for file_path in directory_path.rglob(pattern):
            if file_path.is_file():
                analysis = self.analyze_file(file_path)
                relative_path = str(file_path.relative_to(directory_path))
                results["files"][relative_path] = analysis

                # Update summary
                results["summary"]["total_files"] += 1
                if "classes" in analysis:
                    results["summary"]["total_classes"] += len(analysis["classes"])
                if "functions" in analysis:
                    results["summary"]["total_functions"] += len(analysis["functions"])
                if "file_info" in analysis:
                    results["summary"]["total_lines"] += analysis["file_info"].get(
                        "lines_of_code", 0
                    )

        return results

    def _get_module_name(self, file_path: Path) -> str:
        """Extract module name from file path."""
        if file_path.name == "__init__.py":
            return file_path.parent.name
        return file_path.stem

    def _analyze_top_level_node(self, node: ast.AST, analysis: dict[str, Any]) -> None:
        """Analyze a top-level AST node and update analysis."""
        if isinstance(node, ast.ClassDef):
            if self.include_private or not node.name.startswith("_"):
                class_info = self._analyze_class(node)
                analysis["classes"][node.name] = class_info
                # Track decorators
                for decorator in node.decorator_list:
                    analysis["decorators_used"].add(self._get_name(decorator))

        elif isinstance(node, ast.FunctionDef):
            if self.include_private or not node.name.startswith("_"):
                func_info = self._analyze_function(node)
                analysis["functions"][node.name] = func_info
                # Track decorators
                for decorator in node.decorator_list:
                    analysis["decorators_used"].add(self._get_name(decorator))

        elif isinstance(node, ast.AsyncFunctionDef):
            if self.include_private or not node.name.startswith("_"):
                func_info = self._analyze_async_function(node)
                analysis["functions"][node.name] = func_info
                # Track decorators
                for decorator in node.decorator_list:
                    analysis["decorators_used"].add(self._get_name(decorator))

        elif isinstance(node, ast.Import | ast.ImportFrom):
            import_info = self._analyze_import(node)
            import_category = self._categorize_import(import_info)
            analysis["imports"][import_category].append(import_info)

        elif isinstance(node, ast.Assign):
            self._analyze_assignment(node, analysis)

        elif isinstance(node, ast.AnnAssign):
            self._analyze_annotated_assignment(node, analysis)

    def _categorize_import(self, import_info: dict[str, Any]) -> str:
        """Categorize an import as standard library, third party, local, or relative."""
        if import_info["type"] == "from_import" and import_info.get("level", 0) > 0:
            return "relative"

        module = import_info.get("module") or (
            import_info.get("names", [{}])[0] if import_info.get("names") else ""
        )
        if not module:
            return "local"

        # Check if it's a standard library module
        if self._is_standard_library(module):
            return "standard_library"

        # Check if it's a local import (starts with current module or relative)
        if self._current_module and (
            module.startswith(self._current_module) or module.startswith(".")
        ):
            return "local"

        return "third_party"

    def _is_standard_library(self, module_name: str) -> bool:
        """Check if a module is part of the Python standard library."""
        # Get the top-level module name
        top_level = module_name.split(".")[0]

        # Common standard library modules
        stdlib_modules = {
            "os",
            "sys",
            "re",
            "json",
            "urllib",
            "http",
            "pathlib",
            "typing",
            "collections",
            "itertools",
            "functools",
            "operator",
            "math",
            "random",
            "datetime",
            "time",
            "calendar",
            "hashlib",
            "hmac",
            "secrets",
            "string",
            "textwrap",
            "unicodedata",
            "struct",
            "codecs",
            "io",
            "tempfile",
            "glob",
            "shutil",
            "pickle",
            "shelve",
            "sqlite3",
            "csv",
            "configparser",
            "logging",
            "getopt",
            "argparse",
            "threading",
            "multiprocessing",
            "concurrent",
            "subprocess",
            "socket",
            "ssl",
            "email",
            "mailbox",
            "mimetypes",
            "base64",
            "binascii",
            "quopri",
            "uu",
            "html",
            "xml",
            "webbrowser",
            "cgi",
            "wsgiref",
            "uuid",
            "socketserver",
            "xmlrpc",
            "ipaddress",
            "ast",
            "dis",
            "inspect",
            "keyword",
            "token",
            "tokenize",
            "symbol",
            "symtable",
            "code",
            "codeop",
            "pdb",
            "profile",
            "pstats",
            "timeit",
            "trace",
            "traceback",
            "gc",
            "weakref",
            "copy",
            "pprint",
            "reprlib",
            "enum",
            "numbers",
            "decimal",
            "fractions",
            "statistics",
            "array",
            "bisect",
            "heapq",
            "queue",
            "types",
            "contextlib",
            "abc",
            "atexit",
            "warnings",
            "dataclasses",
        }

        return top_level in stdlib_modules

    def _analyze_assignment(self, node: ast.Assign, analysis: dict[str, Any]) -> None:
        """Analyze a variable assignment."""
        for target in node.targets:
            if isinstance(target, ast.Name):
                name = target.id
                value_info = self._analyze_value(node.value)

                # Determine if it's a constant (uppercase name)
                if name.isupper():
                    analysis["constants"][name] = value_info
                else:
                    analysis["global_variables"][name] = value_info

    def _analyze_annotated_assignment(
        self, node: ast.AnnAssign, analysis: dict[str, Any]
    ) -> None:
        """Analyze an annotated variable assignment."""
        if isinstance(node.target, ast.Name):
            name = node.target.id
            value_info = {
                "type_annotation": self._get_type_annotation(node.annotation),
                "value": self._analyze_value(node.value) if node.value else None,
            }

            # Determine if it's a constant (uppercase name)
            if name.isupper():
                analysis["constants"][name] = value_info
            else:
                analysis["global_variables"][name] = value_info

    def _analyze_value(self, node: ast.AST) -> dict[str, Any]:
        """Analyze a value node and extract information."""
        if isinstance(node, ast.Constant):
            return {
                "type": type(node.value).__name__,
                "value": node.value,
                "literal": True,
            }
        elif isinstance(node, ast.Name):
            return {"type": "Name", "name": node.id, "literal": False}
        elif isinstance(node, ast.List):
            return {"type": "List", "length": len(node.elts), "literal": False}
        elif isinstance(node, ast.Dict):
            return {"type": "Dict", "length": len(node.keys), "literal": False}
        else:
            return {"type": type(node).__name__, "literal": False}

    def _calculate_complexity(self, tree: ast.AST, content: str) -> CodeComplexity:
        """Calculate code complexity metrics."""
        complexity_visitor = ComplexityVisitor()
        complexity_visitor.visit(tree)

        # Calculate complexity metrics
        lines_of_code = len(content.splitlines())
        cyclomatic = complexity_visitor.complexity

        # Determine complexity level based on metrics
        if cyclomatic <= 5 and lines_of_code <= 50:
            level = "simple"
        elif cyclomatic <= 10 and lines_of_code <= 200:
            level = "moderate"
        else:
            level = "complex"

        # Calculate a complexity score (0-100)
        score = min(100.0, (cyclomatic * 2) + (lines_of_code / 10))

        return CodeComplexity(
            level=level,
            score=score,
            metrics={
                "cyclomatic_complexity": cyclomatic,
                "lines_of_code": lines_of_code,
                "functions_count": complexity_visitor.functions_count,
                "classes_count": complexity_visitor.classes_count,
                "max_nesting_depth": complexity_visitor.max_depth,
                "cognitive_complexity": complexity_visitor.cognitive_complexity,
            },
        )

    def _determine_api_surface(self, analysis: dict[str, Any]) -> None:
        """Determine the public API surface of the module."""
        # Public classes (not starting with _)
        for class_name in analysis["classes"]:
            if not class_name.startswith("_"):
                analysis["api_surface"]["public_classes"].append(class_name)

        # Public functions (not starting with _)
        for func_name in analysis["functions"]:
            if not func_name.startswith("_"):
                analysis["api_surface"]["public_functions"].append(func_name)

        # Check for __all__ definition
        if "__all__" in analysis["global_variables"]:
            all_var = analysis["global_variables"]["__all__"]
            if all_var.get("type") == "List":
                # Would need more sophisticated analysis to extract __all__ contents
                analysis["api_surface"]["has_all_definition"] = True

    def _analyze_class(self, node: ast.ClassDef) -> dict[str, Any]:
        """Analyze a class AST node with comprehensive information."""
        class_info: dict[str, Any] = {
            "name": node.name,
            "docstring": ast.get_docstring(node),
            "line_number": node.lineno,
            "methods": {},
            "class_variables": {},
            "instance_variables": {},
            "properties": {},
            "bases": [self._get_name(base) for base in node.bases],
            "decorators": [self._get_name(dec) for dec in node.decorator_list],
            "is_abstract": self._is_abstract_class(node),
            "is_dataclass": self._has_decorator(node, "dataclass"),
            "metaclass": self._get_metaclass(node),
            "type_parameters": (
                self._get_type_parameters(node) if hasattr(node, "type_params") else []
            ),
        }

        # Analyze class body
        for item in node.body:
            if isinstance(item, ast.FunctionDef):
                method_info = self._analyze_method(item)
                class_info["methods"][item.name] = method_info

                # Check if it's a property
                if self._has_decorator(item, "property"):
                    class_info["properties"][item.name] = method_info

            elif isinstance(item, ast.AsyncFunctionDef):
                method_info = self._analyze_async_method(item)
                class_info["methods"][item.name] = method_info

            elif isinstance(item, ast.Assign):
                # Class variables
                for target in item.targets:
                    if isinstance(target, ast.Name):
                        class_info["class_variables"][target.id] = self._analyze_value(
                            item.value
                        )

            elif isinstance(item, ast.AnnAssign):
                # Annotated class variables
                if isinstance(item.target, ast.Name):
                    class_info["class_variables"][item.target.id] = {
                        "type_annotation": self._get_type_annotation(item.annotation),
                        "value": (
                            self._analyze_value(item.value) if item.value else None
                        ),
                    }

        # Analyze inheritance hierarchy
        class_info["mro"] = self._analyze_method_resolution_order(node)

        return class_info

    def _analyze_function(self, node: ast.FunctionDef) -> dict[str, Any]:
        """Analyze a function AST node with comprehensive signature information."""
        func_info: dict[str, Any] = {
            "name": node.name,
            "docstring": ast.get_docstring(node),
            "line_number": node.lineno,
            "parameters": [],
            "return_type": (
                self._get_type_annotation(node.returns) if node.returns else None
            ),
            "decorators": [self._get_name(dec) for dec in node.decorator_list],
            "is_async": False,
            "is_generator": self._is_generator_function(node),
            "is_property": self._has_decorator(node, "property"),
            "is_staticmethod": self._has_decorator(node, "staticmethod"),
            "is_classmethod": self._has_decorator(node, "classmethod"),
            "complexity": self._calculate_function_complexity(node),
        }

        # Analyze all parameter types
        args = node.args

        # Regular parameters
        for i, arg in enumerate(args.args):
            param_info = {
                "name": arg.arg,
                "type_annotation": (
                    self._get_type_annotation(arg.annotation)
                    if arg.annotation
                    else None
                ),
                "kind": "positional",
                "default": None,
                "position": i,
            }

            # Check if parameter has default value
            defaults_offset = len(args.args) - len(args.defaults)
            if i >= defaults_offset:
                default_index = i - defaults_offset
                param_info["default"] = self._analyze_value(
                    args.defaults[default_index]
                )

            func_info["parameters"].append(param_info)

        # *args parameter
        if args.vararg:
            func_info["parameters"].append(
                {
                    "name": args.vararg.arg,
                    "type_annotation": (
                        self._get_type_annotation(args.vararg.annotation)
                        if args.vararg.annotation
                        else None
                    ),
                    "kind": "var_positional",
                    "default": None,
                }
            )

        # Keyword-only parameters
        for i, arg in enumerate(args.kwonlyargs):
            param_info = {
                "name": arg.arg,
                "type_annotation": (
                    self._get_type_annotation(arg.annotation)
                    if arg.annotation
                    else None
                ),
                "kind": "keyword_only",
                "default": None,
            }

            # Check for default value
            if i < len(args.kw_defaults) and args.kw_defaults[i] is not None:
                param_info["default"] = self._analyze_value(args.kw_defaults[i])

            func_info["parameters"].append(param_info)

        # **kwargs parameter
        if args.kwarg:
            func_info["parameters"].append(
                {
                    "name": args.kwarg.arg,
                    "type_annotation": (
                        self._get_type_annotation(args.kwarg.annotation)
                        if args.kwarg.annotation
                        else None
                    ),
                    "kind": "var_keyword",
                    "default": None,
                }
            )

        return func_info

    def _analyze_method(self, node: ast.FunctionDef) -> dict[str, Any]:
        """Analyze a method (function inside a class)."""
        method_info = self._analyze_function(node)
        method_info["is_method"] = True

        # Determine method type
        if method_info["name"] == "__init__":
            method_info["method_type"] = "constructor"
        elif method_info["name"].startswith("__") and method_info["name"].endswith(
            "__"
        ):
            method_info["method_type"] = "dunder"
        elif method_info["name"].startswith("_"):
            method_info["method_type"] = "private"
        else:
            method_info["method_type"] = "public"

        return method_info

    def _analyze_async_function(self, node: ast.AsyncFunctionDef) -> dict[str, Any]:
        """Analyze an async function."""
        # Convert to regular function analysis and mark as async
        func_info = self._analyze_function_base(node)
        func_info["is_async"] = True
        return func_info

    def _analyze_async_method(self, node: ast.AsyncFunctionDef) -> dict[str, Any]:
        """Analyze an async method."""
        method_info = self._analyze_async_function(node)
        method_info["is_method"] = True
        return method_info

    def _analyze_function_base(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> dict[str, Any]:
        """Base function analysis for both sync and async functions."""
        return {
            "name": node.name,
            "docstring": ast.get_docstring(node),
            "line_number": node.lineno,
            "parameters": self._analyze_parameters(node.args),
            "return_type": (
                self._get_type_annotation(node.returns) if node.returns else None
            ),
            "decorators": [self._get_name(dec) for dec in node.decorator_list],
            "is_async": isinstance(node, ast.AsyncFunctionDef),
            "complexity": self._calculate_function_complexity(node),
        }

    def _analyze_parameters(self, args: ast.arguments) -> list[dict[str, Any]]:
        """Analyze function parameters comprehensively."""
        parameters = []

        # Regular positional parameters
        for i, arg in enumerate(args.args):
            param = {
                "name": arg.arg,
                "type_annotation": (
                    self._get_type_annotation(arg.annotation)
                    if arg.annotation
                    else None
                ),
                "kind": "positional",
                "position": i,
                "default": None,
            }

            # Add default value if present
            defaults_offset = len(args.args) - len(args.defaults)
            if i >= defaults_offset:
                default_index = i - defaults_offset
                param["default"] = self._analyze_value(args.defaults[default_index])

            parameters.append(param)

        return parameters

    # Add essential helper methods
    def _has_decorator(
        self,
        node: ast.FunctionDef | ast.ClassDef | ast.AsyncFunctionDef,
        decorator_name: str,
    ) -> bool:
        """Check if a node has a specific decorator."""
        for decorator in node.decorator_list:
            if self._get_name(decorator) == decorator_name:
                return True
        return False

    def _is_abstract_class(self, node: ast.ClassDef) -> bool:
        """Check if a class is abstract (has ABC as base or abstractmethod decorators)."""
        # Check if inherits from ABC
        for base in node.bases:
            base_name = self._get_name(base)
            if "ABC" in base_name or "Abstract" in base_name:
                return True

        # Check for abstractmethod decorators
        for item in node.body:
            if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef):
                if self._has_decorator(item, "abstractmethod"):
                    return True

        return False

    def _get_metaclass(self, node: ast.ClassDef) -> str | None:
        """Extract metaclass from class definition."""
        for keyword in node.keywords:
            if keyword.arg == "metaclass":
                return self._get_name(keyword.value)
        return None

    def _get_type_parameters(self, node: ast.ClassDef) -> list[str]:
        """Extract type parameters from generic classes (Python 3.12+)."""
        # This would need Python 3.12+ AST support
        return []

    def _analyze_method_resolution_order(self, node: ast.ClassDef) -> list[str]:
        """Analyze method resolution order (simplified)."""
        mro = [node.name]
        for base in node.bases:
            base_name = self._get_name(base)
            if base_name not in mro:
                mro.append(base_name)
        return mro

    def _is_generator_function(self, node: ast.FunctionDef) -> bool:
        """Check if function is a generator (contains yield)."""
        for child in ast.walk(node):
            if isinstance(child, ast.Yield | ast.YieldFrom):
                return True
        return False

    def _calculate_function_complexity(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> int:
        """Calculate cyclomatic complexity of a function."""
        complexity = 1  # Base complexity

        for child in ast.walk(node):
            if isinstance(
                child,
                ast.If
                | ast.While
                | ast.For
                | ast.AsyncFor
                | ast.ExceptHandler
                | ast.And
                | ast.Or,
            ):
                complexity += 1

        return complexity

    def _analyze_import(self, node: ast.Import | ast.ImportFrom) -> dict[str, Any]:
        """Analyze an import statement."""
        if isinstance(node, ast.Import):
            return {"type": "import", "names": [alias.name for alias in node.names]}
        else:  # ast.ImportFrom
            return {
                "type": "from_import",
                "module": node.module,
                "names": [alias.name for alias in node.names],
                "level": node.level,
            }

    def _get_name(self, node: ast.AST) -> str:
        """Get name from AST node.

        Call nodes resolve to their callee's dotted name, so a decorator
        applied with arguments (e.g. ``@click.command("lint")``) reports
        as ``click.command`` rather than the opaque node type.
        """
        if isinstance(node, ast.Name):
            return node.id
        elif isinstance(node, ast.Attribute):
            return f"{self._get_name(node.value)}.{node.attr}"
        elif isinstance(node, ast.Call):
            return self._get_name(node.func)
        elif isinstance(node, ast.Constant):
            return str(node.value)
        else:
            return str(node.__class__.__name__)

    def _get_type_annotation(self, node: ast.AST) -> str:
        """Get type annotation as string."""
        if isinstance(node, ast.Name):
            return node.id
        elif isinstance(node, ast.Attribute):
            return f"{self._get_name(node.value)}.{node.attr}"
        elif isinstance(node, ast.Subscript):
            value = self._get_name(node.value)
            slice_val = self._get_name(node.slice)
            return f"{value}[{slice_val}]"
        elif isinstance(node, ast.Constant):
            return str(node.value)
        else:
            return "Any"


class ComplexityVisitor(ast.NodeVisitor):
    """AST visitor to calculate code complexity metrics."""

    def __init__(self) -> None:
        """Initialize complexity visitor."""
        self.complexity = 1  # Base complexity
        self.cognitive_complexity = 0
        self.functions_count = 0
        self.classes_count = 0
        self.max_depth = 0
        self._current_depth = 0

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        """Visit function definition."""
        self.functions_count += 1
        self._visit_function_like(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        """Visit async function definition."""
        self.functions_count += 1
        self._visit_function_like(node)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        """Visit class definition."""
        self.classes_count += 1
        self.generic_visit(node)

    def _visit_function_like(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> None:
        """Visit function-like nodes and calculate complexity."""
        # Increase depth for function body
        self._current_depth += 1
        self.max_depth = max(self.max_depth, self._current_depth)

        # Visit function body
        for child in node.body:
            self.visit(child)

        # Decrease depth when leaving function
        self._current_depth -= 1

    # The four visitors below share a body by necessity, not by accident:
    # ast.NodeVisitor dispatches on the method NAME, so consolidating
    # them would remove the dispatch. Declared here so a future
    # duplicate sweep recognises them as a deliberate family rather than
    # a copy-paste to clean up.
    def visit_If(self, node: ast.If) -> None:
        """Visit if statement."""
        self.complexity += 1
        self.cognitive_complexity += 1
        self._visit_control_flow(node)

    def visit_While(self, node: ast.While) -> None:
        """Visit while loop."""
        self.complexity += 1
        self.cognitive_complexity += 1
        self._visit_control_flow(node)

    def visit_For(self, node: ast.For) -> None:
        """Visit for loop."""
        self.complexity += 1
        self.cognitive_complexity += 1
        self._visit_control_flow(node)

    def visit_AsyncFor(self, node: ast.AsyncFor) -> None:
        """Visit async for loop."""
        self.complexity += 1
        self.cognitive_complexity += 1
        self._visit_control_flow(node)

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        """Visit exception handler."""
        self.complexity += 1
        self.cognitive_complexity += 1
        self.generic_visit(node)

    def visit_BoolOp(self, node: ast.BoolOp) -> None:
        """Visit boolean operation (and/or)."""
        # Each additional condition adds complexity
        self.complexity += len(node.values) - 1
        self.generic_visit(node)

    def _visit_control_flow(self, node: ast.AST) -> None:
        """Visit control flow node with depth tracking."""
        self._current_depth += 1
        self.max_depth = max(self.max_depth, self._current_depth)

        self.generic_visit(node)

        self._current_depth -= 1
