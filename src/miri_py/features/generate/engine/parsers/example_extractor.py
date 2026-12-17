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
import logging
import re
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Final, TypeAlias

from pydantic import BaseModel, ConfigDict

from .....constants.metadata import (
    COMPLEXITY_ADVANCED,
    COMPLEXITY_BEGINNER,
    COMPLEXITY_INTERMEDIATE,
)
from .....constants.validation import README_EXTENSIONS
from .....core.json_types import JsonObject
from ..types import CodeSection, ExampleMetadata
from .docstring_models import DEFAULT_CODE_LANGUAGE
from .docstring_parser import DocstringParser
from .example_annotations import (
    ExampleAnnotations,
    assess_complexity,
    metadata_in,
    steps_in,
)
from .example_patterns import PatternExtraction
from .example_scanning import (
    TEST_NAME_MARKER,
    _closes_the_example,
    _comment_source,
    _fenced_block_position,
    _looks_like_a_test,
    _runs_something,
)

logger = logging.getLogger(__name__)

# One extracted pattern as the builders consume it: a JSON document
# whose exact keys vary by extractor. `ExamplePattern` does not describe
# it — these records carry `code`, `explanation`, `variations` and
# `related_patterns`, which that TypedDict has no room for — and the
# annotations here disagreed about which of the two it was.
# The extractor's output: a `UsagePatternRecord` flattened, plus the
# `complexity_analysis` the schema permits without naming. Spelled as
# the alias so the mapping is a declared boundary rather than an
# inline one — see `core/json_types.py`.
PatternRecord: TypeAlias = JsonObject


def _in_order(found: Iterable[Path]) -> list[Path]:
    """One directory walk, in an order that does not depend on the disk.

    `rglob` yields in directory order, and extraction order is what
    the learning paths and the category listing keep. So the beginner
    path\'s first pattern was whatever the filesystem happened to hand
    over first: on one SDK "First typed call" landed fourth on the
    author\'s machine and could land anywhere on CI, which also made
    two builds of one tree differ (reported as C15).

    Args:
        found: Paths from a glob.

    Returns:
        The same paths, sorted. Sorted on the path rather than the
        name, so a file\'s directory still groups its siblings.
    """
    return sorted(found)


class MarkdownContext(BaseModel):
    """What the prose around a fenced code block says about it.

    Two fields, carried as a `dict[str, str]` whose keys were spelled
    once where they were written and again where they were read, each
    read supplying its own fallback.

    Attributes:
        title: The nearest heading above the block.
        description: The nearest prose line above it.
    """

    model_config = ConfigDict(frozen=True)

    title: str = ""
    description: str = ""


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
PYTHON_GLOB: Final[str] = "*.py"
MARKDOWN_GLOB: Final[str] = "*.md"
README_GLOB: Final[str] = "README*"
PACKAGE_INIT_FILENAME: Final[str] = "__init__.py"

# How a test file is recognised. A heuristic, not a rule.
TEST_FUNCTION_PREFIX: Final[str] = "test_"

# How a test-derived example is labelled.
TEST_EXAMPLE_TAGS: Final[tuple[str, ...]] = ("test", "validation", "usage")
TEST_USE_CASE: Final[str] = "testing"
VALIDATION_STATUS_VALID: Final[str] = "valid"

COMMENT_MARKER: Final[str] = "#"
CONTINUATION_INDENT: Final[str] = "    "

# Markdown fences and headings.
FENCE: Final[str] = "```"
HEADING_MARKER: Final[str] = "#"
PYTHON_FENCE: Final[str] = "```python"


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
            The patterns found in source files and the metadata found
            in documentation, in sorted path order.
        """
        examples: list[PatternRecord | ExampleMetadata] = []

        for source in _in_order(directory.rglob(PYTHON_GLOB)):
            if source.name == PACKAGE_INIT_FILENAME:
                continue
            if not include_tests and _looks_like_a_test(source):
                continue
            examples.extend(self._read_examples(self.extract_from_file, source))

        if not include_docs:
            return examples

        for document in _in_order(directory.rglob(MARKDOWN_GLOB)):
            examples.extend(
                self._read_examples(self.extract_from_documentation, document)
            )

        for readme in _in_order(directory.glob(README_GLOB)):
            if readme.suffix.lower() in README_EXTENSIONS:
                examples.extend(
                    self._read_examples(self.extract_from_documentation, readme)
                )

        return examples

    @staticmethod
    def _read_examples(
        reader: Callable[[Path], list[PatternRecord] | list[ExampleMetadata]],
        path: Path,
    ) -> list[PatternRecord] | list[ExampleMetadata]:
        """Read one file's examples, reporting a file that will not read.

        The try/except/print around this was written three times, once
        per kind of file.

        Args:
            reader: Which extractor to use.
            path: The file to read.

        Returns:
            Its examples, or none when the file could not be read.
        """
        try:
            return reader(path)
        except Exception as error:
            # Broad: a source file may fail to parse in any number of
            # ways, and one bad file must not stop the sweep.
            logger.warning("Could not extract from %s: %s", path, error)
            return []

    def extract_from_python_file(self, file_path: Path) -> list[ExampleMetadata]:
        """Extract examples from a Python source file.

        Args:
            file_path: Path to Python file

        Returns:
            List of extracted example metadata
        """
        try:
            content = file_path.read_text(encoding="utf-8")
            tree = ast.parse(content, filename=str(file_path))
        except (OSError, UnicodeDecodeError, SyntaxError) as error:
            logger.warning("Error extracting from %s: %s", file_path, error)
            return []

        examples: list[ExampleMetadata] = [
            *self._module_docstring_examples(tree, file_path),
            *self._definition_docstring_examples(tree, file_path),
            *self._extract_from_comments(content, str(file_path)),
        ]

        if TEST_NAME_MARKER in file_path.name.lower():
            examples.extend(self._extract_from_test_file(file_path, content, tree))

        return examples

    def _module_docstring_examples(
        self, tree: ast.Module, file_path: Path
    ) -> list[ExampleMetadata]:
        """Examples in a module's own docstring.

        Args:
            tree: The parsed module.
            file_path: Where it came from.

        Returns:
            Its examples.
        """
        docstring = ast.get_docstring(tree)
        if not docstring:
            return []

        return self._extract_from_docstring(
            docstring, f"{file_path.stem} module", str(file_path)
        )

    def _definition_docstring_examples(
        self, tree: ast.Module, file_path: Path
    ) -> list[ExampleMetadata]:
        """Examples in the docstrings of a module's definitions.

        Args:
            tree: The parsed module.
            file_path: Where it came from.

        Returns:
            Their examples, in source order.
        """
        return [
            example
            for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)
            and (docstring := ast.get_docstring(node))
            for example in self._extract_from_docstring(
                docstring,
                f"{node.name} {type(node).__name__.lower()}",
                f"{file_path}:{node.lineno}",
            )
        ]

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

                example = ExampleMetadata(
                    title=context.title or f"Example {i + 1} from {doc_path.name}",
                    description=(
                        context.description or f"Code example from {doc_path.name}"
                    ),
                    code_sections=[
                        CodeSection(
                            code=code_block,
                            language="python",
                            title=f"Example {i + 1}",
                            executable=self._is_executable_python(code_block),
                        )
                    ],
                    complexity=self._assess_complexity(code_block),
                    tags=["documentation", "example"],
                    use_case="documentation",
                    source_file=str(doc_path),
                    validation_status="pending",
                )

                # Validate syntax if requested
                if self.validate_syntax:
                    example = example.validated(
                        "valid"
                        if self._validate_python_syntax(code_block)
                        else "invalid"
                    )

                examples.append(example)

        except Exception as e:
            logger.warning("Error extracting from documentation %s: %s", doc_path, e)

        return examples

    def _extract_metadata_from_docstring(
        self, docstring: str | None
    ) -> ExampleAnnotations:
        """The metadata a file docstring declares.

        Args:
            docstring: The module docstring, or None when there is none.

        Returns:
            The declared fields, with defaults for what it omits.
        """
        return metadata_in(docstring)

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

            example = ExampleMetadata(
                title=f"{context_name} - Example {i + 1}",
                description=parsed.summary or f"Example from {context_name}",
                code_sections=[
                    CodeSection(
                        code=code,
                        language=code_example.language,
                        title=code_example.title or f"Code Example {i + 1}",
                        executable=code_example.executable,
                    )
                ],
                complexity=self._assess_complexity(code),
                tags=["docstring", "example"],
                use_case="documentation",
                source_file=source_location,
                validation_status="pending",
            )

            # Validate syntax if requested
            if self.validate_syntax and code_example.language == "python":
                example = example.validated(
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
        """Extract usage patterns from test files.

        Args:
            file_path: The test module.
            content: Its source, for reading each test's own segment.
            tree: Its parsed form.

        Returns:
            One example per test function.
        """
        return [
            example
            for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef)
            and node.name.startswith(TEST_FUNCTION_PREFIX)
            and (example := self._test_as_example(node, content, file_path))
        ]

    def _test_as_example(
        self, node: ast.FunctionDef, content: str, file_path: Path
    ) -> ExampleMetadata | None:
        """One test function, as a usage example.

        Args:
            node: The test function.
            content: The module's source.
            file_path: The module's path.

        Returns:
            The example, or None when the function's source cannot be
            recovered.
        """
        test_code = ast.get_source_segment(content, node)
        if not test_code:
            return None

        readable_name = node.name[len(TEST_FUNCTION_PREFIX) :].replace("_", " ").title()

        return ExampleMetadata(
            title=f"Test: {readable_name}",
            description=(
                ast.get_docstring(node) or f"Test case demonstrating {readable_name}"
            ),
            code_sections=[
                CodeSection(
                    code=test_code,
                    language=DEFAULT_CODE_LANGUAGE,
                    title=f"Test Method: {node.name}",
                    executable=True,
                )
            ],
            complexity=self._assess_complexity(test_code),
            tags=list(TEST_EXAMPLE_TAGS),
            use_case=TEST_USE_CASE,
            # A test module parsed, so its tests are syntactically valid.
            validation_status=VALIDATION_STATUS_VALID,
            source_file=f"{file_path}:{node.lineno}",
        )

    def _create_comment_example(
        self, code_lines: list[str], title: str, source_file: str, line_number: int
    ) -> ExampleMetadata:
        """Create an ExampleMetadata object from comment-based example."""
        code = "\n".join(code_lines)

        return ExampleMetadata(
            title=title or "Inline Example",
            description=f"Example from inline comments in {Path(source_file).name}",
            code_sections=[
                CodeSection(
                    code=code,
                    language="python",
                    title="Inline Example",
                    executable=self._is_executable_python(code),
                )
            ],
            complexity=self._assess_complexity(code),
            tags=["inline", "comment", "example"],
            use_case="documentation",
            source_file=f"{source_file}:{line_number}",
            validation_status=(
                "valid" if self._validate_python_syntax(code) else "invalid"
            ),
        )

    def _extract_context_from_markdown(
        self, content: str, code_block: str
    ) -> MarkdownContext:
        """Extract context information from markdown surrounding a code block.

        Two keys, built into a `dict[str, str]` and read back out with a
        default per key at the one call site.

        Args:
            content: The whole markdown document.
            code_block: The fenced block to find.

        Returns:
            Its nearest heading as `title`, and the nearest prose line
            above it as `description`. Either may be empty; the caller
            names the example from the document when they are.
        """
        position = _fenced_block_position(content, code_block)
        if position is None:
            return MarkdownContext()

        description = ""
        for raw_line in reversed(content[:position].split("\n")):
            line = raw_line.strip()

            if line.startswith(HEADING_MARKER):
                return MarkdownContext(
                    title=line.lstrip(HEADING_MARKER).strip(),
                    description=description,
                )

            if not line or line.startswith(FENCE):
                continue

            # Scanning backwards, so the first prose line found is the
            # nearest one above the block; later ones are further away.
            description = description or line

        return MarkdownContext(description=description)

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
