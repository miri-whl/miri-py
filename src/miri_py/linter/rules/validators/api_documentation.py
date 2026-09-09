"""API documentation validator for rule engine.

Validates API documentation quality and completeness.
"""

import ast
import zipfile
from pathlib import Path
from typing import Final

from ...models.results import PackageInfo
from ...wheel_path import names_a_wheel
from ..models import RuleCategory, RuleSeverity, ValidationIssue
from .config import (
    CHECK_TYPE,
    MIN_DOCSTRING_LENGTH,
    REQUIRE_EXAMPLES,
    ValidatorConfig,
)
from .identity import CheckIdentity

# The nodes that carry both a docstring and a name. `ast.get_docstring`
# accepts exactly these plus Module.
DocumentedNode = ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef


# A docstring shorter than this is treated as absent.
DEFAULT_MIN_DOCSTRING_LENGTH: Final[int] = 50

# How many of a wheel's Python members are sampled. Was a bare
# `[:5]` with the count restated in its own comment.
MAX_WHEEL_FILES_SAMPLED: Final[int] = 5

PYTHON_SUFFIX: Final[str] = ".py"

# A leading underscore marks a name as not part of the public API.
PRIVATE_PREFIX: Final[str] = "_"


class ApiDocumentationValidator:
    """Validates API documentation quality."""

    def __init__(self, config: ValidatorConfig | None = None) -> None:
        """Initialize the API documentation validator.

        Args:
            config: Validator configuration
        """
        self.config = config or ValidatorConfig()

    def validate(
        self,
        package_path: Path,
        package_info: PackageInfo,
        config: ValidatorConfig | None = None,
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
        # Was `{**self.config, **(config or {})}`. Validators are
        # cached by class in `RuleExecutor`, so `self.config` holds
        # whichever rule first loaded this class — WHL-004 declares
        # `max_size_mb` and its three siblings do not, and MIRI-004
        # declares `require_for_major_version` where MIRI-001 and
        # 002 do not. The executor already resolves the full config
        # for the rule being run, so the merge could only ever add
        # another rule's keys.
        rule_config = config or self.config
        # Empty, not "unknown": an absent check_type is absent, and a
        # placeholder word can collide with a real check name.
        check_type = rule_config.text(CHECK_TYPE, "")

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
        self, wheel_path: Path, config: ValidatorConfig
    ) -> list[ValidationIssue]:
        """Check docstring quality in wheel Python files."""
        try:
            with zipfile.ZipFile(wheel_path, "r") as wheel_zip:
                sources = [
                    name
                    for name in wheel_zip.namelist()
                    if name.endswith(PYTHON_SUFFIX)
                ][:MAX_WHEEL_FILES_SAMPLED]

                return [
                    issue
                    for name in sources
                    for issue in self._docstrings_in_member(wheel_zip, name, config)
                ]
        except zipfile.BadZipFile:
            # Already handled in other validators.
            return []

    def _docstrings_in_member(
        self, wheel_zip: zipfile.ZipFile, name: str, config: ValidatorConfig
    ) -> list[ValidationIssue]:
        """Docstring findings for one member of a wheel.

        Args:
            wheel_zip: The open archive.
            name: The member to read.
            config: The rule's configuration.

        Returns:
            Its findings, or none when the member cannot be read. The
            `except Exception` this replaces also swallowed a bug in the
            analyzer itself.
        """
        try:
            content = wheel_zip.read(name).decode("utf-8")
        except (OSError, KeyError, UnicodeDecodeError, zipfile.BadZipFile):
            return []

        return self._analyze_python_file_docstrings(name, content, config)

    def _check_docstrings_in_directory(
        self, dir_path: Path, config: ValidatorConfig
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
        self, file_path: str, content: str, config: ValidatorConfig
    ) -> list[ValidationIssue]:
        """Analyze docstrings in a Python file."""
        try:
            tree = ast.parse(content)
        except SyntaxError:
            # Skip files with syntax errors.
            return []

        # AsyncFunctionDef is a sibling of FunctionDef in `ast`, not a
        # subclass, so omitting it meant no `async def` was ever checked
        # for a docstring. `_node_kind` already maps "asyncfunctiondef",
        # so async nodes were expected here.
        return [
            issue
            for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)
            and not node.name.startswith(PRIVATE_PREFIX)
            for issue in self._check_node_docstring(node, file_path, config)
        ]

    def _check_node_docstring(
        self, node: DocumentedNode, file_path: str, config: ValidatorConfig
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
        identity = CheckIdentity.resolve(
            config,
            code="MIRI-003",
            name="API Documentation Quality",
            category=RuleCategory.MIRI_API,
            severity=RuleSeverity.WARNING,
        )
        issues = []

        docstring = ast.get_docstring(node)
        min_length = config.number(MIN_DOCSTRING_LENGTH, DEFAULT_MIN_DOCSTRING_LENGTH)
        require_examples = config.flag(REQUIRE_EXAMPLES, True)

        if not docstring:
            issues.append(
                identity.issue(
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
                identity.issue(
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
                identity.issue(
                    severity="info",
                    message=f'Public {_node_kind(node)} "{node.name}" docstring lacks usage examples',
                    file_path=file_path,
                    line_number=node.lineno,
                    column_number=node.col_offset,
                    context={"function_name": node.name},
                )
            )

        return issues


def _node_kind(node: ast.AST) -> str:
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
