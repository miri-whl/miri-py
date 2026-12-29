"""
Unit tests for PatternsBuilder class.
"""

from miri_py.features.generate.engine.builders.patterns_builder import (
    ExtractedPattern,
    LearningPath,
    LearningPathKind,
    PatternsBuilder,
)


class TestPatternsBuilder:
    """Test cases for PatternsBuilder."""

    def setup_method(self):
        """Set up test fixtures."""
        self.builder = PatternsBuilder()

    def test_patterns_builder_initialization(self):
        """Test patterns builder initialization."""
        assert self.builder is not None

    def test_build_patterns_empty(self):
        """Test building patterns with empty input."""
        patterns = []

        result = self.builder.build_patterns(patterns=patterns)

        assert isinstance(result, dict)
        assert "$schema" in result
        assert "patterns" in result

    def test_build_patterns_single_pattern(self):
        """Test building patterns with single pattern."""
        patterns = [
            {
                "id": "basic-usage",
                "name": "Basic Usage",
                "description": "Basic usage pattern",
                "category": "getting-started",
                "code": "import package\npackage.function()",
                "complexity": "beginner",
            }
        ]

        result = self.builder.build_patterns(patterns=patterns)

        assert isinstance(result, dict)
        assert "$schema" in result
        assert "patterns" in result
        assert len(result["patterns"]) == 1

    def test_build_patterns_multiple_patterns(self):
        """Test building patterns with multiple patterns."""
        patterns = [
            {
                "id": "basic-usage",
                "name": "Basic Usage",
                "description": "Basic usage pattern",
                "category": "getting-started",
                "code": "import package\npackage.function()",
                "complexity": "beginner",
            },
            {
                "id": "advanced-usage",
                "name": "Advanced Usage",
                "description": "Advanced usage pattern",
                "category": "advanced",
                "code": "import package\npackage.advanced_function(config)",
                "complexity": "advanced",
            },
        ]

        result = self.builder.build_patterns(patterns=patterns)

        assert isinstance(result, dict)
        assert len(result["patterns"]) == 2

    def test_build_patterns_with_categories(self):
        """Test building patterns with different categories."""
        patterns = [
            {
                "id": "auth-basic",
                "name": "Basic Authentication",
                "description": "Basic auth pattern",
                "category": "authentication",
                "code": "client.authenticate(user, pass)",
                "complexity": "beginner",
            },
            {
                "id": "data-basic",
                "name": "Basic Data Processing",
                "description": "Basic data pattern",
                "category": "data-processing",
                "code": "processor.process(data)",
                "complexity": "intermediate",
            },
        ]

        result = self.builder.build_patterns(patterns=patterns)

        assert isinstance(result, dict)
        assert "categories" in result
        # Should have multiple categories
        categories = result["categories"]
        assert len(categories) >= 2

    def test_build_patterns_schema_validation(self):
        """Test that patterns include proper schema reference."""
        patterns = []

        result = self.builder.build_patterns(patterns=patterns)

        assert "$schema" in result
        assert "usage-patterns" in result["$schema"]
        assert result["$schema"].startswith("https://miri-whl.github.io/schemas/")

    def test_build_patterns_metadata(self):
        """Test that patterns include proper metadata."""
        patterns = [
            {
                "id": "test-pattern",
                "name": "Test Pattern",
                "description": "Test pattern description",
                "category": "testing",
                "code": "test_code()",
                "complexity": "beginner",
            }
        ]

        result = self.builder.build_patterns(patterns=patterns)

        assert "version" in result
        assert "generated_at" in result
        assert len(result["patterns"]) == 1

    def test_build_categories_empty(self):
        """Test building categories with empty patterns."""
        patterns = []

        categories = self.builder._build_categories(patterns)

        assert isinstance(categories, dict)

    def test_build_categories_single_category(self):
        """Test building categories with single category."""
        from miri_py.features.generate.engine.builders.patterns_builder import (
            ExtractedPattern,
        )

        patterns = [
            ExtractedPattern(id="test1", category="testing", name="Test Pattern 1")
        ]

        categories = self.builder._build_categories(patterns)

        assert isinstance(categories, dict)
        assert "testing" in categories

    def test_build_categories_multiple_categories(self):
        """Test building categories with multiple categories."""
        from miri_py.features.generate.engine.builders.patterns_builder import (
            ExtractedPattern,
        )

        patterns = [
            ExtractedPattern(id="test1", category="testing", name="Test Pattern 1"),
            ExtractedPattern(
                id="auth1", category="authentication", name="Auth Pattern 1"
            ),
        ]

        categories = self.builder._build_categories(patterns)

        assert isinstance(categories, dict)
        assert len(categories) >= 2

    def test_build_learning_paths(self):
        """Test that learning paths are built correctly."""
        patterns = [
            {
                "id": "pattern1",
                "category": "basic",
                "complexity": "beginner",
                "estimated_time": "5 minutes",
            },
            {
                "id": "pattern2",
                "category": "advanced",
                "complexity": "advanced",
                "estimated_time": "15 minutes",
            },
        ]

        result = self.builder.build_patterns(patterns=patterns)

        assert "learning_paths" in result
        learning_paths = result["learning_paths"]
        assert isinstance(learning_paths, dict)


def test_a_learning_path_takes_its_copy_from_its_kind():
    """The path keeps the order it is given and sums the declared times."""
    included = [
        ExtractedPattern(id="b", estimated_time="50 minutes"),
        ExtractedPattern(id="a", estimated_time="25 minutes"),
        ExtractedPattern(id="c"),
    ]

    path = LearningPath.from_kind(LearningPathKind.BEGINNER, included)

    assert path.name == LearningPathKind.BEGINNER.title
    assert path.description == LearningPathKind.BEGINNER.description
    assert path.patterns == ["b", "a", "c"]
    assert path.estimated_total_time == "1 hour 15 minutes"


def test_a_learning_path_invents_no_time():
    """No pattern declares an estimate, so the path has none."""
    path = LearningPath.from_kind(LearningPathKind.COMPLETE, [ExtractedPattern(id="a")])

    assert path.estimated_total_time is None
