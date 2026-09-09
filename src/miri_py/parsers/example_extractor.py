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
from typing import Any

from ..core.types import ExampleMetadata, ExamplePattern
from .docstring_parser import DocstringParser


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
    ) -> list[ExampleMetadata]:
        """Extract examples from all relevant files in a directory.

        Args:
            directory: Directory containing example files
            include_tests: Whether to extract examples from test files
            include_docs: Whether to extract examples from documentation files

        Returns:
            List of extracted example metadata
        """
        examples = []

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
                if readme.suffix.lower() in [".md", ".rst", ".txt", ""]:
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
    ) -> list[dict[str, Any]]:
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

            pattern = {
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
    ) -> list[dict[str, Any]]:
        """Extract patterns from test files.

        Args:
            tests_dir: Directory containing test files
            include_complexity: Include complexity analysis

        Returns:
            List of extracted test patterns
        """
        patterns: list[ExamplePattern] = []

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
        """Extract metadata from file docstring."""
        metadata: dict[str, Any] = {}

        if not docstring:
            return metadata

        lines = docstring.split("\n")

        # Extract title/name (first line)
        if lines:
            metadata["name"] = lines[0].strip()

        # Extract description (lines before metadata)
        description_lines = []
        metadata_started = False

        for line in lines[1:]:
            line = line.strip()

            if line.startswith("Complexity:"):
                metadata["complexity"] = line.split(":", 1)[1].strip().lower()
                metadata_started = True
            elif line.startswith("Category:"):
                metadata["category"] = line.split(":", 1)[1].strip().lower()
                metadata_started = True
            elif line.startswith("Tags:"):
                tags_str = line.split(":", 1)[1].strip()
                metadata["tags"] = [t.strip() for t in tags_str.split(",")]
                metadata_started = True
            elif line.startswith("Estimated time:"):
                metadata["estimated_time"] = line.split(":", 1)[1].strip()
                metadata_started = True
            elif line.startswith("Prerequisites:"):
                prereq_str = line.split(":", 1)[1].strip()
                if prereq_str.lower() != "none":
                    metadata["prerequisites"] = [
                        p.strip() for p in prereq_str.split(",")
                    ]
                metadata_started = True
            elif line.startswith("Related patterns:"):
                related_str = line.split(":", 1)[1].strip()
                metadata["related_patterns"] = [
                    p.strip() for p in related_str.split(",")
                ]
                metadata_started = True
            elif not metadata_started and line:
                description_lines.append(line)

        if description_lines:
            metadata["description"] = " ".join(description_lines)

        return metadata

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
        """Extract step-by-step explanation from code and docstring."""
        steps: list[str] = []

        # Look for numbered comments in code
        step_pattern = r"#\s*(\d+)\.?\s*(.+)"

        for line in content.split("\n"):
            match = re.match(step_pattern, line.strip())
            if match:
                step_num, step_desc = match.groups()
                steps.append(f"{step_num}. {step_desc}")

        # If no numbered steps found, extract from docstring
        if not steps and docstring:
            lines = docstring.split("\n")
            in_steps = False

            for line in lines:
                line = line.strip()
                if line.lower().startswith("steps:"):
                    in_steps = True
                    continue
                elif in_steps and line.startswith("-"):
                    steps.append(line[1:].strip())
                elif in_steps and line and not line.startswith(" "):
                    break

        return steps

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
    ) -> list[dict[str, Any]]:
        """Extract patterns from a test file."""
        # Simplified test pattern extraction
        # In a full implementation, this would analyze test methods
        # and extract usage patterns from them

        try:
            content = test_file.read_text(encoding="utf-8")
            tree = ast.parse(content)

            patterns: list[ExamplePattern] = []

            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                    # Extract test as a usage pattern
                    pattern_id = f"test_{node.name[5:]}"  # Remove 'test_' prefix

                    pattern = {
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
        """Assess the complexity level of code."""
        try:
            tree = ast.parse(code)

            # Count complexity indicators
            complexity_score = 0
            lines = len(code.split("\n"))

            for node in ast.walk(tree):
                if isinstance(node, ast.If | ast.While | ast.For | ast.Try):
                    complexity_score += 1
                elif isinstance(node, ast.FunctionDef | ast.ClassDef):
                    complexity_score += 2
                elif isinstance(node, ast.ListComp | ast.DictComp | ast.SetComp):
                    complexity_score += 1

            # Determine complexity level
            # Vocabulary matches the usage-patterns-v1 schema enum.
            if complexity_score == 0 and lines <= 5:
                return "beginner"
            elif complexity_score <= 2 and lines <= 20:
                return "intermediate"
            else:
                return "advanced"

        except SyntaxError:
            return "beginner"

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
        base_time = {"beginner": 2, "intermediate": 5, "advanced": 10}.get(
            complexity, 5
        )

        total_minutes = base_time * example_count

        if total_minutes < 5:
            return "< 5 minutes"
        elif total_minutes < 15 or total_minutes < 60:
            return f"{total_minutes} minutes"
        else:
            hours = total_minutes // 60
            minutes = total_minutes % 60
            if minutes == 0:
                return f"{hours} hour{'s' if hours > 1 else ''}"
            else:
                return f"{hours}h {minutes}m"
