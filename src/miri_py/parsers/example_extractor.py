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
from ..core.types import ExampleMetadata, ExamplePattern
from .docstring_parser import DocstringParser
from .example_annotations import (
    assess_complexity,
    metadata_in,
    steps_in,
)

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


class ExampleExtractor:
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

    def extract_from_file(
        self, file_path: Path, include_complexity: bool = True
    ) -> list[PatternRecord]:
        """Extract patterns from a single Python file.

        Args:
            file_path: Path to Python file
            include_complexity: Include complexity analysis

        Returns:
            List of extracted patterns
        """
        try:
            content = file_path.read_text(encoding="utf-8")

            # Parse AST to get structure
            tree = ast.parse(content)
            docstring = ast.get_docstring(tree)

            # Extract metadata from docstring
            metadata = self._extract_metadata_from_docstring(docstring)

            # Generate pattern ID from file path
            pattern_id = self._generate_pattern_id(file_path)

            # Extract code sections
            self._extract_code_sections(content)

            pattern: PatternRecord = {
                "id": pattern_id,
                "name": metadata.get("name", file_path.stem.replace("_", " ").title()),
                "description": metadata.get("description", ""),
                "complexity": metadata.get("complexity", "beginner"),
                "category": metadata.get("category", "general"),
                "tags": metadata.get("tags", []),
                "code": content,
                "explanation": {
                    "steps": self._extract_steps(content, docstring),
                    "key_points": metadata.get("key_points", []),
                },
                "variations": [],
                "related_patterns": metadata.get("related_patterns", []),
                "prerequisites": metadata.get("prerequisites", []),
                "estimated_time": metadata.get("estimated_time", "unknown"),
            }

            if include_complexity:
                pattern["complexity_analysis"] = self._analyze_code_complexity(tree)

            return [pattern]

        except Exception as e:
            print(f"Error extracting from {file_path}: {e}")
            return []

    def extract_from_tests(
        self, tests_dir: Path, include_complexity: bool = True
    ) -> list[PatternRecord]:
        """Extract patterns from test files.

        Args:
            tests_dir: Directory containing test files
            include_complexity: Include complexity analysis

        Returns:
            List of extracted test patterns
        """
        patterns: list[PatternRecord] = []

        for test_file in tests_dir.rglob("test_*.py"):
            try:
                test_patterns = self._extract_test_patterns(
                    test_file, include_complexity
                )
                patterns.extend(test_patterns)
            except Exception as e:
                print(f"Warning: Could not extract from test {test_file}: {e}")

        return patterns

    def _extract_metadata_from_docstring(self, docstring: str | None) -> dict[str, Any]:
        """The metadata a file docstring declares.

        Args:
            docstring: The module docstring, or None when there is none.

        Returns:
            The declared fields, keyed as the pattern records expect.
        """
        return dict(metadata_in(docstring))

    def _generate_pattern_id(self, file_path: Path) -> str:
        """Generate a pattern ID from file path."""
        # Convert file path to snake_case ID
        name = file_path.stem
        # Remove common prefixes/suffixes
        name = re.sub(r"^(example_|test_)", "", name)
        name = re.sub(r"(_example|_test)$", "", name)
        return name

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

    def _analyze_code_complexity(self, tree: ast.AST) -> dict[str, Any]:
        """Analyze code complexity."""
        complexity = {
            "cyclomatic_complexity": 1,  # Base complexity
            "cognitive_complexity": 0,
            "lines_of_code": 0,
            "function_count": 0,
            "class_count": 0,
        }

        for node in ast.walk(tree):
            if isinstance(node, ast.If | ast.While | ast.For | ast.Try):
                complexity["cyclomatic_complexity"] += 1
                complexity["cognitive_complexity"] += 1
            elif isinstance(node, ast.FunctionDef):
                complexity["function_count"] += 1
            elif isinstance(node, ast.ClassDef):
                complexity["class_count"] += 1

        return complexity

    def _extract_test_patterns(
        self, test_file: Path, include_complexity: bool
    ) -> list[PatternRecord]:
        """Extract patterns from a test file.

        Declared `list[dict[str, Any]]` while its own local was
        `list[ExamplePattern]` — the annotation and the body disagreed.

        Args:
            test_file: The test module to read.
            include_complexity: Whether to record complexity.

        Returns:
            The patterns found.
        """
        # Simplified test pattern extraction
        # In a full implementation, this would analyze test methods
        # and extract usage patterns from them

        try:
            content = test_file.read_text(encoding="utf-8")
            tree = ast.parse(content)

            patterns: list[PatternRecord] = []

            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                    # Extract test as a usage pattern
                    pattern_id = f"test_{node.name[5:]}"  # Remove 'test_' prefix

                    pattern: PatternRecord = {
                        "id": pattern_id,
                        "name": f"Test: {node.name[5:].replace('_', ' ').title()}",
                        "description": ast.get_docstring(node)
                        or f"Test pattern for {node.name[5:]}",
                        "complexity": "intermediate",
                        "category": "testing",
                        "tags": ["test", "validation"],
                        "code": ast.get_source_segment(content, node) or "",
                        "explanation": {
                            "steps": [
                                "Setup test data",
                                "Execute function",
                                "Assert results",
                            ],
                            "key_points": ["Test validation", "Error handling"],
                        },
                        "source_file": str(test_file),
                        "estimated_time": "5 minutes",
                    }

                    patterns.append(pattern)

            return patterns

        except Exception as e:
            print(f"Error extracting test patterns from {test_file}: {e}")
            return []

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
        """Extract examples from inline comments."""
        examples = []
        lines = content.split("\n")

        current_example: list[str] = []
        in_example = False
        example_title = ""

        for i, line in enumerate(lines):
            # Check for example comment markers
            example_match = self.example_comment_pattern.search(line)
            if example_match:
                # Save previous example if exists
                if current_example:
                    examples.append(
                        self._create_comment_example(
                            current_example, example_title, source_file, i
                        )
                    )

                # Start new example
                example_title = example_match.group(1).strip()
                current_example = []
                in_example = True
                continue

            # Collect example lines
            if in_example:
                # Stop if we hit a non-comment line that's not indented
                if (
                    not line.strip().startswith("#")
                    and line.strip()
                    and not line.startswith("    ")
                ):
                    if current_example:
                        examples.append(
                            self._create_comment_example(
                                current_example, example_title, source_file, i
                            )
                        )
                    current_example = []
                    in_example = False
                else:
                    # Remove comment prefix and add to example
                    if line.strip().startswith("#"):
                        code_line = line.split("#", 1)[1].strip()
                        if code_line:
                            current_example.append(code_line)
                    elif line.strip():
                        current_example.append(line.strip())

        # Handle final example
        if current_example:
            examples.append(
                self._create_comment_example(
                    current_example, example_title, source_file, len(lines)
                )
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
        """Extract context information from markdown surrounding a code block."""
        context = {}

        # Find the position of the code block
        code_pos = content.find(f"```python\n{code_block}\n```")
        if code_pos == -1:
            code_pos = content.find(f"```\n{code_block}\n```")

        if code_pos != -1:
            # Look for the nearest heading before the code block
            before_content = content[:code_pos]
            lines_before = before_content.split("\n")

            for line in reversed(lines_before):
                line = line.strip()
                if line.startswith("#"):
                    # Extract heading text
                    context["title"] = line.lstrip("#").strip()
                    break
                elif line and not line.startswith("```"):
                    # Use the last non-empty line as description
                    if "description" not in context:
                        context["description"] = line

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

            # Check for executable statements (not just imports/function definitions)
            for node in ast.walk(tree):
                if isinstance(node, ast.Expr | ast.Assign | ast.AnnAssign | ast.Call):
                    return True
                elif (
                    isinstance(node, ast.If)
                    and getattr(node.test, "id", None) == "__name__"
                ):
                    return True  # if __name__ == "__main__" pattern

            return False
        except SyntaxError:
            return False

    def _assess_complexity(self, code: str) -> str:
        """How involved a code example is.

        Args:
            code: The example's source.

        Returns:
            A level from the usage-patterns-v1 schema enum.
        """
        return assess_complexity(code)

    def generate_usage_patterns(
        self, examples: list[ExampleMetadata]
    ) -> list[ExamplePattern]:
        """Generate structured usage patterns from extracted examples.

        Args:
            examples: List of extracted example metadata

        Returns:
            List of structured usage patterns for MIRI Standard
        """
        patterns: list[ExamplePattern] = []

        # Group examples by use case and complexity
        grouped_examples: dict[tuple[str, str], list[ExampleMetadata]] = {}
        for example in examples:
            key = (example["use_case"], example["complexity"])
            if key not in grouped_examples:
                grouped_examples[key] = []
            grouped_examples[key].append(example)

        # Create patterns from groups
        for (use_case, complexity), group_examples in grouped_examples.items():
            pattern: ExamplePattern = {
                "id": f"{use_case}_{complexity}_{len(patterns)}",
                "name": f"{use_case.title()} - {complexity.title()} Examples",
                "description": f"Collection of {complexity} examples for {use_case}",
                "examples": group_examples,
                "complexity": complexity,
                "category": use_case,
                "tags": list({tag for ex in group_examples for tag in ex["tags"]}),
                "prerequisites": [],
                "estimated_time": self._estimate_time(complexity, len(group_examples)),
            }
            patterns.append(pattern)

        return patterns

    def _estimate_time(self, complexity: str, example_count: int) -> str:
        """Estimate time needed to understand examples."""
        base_time = MINUTES_PER_EXAMPLE.get(complexity, DEFAULT_MINUTES_PER_EXAMPLE)
        total_minutes = base_time * example_count

        if total_minutes < BRIEF_MINUTES:
            return f"< {BRIEF_MINUTES} minutes"

        # `total_minutes < 15 or total_minutes < 60` stood here, which
        # is just `< 60` — the first test could never decide anything,
        # and both branches returned the same string anyway.
        if total_minutes < MINUTES_PER_HOUR:
            return f"{total_minutes} minutes"

        hours = total_minutes // MINUTES_PER_HOUR
        minutes = total_minutes % MINUTES_PER_HOUR
        if minutes == 0:
            return f"{hours} hour{'s' if hours > 1 else ''}"
        return f"{hours}h {minutes}m"
