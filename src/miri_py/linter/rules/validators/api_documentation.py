"""API documentation validator for rule engine.

Validates API documentation quality and completeness.
"""

import ast
import zipfile
from pathlib import Path
from typing import Any

from ...wheel_path import names_a_wheel
from ..models import RuleCategory, RuleSeverity, ValidationIssue

# The nodes that carry both a docstring and a name. `ast.get_docstring`
# accepts exactly these plus Module.
DocumentedNode = ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef


class ApiDocumentationValidator:
    """Validates API documentation quality."""

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        """Initialize the API documentation validator.

        Args:
            config: Validator configuration
        """
        self.config = config or {}

    def validate(
        self,
        package_path: Path,
        package_info: dict[str, Any],
        config: dict[str, Any] | None = None,
    ) -> list[ValidationIssue]:
        """Validate API documentation in a package.

        Args:
            package_path: Path to package file or directory
            package_info: Package information
            config: Rule-specific configuration

        Returns:
            List of validation issues
        """
        issues = []
        rule_config = {**self.config, **(config or {})}
        # Empty, not "unknown": an absent check_type is absent, and a
        # placeholder word can collide with a real check name.
        check_type = rule_config.get("check_type", "")

        if check_type == "docstring_quality":
            if names_a_wheel(package_path):
                issues.extend(
                    self._check_docstrings_in_wheel(package_path, rule_config)
                )
            elif package_path.is_dir():
                issues.extend(
                    self._check_docstrings_in_directory(package_path, rule_config)
                )

        return issues

    def _check_docstrings_in_wheel(
        self, wheel_path: Path, config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Check docstring quality in wheel Python files."""
        issues = []

        try:
            with zipfile.ZipFile(wheel_path, "r") as wheel_zip:
                python_files = [f for f in wheel_zip.namelist() if f.endswith(".py")]

                for py_file in python_files[:5]:  # Check first 5 Python files
                    try:
                        content = wheel_zip.read(py_file).decode("utf-8")
                        issues.extend(
                            self._analyze_python_file_docstrings(
                                py_file, content, config
                            )
                        )
                    except Exception:
                        # Skip files that can't be decoded
                        continue

        except zipfile.BadZipFile:
            # Already handled in other validators
            pass

        return issues

    def _check_docstrings_in_directory(
        self, dir_path: Path, config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Check docstring quality in directory Python files."""
        issues = []

        python_files = list(dir_path.rglob("*.py"))

        for py_file in python_files[:10]:  # Check first 10 Python files
            try:
                content = py_file.read_text(encoding="utf-8")
                issues.extend(
                    self._analyze_python_file_docstrings(str(py_file), content, config)
                )
            except Exception:
                # Skip files that can't be read
                continue

        return issues

    def _analyze_python_file_docstrings(
        self, file_path: str, content: str, config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Analyze docstrings in a Python file."""
        issues = []

        try:
            tree = ast.parse(content)

            # Find public functions and classes
            for node in ast.walk(tree):
                # AsyncFunctionDef is a sibling of FunctionDef in `ast`,
                # not a subclass, so omitting it meant no `async def` was
                # ever checked for a docstring. `_node_kind` already maps
                # "asyncfunctiondef", so async nodes were expected here.
                if isinstance(
                    node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef
                ):
                    if not node.name.startswith("_"):  # Public API
                        issues.extend(
                            self._check_node_docstring(node, file_path, config)
                        )

        except SyntaxError:
            # Skip files with syntax errors
            pass

        return issues

    def _check_node_docstring(
        self, node: DocumentedNode, file_path: str, config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Check docstring quality for a function or class.

        Args:
            node: The definition to check. `ast.AST` was too wide — this
                body reads `.name`, `.lineno` and `.col_offset`, which
                only definitions carry.
            file_path: Where the definition lives.
            config: The rule's configuration.

        Returns:
            What the definition is missing.
        """
        issues = []

        docstring = ast.get_docstring(node)
        min_length = config.get("min_docstring_length", 50)
        require_examples = config.get("require_examples", True)

        if not docstring:
            issues.append(
                ValidationIssue(
                    rule_code=config.get("rule_code", "MIRI-003"),
                    rule_name=config.get("rule_name", "API Documentation Quality"),
                    category=config.get("category", RuleCategory.MIRI_API),
                    severity=config.get("severity", RuleSeverity.WARNING),
                    message=f'Public {_node_kind(node)} "{node.name}" is missing a docstring',
                    file_path=file_path,
                    line_number=node.lineno,
                    column_number=node.col_offset,
                    context={
                        "function_name": node.name,
                        "type": type(node).__name__.lower(),
                    },
                )
            )
        elif len(docstring) < min_length:
            issues.append(
                ValidationIssue(
                    rule_code=config.get("rule_code", "MIRI-003"),
                    rule_name=config.get("rule_name", "API Documentation Quality"),
                    category=config.get("category", RuleCategory.MIRI_API),
                    severity="info",
                    message=f'Public {_node_kind(node)} "{node.name}" has a short docstring ({len(docstring)} chars)',
                    file_path=file_path,
                    line_number=node.lineno,
                    column_number=node.col_offset,
                    context={
                        "function_name": node.name,
                        "docstring_length": len(docstring),
                        "min_length": min_length,
                    },
                )
            )
        elif require_examples and "example" not in docstring.lower():
            issues.append(
                ValidationIssue(
                    rule_code=config.get("rule_code", "MIRI-003"),
                    rule_name=config.get("rule_name", "API Documentation Quality"),
                    category=config.get("category", RuleCategory.MIRI_API),
                    severity="info",
                    message=f'Public {_node_kind(node)} "{node.name}" docstring lacks usage examples',
                    file_path=file_path,
                    line_number=node.lineno,
                    column_number=node.col_offset,
                    context={"function_name": node.name},
                )
            )

        return issues


def _node_kind(node: object) -> str:
    """What to call an AST node in a message meant for a person.

    `type(node).__name__.lower()` yields "functiondef" and
    "asyncfunctiondef", which reached users as "Public functiondef".

    Args:
        node: The AST node.

    Returns:
        A readable noun.
    """
    return {
        "FunctionDef": "function",
        "AsyncFunctionDef": "async function",
        "ClassDef": "class",
    }.get(type(node).__name__, type(node).__name__.lower())
