"""Turning examples into the usage-pattern records the builders read.

Split out of `example_extractor`, which reached 846 lines carrying both
halves: reading examples out of source, and shaping them into patterns.

A mixin rather than a separate object, so every existing call site on
`ExampleExtractor` keeps working unchanged.
"""

from __future__ import annotations

import ast
import logging
import re
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Final, TypeAlias

from .....constants.metadata import (
    COMPLEXITY_ADVANCED,
    COMPLEXITY_BEGINNER,
    COMPLEXITY_INTERMEDIATE,
)
from .....core.json_types import JsonObject
from ..types import (
    ExampleMetadata,
    ExamplePattern,
    UsagePatternRecord,
)
from .example_annotations import ExampleAnnotations, antipatterns_in, key_points_in

logger = logging.getLogger(__name__)

# What the extractor hands on: `UsagePatternRecord` flattened, plus
# the `complexity_analysis` the schema permits without naming.
PatternRecord: TypeAlias = JsonObject

# The one key added after the model, because the model does not declare
# it — named here so the addition and any later read agree.
_FIELD_COMPLEXITY_ANALYSIS: Final[str] = "complexity_analysis"

# How long one example of each complexity takes to read.
MINUTES_PER_EXAMPLE: dict[str, int] = {
    COMPLEXITY_BEGINNER: 2,
    COMPLEXITY_INTERMEDIATE: 5,
    COMPLEXITY_ADVANCED: 10,
}
DEFAULT_MINUTES_PER_EXAMPLE: int = 5

# Under this the estimate is reported as a floor rather than a number.
BRIEF_MINUTES: int = 5
MINUTES_PER_HOUR: int = 60

# How many flake8-style findings a pattern record carries.
MAX_REPORTED_ISSUES: int = 20


# A function with no branches still costs one path through it.
BASE_COMPLEXITY: Final[int] = 1


#: A comment-only or blank line costs a reader nothing to run, so
#: neither counts toward what the example weighs.
_COMMENT_PREFIX: Final[str] = "#"


def _counted_lines(source: str) -> int:
    """Non-blank, non-comment lines in one example.

    Args:
        source: The example's text.

    Returns:
        How many lines carry code.
    """
    return sum(
        1
        for line in source.splitlines()
        if line.strip() and not line.lstrip().startswith(_COMMENT_PREFIX)
    )


@dataclass(frozen=True)
class CodeComplexity:
    """What an example's code costs a reader.

    Was a five-key dict literal accumulated through an if/elif chain.

    `lines_of_code` published zero for every example ever built: the
    loop that built the dict incremented the other four and never
    touched it, and `_analyze_code_complexity` was handed only the
    parsed tree, which cannot count lines. It was then held at zero
    deliberately, on the grounds that changing a published value is a
    change to what consumers read.

    That reasoning is withdrawn. The field is named `lines_of_code` and
    reported 0 for an 85-line example — a false statement in published
    metadata, which is the defect this project exists to find in other
    people's wheels. A value that has only ever been 0 has no consumer
    that can be depending on it, `complexity_analysis` is not a field
    `usage-patterns-v1.json` names or constrains, and the document's
    shape does not move: only the number becomes true.

    Attributes:
        cyclomatic_complexity: One plus the number of branch points.
        cognitive_complexity: The number of branch points.
        lines_of_code: Non-blank, non-comment lines in the example.
        function_count: Functions defined in the example.
        class_count: Classes defined in the example.
    """

    cyclomatic_complexity: int = BASE_COMPLEXITY
    cognitive_complexity: int = 0
    lines_of_code: int = 0
    function_count: int = 0
    class_count: int = 0


class PatternExtraction(ABC):
    """How an extractor turns examples into pattern records.

    The three reader methods it calls are declared abstract here, so a
    class mixing this in without them fails at construction rather than
    at the call.
    """

    @abstractmethod
    def _extract_metadata_from_docstring(
        self, docstring: str | None
    ) -> ExampleAnnotations:
        """The metadata a file docstring declares.

        Args:
            docstring: The module docstring.

        Returns:
            Its declared fields, with defaults for what it omits.
        """

    @abstractmethod
    def _extract_code_sections(self, content: str) -> list[dict[str, str]]:
        """The runnable sections of a file.

        Args:
            content: The file's source.

        Returns:
            Its code sections.
        """

    @abstractmethod
    def _extract_steps(self, content: str, docstring: str | None) -> list[str]:
        """The step-by-step explanation an example carries.

        Args:
            content: The example's source.
            docstring: Its module docstring.

        Returns:
            The steps.
        """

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

            # Eight `.get(key, default)` reads stood here, against a
            # mapping whose keys are the annotation model's own field
            # names. `key_points` was among them and was not one of
            # them: no docstring label produced it, so that read
            # returned its default every time and every example ever
            # built shipped an empty list. `Key points:` is now a label
            # like the rest, so a file that declares them publishes
            # them.
            record = UsagePatternRecord(
                id=pattern_id,
                name=metadata.name or file_path.stem.replace("_", " ").title(),
                description=metadata.description,
                complexity=metadata.complexity_for(content),
                category=metadata.category,
                tags=metadata.tags,
                code=content,
                explanation={
                    "steps": self._extract_steps(content, docstring),
                    "key_points": key_points_in(docstring or ""),
                },
                variations=[],
                # Author-declared, never inferred: the schema says so
                # and MIRI-CONSUMER-040's rationale is that these are
                # the guidance least recoverable from a signature.
                antipatterns=antipatterns_in(docstring or "") or None,
                related_patterns=metadata.related_patterns,
                prerequisites=metadata.prerequisites,
                estimated_time=metadata.estimated_time,
                order=metadata.order,
            )

            # `complexity_analysis` is not one of the schema's named
            # fields — it is permitted rather than declared — so it
            # rides in the model's extras, which is what a dict
            # subscript used to express.
            pattern = record.model_dump(exclude_none=True)
            if include_complexity:
                pattern[_FIELD_COMPLEXITY_ANALYSIS] = asdict(
                    self._analyze_code_complexity(tree, content)
                )

            return [pattern]

        except Exception as e:
            logger.warning("Error extracting from %s: %s", file_path, e)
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
                logger.warning("Could not extract from test %s: %s", test_file, e)

        return patterns

    def _generate_pattern_id(self, file_path: Path) -> str:
        """Generate a pattern ID from file path."""
        # Convert file path to snake_case ID
        name = file_path.stem
        # Remove common prefixes/suffixes
        name = re.sub(r"^(example_|test_)", "", name)
        name = re.sub(r"(_example|_test)$", "", name)
        return name

    def _analyze_code_complexity(self, tree: ast.AST, source: str) -> CodeComplexity:
        """What an example's code costs a reader.

        Args:
            tree: The parsed example.
            source: Its text, which the tree cannot supply — counting
                lines was impossible from the tree alone, which is why
                the count was zero.

        Returns:
            Its complexity.
        """
        nodes = list(ast.walk(tree))
        branches = sum(
            1
            for node in nodes
            if isinstance(node, ast.If | ast.While | ast.For | ast.Try)
        )

        return CodeComplexity(
            lines_of_code=_counted_lines(source),
            cyclomatic_complexity=BASE_COMPLEXITY + branches,
            cognitive_complexity=branches,
            function_count=sum(
                1 for node in nodes if isinstance(node, ast.FunctionDef)
            ),
            class_count=sum(1 for node in nodes if isinstance(node, ast.ClassDef)),
        )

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
            logger.warning("Error extracting test patterns from %s: %s", test_file, e)
            return []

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
            key = (example.use_case, example.complexity)
            grouped_examples.setdefault(key, []).append(example)

        # Create patterns from groups
        for (use_case, complexity), group_examples in grouped_examples.items():
            patterns.append(
                ExamplePattern(
                    id=f"{use_case}_{complexity}_{len(patterns)}",
                    name=f"{use_case.title()} - {complexity.title()} Examples",
                    description=f"Collection of {complexity} examples for {use_case}",
                    examples=group_examples,
                    complexity=complexity,
                    category=use_case,
                    tags=sorted({tag for ex in group_examples for tag in ex.tags}),
                    prerequisites=[],
                    estimated_time=self._estimate_time(complexity, len(group_examples)),
                )
            )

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
