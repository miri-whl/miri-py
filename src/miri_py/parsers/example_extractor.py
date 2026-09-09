"""
Comprehensive example extractor for MIRI Standard

Extracts usage patterns and examples from multiple sources:
- Docstrings with code examples and doctests
- Test files with usage patterns
- Documentation files and README examples
- Inline comments and code annotations
- Jupyter notebooks and example scripts

Provides detailed analysis, validation, and metadata generation.
"""

import ast
import re
from pathlib import Path
from typing import Any, Final, TypeAlias

from ..constants.metadata import (
    COMPLEXITY_ADVANCED,
    COMPLEXITY_BEGINNER,
    COMPLEXITY_INTERMEDIATE,
)
from ..constants.validation import README_EXTENSIONS
from ..core.types import ExampleMetadata
from .docstring_parser import DocstringParser
from .example_annotations import (
    assess_complexity,
    metadata_in,
    steps_in,
)
from .example_patterns import PatternExtraction

# One extracted pattern as the builders consume it: a JSON document
# whose exact keys vary by extractor. `ExamplePattern` does not describe
# it — these records carry `code`, `explanation`, `variations` and
# `related_patterns`, which that TypedDict has no room for — and the
# annotations here disagreed about which of the two it was.
PatternRecord: TypeAlias = dict[str, Any]

# How long one example of each complexity takes to read.
MINUTES_PER_EXAMPLE: Final[dict[str, int]] = {
    COMPLEXITY_BEGINNER: 2,
    COMPLEXITY_INTERMEDIATE: 5,
    COMPLEXITY_ADVANCED: 10,
}
DEFAULT_MINUTES_PER_EXAMPLE: Final[int] = 5

# Under this the estimate is reported as a floor rather than a number.
BRIEF_MINUTES: Final[int] = 5
MINUTES_PER_HOUR: Final[int] = 60


# A comment-block example is written in `#` comments, and ends at the
# first unindented line of real code.
# The name in `if __name__ == "__main__"`, which makes a module a
# script rather than a library.
MAIN_GUARD_NAME: Final[str] = "__name__"

COMMENT_MARKER: Final[str] = "#"
CONTINUATION_INDENT: Final[str] = "    "

# Markdown fences and headings.
FENCE: Final[str] = "```"
HEADING_MARKER: Final[str] = "#"
PYTHON_FENCE: Final[str] = "```python"


def _closes_the_example(line: str) -> bool:
    """Whether a line ends the comment block above it.

    Args:
        line: One line of the file, unstripped.

    Returns:
        True for a non-comment line that carries content and is not
        indented — code again, rather than part of the example.
    """
    stripped = line.strip()
    if not stripped:
        return False
    if stripped.startswith(COMMENT_MARKER):
        return False
    return not line.startswith(CONTINUATION_INDENT)


def _comment_source(line: str) -> str:
    """The example source one line contributes.

    Args:
        line: One line of the file, unstripped.

    Returns:
        The text after the comment marker, or the stripped line when it
        is not a comment. "" when the line contributes nothing.
    """
    stripped = line.strip()
    if stripped.startswith(COMMENT_MARKER):
        return line.split(COMMENT_MARKER, 1)[1].strip()
    return stripped


def _fenced_block_position(content: str, code_block: str) -> int | None:
    """Where a fenced block sits in a markdown document.

    Args:
        content: The document.
        code_block: The block's contents.

    Returns:
        Its offset, trying the python-tagged fence first, or None when
        the block is not found.
    """
    for fence in (PYTHON_FENCE, FENCE):
        position = content.find(f"{fence}\n{code_block}\n{FENCE}")
        if position != -1:
            return position
    return None


class ExampleExtractor(PatternExtraction):
    """Comprehensive example extractor for MIRI Standard.

    Extracts and analyzes code examples from multiple sources:
    - Function and class docstrings with embedded examples
    - Test files with usage patterns and assertions
    - Documentation files (README, .md files) with code blocks
    - Inline comments and code annotations
    - Jupyter notebooks and example scripts

    Provides validation, complexity analysis, and structured metadata generation.
    """

    def __init__(
        self, validate_syntax: bool = True, extract_complexity: bool = True
    ) -> None:
        """Initialize example extractor with configuration options.

        Args:
            validate_syntax: Whether to validate Python syntax in extracted examples
            extract_complexity: Whether to analyze code complexity metrics
        """
        self.validate_syntax = validate_syntax
        self.extract_complexity = extract_complexity
        self.docstring_parser = DocstringParser()

        # Patterns for different example types
        self._setup_patterns()

    def _setup_patterns(self) -> None:
        """Set up regex patterns for example extraction."""
        # Code block patterns
        self.code_block_pattern = re.compile(
            r"```(?:python)?\n(.*?)```", re.DOTALL | re.IGNORECASE
        )
        self.doctest_pattern = re.compile(r">>>\s+(.+?)(?=\n(?!\s*\.{3})|$)", re.DOTALL)

        # Comment patterns
        self.example_comment_pattern = re.compile(
            r"#\s*(?:Example|Usage):\s*(.+)", re.IGNORECASE
        )
        self.step_comment_pattern = re.compile(r"#\s*(\d+)\.?\s*(.+)")

        # Documentation patterns
        self.readme_section_pattern = re.compile(
            r"#+\s*(Example|Usage|Quick\s*Start|Getting\s*Started)", re.IGNORECASE
        )

        # Test patterns
        self.test_method_pattern = re.compile(r"def\s+(test_\w+)", re.MULTILINE)
        self.assertion_pattern = re.compile(r"assert\s+(.+)", re.MULTILINE)

    def extract_from_directory(
        self, directory: Path, include_tests: bool = True, include_docs: bool = True
    ) -> list[PatternRecord | ExampleMetadata]:
        """Extract examples from all relevant files in a directory.

        The list is mixed, and the declared `list[ExampleMetadata]` was
        wrong: Python files go through `extract_from_file`, which builds
        `ExamplePattern` records, while documentation goes through
        `extract_from_documentation`, which builds `ExampleMetadata`.
        Typed for what it returns rather than for what the name suggests
        — unifying the two shapes changes what lands in
        `usage-patterns.json` and is a decision, not a cleanup.

        Args:
            directory: Directory containing example files
            include_tests: Whether to extract examples from test files
            include_docs: Whether to extract examples from documentation files

        Returns:
            The patterns found in source files and the metadata found in
            documentation, in discovery order.
        """
        examples: list[PatternRecord | ExampleMetadata] = []

        # Extract from Python source files
        for py_file in directory.rglob("*.py"):
            if py_file.name == "__init__.py":
                continue

            # Skip test files if not requested
            if not include_tests and (
                "test" in py_file.name or "tests" in str(py_file)
            ):
                continue

            try:
                file_examples = self.extract_from_file(py_file)
                examples.extend(file_examples)
            except Exception as e:
                print(f"Warning: Could not extract from {py_file}: {e}")

        # Extract from documentation files
        if include_docs:
            for doc_file in directory.rglob("*.md"):
                try:
                    doc_examples = self.extract_from_documentation(doc_file)
                    examples.extend(doc_examples)
                except Exception as e:
                    print(f"Warning: Could not extract from {doc_file}: {e}")

            # Check for README files
            for readme in directory.glob("README*"):
                if readme.suffix.lower() in README_EXTENSIONS:
                    try:
                        readme_examples = self.extract_from_documentation(readme)
                        examples.extend(readme_examples)
                    except Exception as e:
                        print(f"Warning: Could not extract from {readme}: {e}")

        return examples

    def extract_from_python_file(self, file_path: Path) -> list[ExampleMetadata]:
        """Extract examples from a Python source file.

        Args:
            file_path: Path to Python file

        Returns:
            List of extracted example metadata
        """
        examples = []

        try:
            content = file_path.read_text(encoding="utf-8")
            tree = ast.parse(content, filename=str(file_path))

            # Extract examples from module docstring
            module_docstring = ast.get_docstring(tree)
            if module_docstring:
                docstring_examples = self._extract_from_docstring(
                    module_docstring, f"{file_path.stem} module", str(file_path)
                )
                examples.extend(docstring_examples)

            # Extract examples from function and class docstrings
            for node in ast.walk(tree):
                if isinstance(
                    node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef
                ):
                    docstring = ast.get_docstring(node)
                    if docstring:
                        node_examples = self._extract_from_docstring(
                            docstring,
                            f"{node.name} {type(node).__name__.lower()}",
                            f"{file_path}:{node.lineno}",
                        )
                        examples.extend(node_examples)

            # Extract examples from inline comments
            comment_examples = self._extract_from_comments(content, str(file_path))
            examples.extend(comment_examples)

            # If this is a test file, extract test patterns
            if "test" in file_path.name.lower():
                test_examples = self._extract_from_test_file(file_path, content, tree)
                examples.extend(test_examples)

        except Exception as e:
            print(f"Error extracting from {file_path}: {e}")

        return examples

    def extract_from_documentation(self, doc_path: Path) -> list[ExampleMetadata]:
        """Extract examples from documentation files (Markdown, RST, etc.).

        Args:
            doc_path: Path to documentation file

        Returns:
            List of extracted example metadata
        """
        examples = []

        try:
            content = doc_path.read_text(encoding="utf-8")

            # Extract code blocks from markdown
            code_blocks = self.code_block_pattern.findall(content)

            for i, code_block in enumerate(code_blocks):
                code_block = code_block.strip()
                if not code_block:
                    continue

                # Determine context from surrounding text
                context = self._extract_context_from_markdown(content, code_block)

                example: ExampleMetadata = {
                    "title": context.get(
                        "title", f"Example {i + 1} from {doc_path.name}"
                    ),
                    "description": context.get(
                        "description", f"Code example from {doc_path.name}"
                    ),
                    "code_sections": [
                        {
                            "code": code_block,
                            "language": "python",
                            "title": f"Example {i + 1}",
                            "executable": self._is_executable_python(code_block),
                        }
                    ],
                    "complexity": self._assess_complexity(code_block),
                    "tags": ["documentation", "example"],
                    "use_case": "documentation",
                    "source_file": str(doc_path),
                    "validation_status": "pending",
                }

                # Validate syntax if requested
                if self.validate_syntax:
                    example["validation_status"] = (
                        "valid"
                        if self._validate_python_syntax(code_block)
                        else "invalid"
                    )

                examples.append(example)

        except Exception as e:
            print(f"Error extracting from documentation {doc_path}: {e}")

        return examples

    def _extract_metadata_from_docstring(self, docstring: str | None) -> dict[str, Any]:
        """The metadata a file docstring declares.

        Args:
            docstring: The module docstring, or None when there is none.

        Returns:
            The declared fields, keyed as the pattern records expect.
        """
        return dict(metadata_in(docstring))

    def _extract_code_sections(self, content: str) -> list[dict[str, str]]:
        """Extract distinct code sections from file."""
        # This is a simplified implementation
        # In a full version, this would identify logical code blocks
        return [{"name": "main", "code": content}]

    def _extract_steps(self, content: str, docstring: str | None) -> list[str]:
        """The step-by-step explanation an example carries.

        Args:
            content: The example's source.
            docstring: Its module docstring, when it has one.

        Returns:
            The steps, in order.
        """
        return steps_in(content, docstring)

    def _extract_from_docstring(
        self, docstring: str, context_name: str, source_location: str
    ) -> list[ExampleMetadata]:
        """Extract examples from a docstring using the docstring parser."""
        examples = []

        # Use the docstring parser to get structured information
        parsed = self.docstring_parser.parse_docstring(docstring)

        # Fenced blocks and doctests are the same thing to this loop;
        # the model says so once instead of the concatenation being
        # repeated at every call site that wants both.
        for i, code_example in enumerate(parsed.runnable_examples()):
            code = code_example.code
            if not code.strip():
                continue

            example: ExampleMetadata = {
                "title": f"{context_name} - Example {i + 1}",
                "description": parsed.summary or f"Example from {context_name}",
                "code_sections": [
                    {
                        "code": code,
                        "language": code_example.language,
                        "title": code_example.title or f"Code Example {i + 1}",
                        "executable": code_example.executable,
                    }
                ],
                "complexity": self._assess_complexity(code),
                "tags": ["docstring", "example"],
                "use_case": "documentation",
                "source_file": source_location,
                "validation_status": "pending",
            }

            # Validate syntax if requested
            if self.validate_syntax and code_example.language == "python":
                example["validation_status"] = (
                    "valid" if self._validate_python_syntax(code) else "invalid"
                )

            examples.append(example)

        return examples

    def _extract_from_comments(
        self, content: str, source_file: str
    ) -> list[ExampleMetadata]:
        """Extract examples from inline comments.

        Args:
            content: The file's source.
            source_file: Where it came from.

        Returns:
            One example per marked comment block.
        """
        examples: list[ExampleMetadata] = []
        lines = content.split("\n")

        current: list[str] = []
        title = ""
        in_example = False

        for number, line in enumerate(lines):
            match = self.example_comment_pattern.search(line)
            if match:
                # A new marker closes whatever was open.
                if current:
                    examples.append(
                        self._create_comment_example(
                            current, title, source_file, number
                        )
                    )
                title = match.group(1).strip()
                current = []
                in_example = True
                continue

            if not in_example:
                continue

            if _closes_the_example(line):
                if current:
                    examples.append(
                        self._create_comment_example(
                            current, title, source_file, number
                        )
                    )
                current = []
                in_example = False
                continue

            code = _comment_source(line)
            if code:
                current.append(code)

        if current:
            examples.append(
                self._create_comment_example(current, title, source_file, len(lines))
            )

        return examples

    def _extract_from_test_file(
        self, file_path: Path, content: str, tree: ast.AST
    ) -> list[ExampleMetadata]:
        """Extract usage patterns from test files."""
        examples = []

        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                # Extract test method as usage example
                try:
                    # Get the source code for this test method
                    test_code = ast.get_source_segment(content, node)
                    if not test_code:
                        continue

                    # Extract test description from docstring or method name
                    test_docstring = ast.get_docstring(node)
                    test_name = (
                        node.name[5:].replace("_", " ").title()
                    )  # Remove 'test_' prefix

                    description = (
                        test_docstring or f"Test case demonstrating {test_name}"
                    )

                    example: ExampleMetadata = {
                        "title": f"Test: {test_name}",
                        "description": description,
                        "code_sections": [
                            {
                                "code": test_code,
                                "language": "python",
                                "title": f"Test Method: {node.name}",
                                "executable": True,
                            }
                        ],
                        "complexity": self._assess_complexity(test_code),
                        "tags": ["test", "validation", "usage"],
                        "use_case": "testing",
                        "source_file": f"{file_path}:{node.lineno}",
                        "validation_status": "valid",  # Test files should be syntactically valid
                    }

                    examples.append(example)

                except Exception as e:
                    print(f"Warning: Could not extract test {node.name}: {e}")

        return examples

    def _create_comment_example(
        self, code_lines: list[str], title: str, source_file: str, line_number: int
    ) -> ExampleMetadata:
        """Create an ExampleMetadata object from comment-based example."""
        code = "\n".join(code_lines)

        return {
            "title": title or "Inline Example",
            "description": f"Example from inline comments in {Path(source_file).name}",
            "code_sections": [
                {
                    "code": code,
                    "language": "python",
                    "title": "Inline Example",
                    "executable": self._is_executable_python(code),
                }
            ],
            "complexity": self._assess_complexity(code),
            "tags": ["inline", "comment", "example"],
            "use_case": "documentation",
            "source_file": f"{source_file}:{line_number}",
            "validation_status": (
                "valid" if self._validate_python_syntax(code) else "invalid"
            ),
        }

    def _extract_context_from_markdown(
        self, content: str, code_block: str
    ) -> dict[str, str]:
        """Extract context information from markdown surrounding a code block.

        Args:
            content: The whole markdown document.
            code_block: The fenced block to find.

        Returns:
            Its nearest heading as `title`, and the last prose line
            above it as `description`.
        """
        position = _fenced_block_position(content, code_block)
        if position is None:
            return {}

        context: dict[str, str] = {}
        for raw_line in reversed(content[:position].split("\n")):
            line = raw_line.strip()

            if line.startswith(HEADING_MARKER):
                context["title"] = line.lstrip(HEADING_MARKER).strip()
                return context

            if not line or line.startswith(FENCE):
                continue

            context.setdefault("description", line)

        return context

    def _validate_python_syntax(self, code: str) -> bool:
        """Validate Python syntax of code string."""
        try:
            ast.parse(code)
            return True
        except SyntaxError:
            return False

    def _is_executable_python(self, code: str) -> bool:
        """Check if code appears to be executable Python (not just imports/definitions)."""
        try:
            tree = ast.parse(code)
        except SyntaxError:
            return False

        return any(_runs_something(node) for node in ast.walk(tree))

    def _assess_complexity(self, code: str) -> str:
        """How involved a code example is.

        Args:
            code: The example's source.

        Returns:
            A level from the usage-patterns-v1 schema enum.
        """
        return assess_complexity(code)


def _runs_something(node: ast.AST) -> bool:
    """Whether one statement does work rather than just declaring.

    The `getattr(node.test, "id", None)` this replaces asked an AST node
    for an attribute only `ast.Name` has, which is what `isinstance`
    is for.

    Args:
        node: A node of the parsed example.

    Returns:
        True for an expression, an assignment, a call, or the
        `if __name__ == "__main__"` guard.
    """
    if isinstance(node, ast.Expr | ast.Assign | ast.AnnAssign | ast.Call):
        return True
    return (
        isinstance(node, ast.If)
        and isinstance(node.test, ast.Name)
        and node.test.id == MAIN_GUARD_NAME
    )
