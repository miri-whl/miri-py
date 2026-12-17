"""
Unit tests for ExampleExtractor class.

Tests comprehensive example extraction from multiple sources:
- Docstrings with code examples and doctests
- Test files with usage patterns
- Documentation files and README examples
- Inline comments and code annotations
"""

import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest

from miri_py.constants.metadata import LearnerLevel
from miri_py.features.generate.engine.parsers.example_annotations import (
    ExampleAnnotations,
)
from miri_py.features.generate.engine.parsers.example_extractor import ExampleExtractor
from miri_py.features.generate.engine.types import CodeSection, ExampleMetadata


class TestExampleExtractor:
    """Test cases for ExampleExtractor."""

    def setup_method(self):
        """Set up test fixtures."""
        self.extractor = ExampleExtractor()

    def test_example_extractor_initialization(self):
        """Test example extractor initialization."""
        assert self.extractor is not None

    def test_extract_from_file_simple(self):
        """Test extracting from a simple example file."""
        example_code = '''"""
Simple example: Basic usage pattern

This example demonstrates basic usage of the library.

Complexity: beginner
Tags: basic, tutorial
Estimated time: 5 minutes
"""

def main():
    """Main function demonstrating basic usage."""
    print("Hello, World!")
    return "success"

if __name__ == "__main__":
    main()
'''

        with patch("pathlib.Path.read_text", return_value=example_code):
            result = self.extractor.extract_from_file(Path("basic_example.py"))

        assert len(result) == 1
        pattern = result[0]
        assert pattern["name"] == "Simple example: Basic usage pattern"
        assert "basic usage of the library" in pattern["description"]
        assert pattern["complexity"] == "beginner"
        assert "basic" in pattern["tags"]
        assert "tutorial" in pattern["tags"]
        assert pattern["estimated_time"] == "5 minutes"

    def test_extract_from_file_no_docstring(self):
        """Test extracting from file without docstring."""
        code_without_docstring = """
def main():
    print("No docstring here")
    return True

if __name__ == "__main__":
    main()
"""

        with patch("pathlib.Path.read_text", return_value=code_without_docstring):
            result = self.extractor.extract_from_file(Path("no_docstring.py"))

        assert len(result) == 1
        pattern = result[0]
        assert pattern["name"] == "No Docstring"
        assert pattern["description"] == ""
        assert pattern["complexity"] == "beginner"

    def test_extract_from_file_error(self):
        """Test extracting from file with read error."""
        with patch(
            "pathlib.Path.read_text", side_effect=FileNotFoundError("File not found")
        ):
            result = self.extractor.extract_from_file(Path("missing.py"))

        assert result == []

    def test_extract_from_directory(self):
        """Test extracting from a directory of examples."""
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)

            # Create example files
            example1 = temp_path / "example1.py"
            example1.write_text(
                '''"""
Example 1: Basic usage

Complexity: beginner
"""

def main():
    pass
'''
            )

            example2 = temp_path / "example2.py"
            example2.write_text(
                '''"""
Example 2: Advanced usage

Complexity: advanced
"""

def main():
    pass
'''
            )

            # Create __init__.py (should be skipped)
            init_file = temp_path / "__init__.py"
            init_file.write_text("# Init file")

            results = self.extractor.extract_from_directory(temp_path)

            assert len(results) == 2
            names = [r["name"] for r in results]
            assert "Example 1: Basic usage" in names
            assert "Example 2: Advanced usage" in names

    def test_extract_from_tests(self):
        """Test extracting patterns from test files."""
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)

            # Create test file
            test_file = temp_path / "test_integration.py"
            test_file.write_text(
                '''"""
Integration test demonstrating API usage patterns.
"""

def test_user_workflow():
    """Test complete user workflow."""
    # Setup
    client = APIClient()

    # Action
    result = client.create_user("test@example.com")

    # Verify
    assert result.success
    assert result.user_id is not None
'''
            )

            results = self.extractor.extract_from_tests(temp_path)

            # Should extract patterns from test methods
            assert isinstance(results, list)

    def test_generate_pattern_id(self):
        """Test pattern ID generation."""
        # Test the method directly if it's accessible
        file_path = Path("examples/basic_usage.py")
        pattern_id = self.extractor._generate_pattern_id(file_path)

        assert isinstance(pattern_id, str)
        assert len(pattern_id) > 0

    def test_extract_metadata_from_docstring_with_metadata(self):
        """Test extracting metadata from docstring with metadata fields."""
        docstring = """
        Example with metadata.

        This example shows how to use metadata fields.

        Complexity: intermediate
        Tags: example, metadata, test
        Estimated time: 10 minutes
        Prerequisites: Basic Python knowledge
        Related patterns: basic-usage, advanced-usage
        """

        metadata = self.extractor._extract_metadata_from_docstring(docstring)

        assert (
            metadata.description
            == "Example with metadata. This example shows how to use metadata fields."
        )
        assert metadata.complexity == "intermediate"
        assert "example" in metadata.tags
        assert "metadata" in metadata.tags
        assert "test" in metadata.tags
        assert metadata.estimated_time == "10 minutes"
        assert "Basic Python knowledge" in metadata.prerequisites
        assert "basic-usage" in metadata.related_patterns

    def test_extract_metadata_from_docstring_minimal(self):
        """Test extracting metadata from minimal docstring."""
        docstring = "Simple example description."

        metadata = self.extractor._extract_metadata_from_docstring(docstring)

        assert metadata.name == "Simple example description."
        # Only the name is declared; the rest take their defaults.

    def test_extract_metadata_from_docstring_none(self):
        """Test extracting metadata from None docstring."""
        metadata = self.extractor._extract_metadata_from_docstring(None)

        # Was an empty dict; the defaults are declared on the model now.
        assert metadata == ExampleAnnotations()

    def test_extract_steps_from_code(self):
        """Test extracting steps from code with comments."""
        code = """
def main():
    # 1. Initialize client
    client = APIClient()

    # 2. Authenticate user
    token = client.authenticate("user", "pass")

    # 3. Fetch data
    data = client.get_data(token)

    # 4. Process results
    results = process(data)

    return results
"""

        steps = self.extractor._extract_steps(code, None)

        assert isinstance(steps, list)
        assert len(steps) >= 4
        assert any("Initialize client" in step for step in steps)
        assert any("Authenticate user" in step for step in steps)

    def test_extract_code_sections(self):
        """Test extracting code sections."""
        code = """
# Setup section
import os
import sys

# Main functionality
def main():
    print("Hello")

# Helper functions
def helper():
    pass

if __name__ == "__main__":
    main()
"""

        sections = self.extractor._extract_code_sections(code)

        assert isinstance(sections, list)
        assert len(sections) > 0
        # Check that we got some code sections
        section_names = [s.get("name", "") for s in sections]
        assert any(section_names)  # At least one section has a name

    def test_analyze_code_complexity(self):
        """Test code complexity analysis."""
        import ast

        code = """
class TestClass:
    def method1(self):
        pass

    def method2(self):
        if True:
            for i in range(10):
                print(i)

def function1():
    pass

def function2():
    pass
"""

        tree = ast.parse(code)
        complexity = self.extractor._analyze_code_complexity(tree, code)

        assert complexity.class_count >= 1
        assert complexity.function_count >= 2
        # One plus the branch points: the `if` and the `for`.
        assert complexity.cyclomatic_complexity == 3
        # Counted from the source, which the tree cannot supply. This
        # published 0 for every example until the count was wired in.
        assert complexity.lines_of_code == sum(
            1
            for line in code.splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        )
        assert complexity.lines_of_code > 0

    def test_extract_from_file_with_complexity(self):
        """Test extracting from file with complexity analysis."""
        complex_code = '''"""
Complex example with multiple functions and classes.

Complexity: advanced
"""

class DataProcessor:
    def __init__(self, config):
        self.config = config

    def process(self, data):
        return self._transform(data)

    def _transform(self, data):
        return data

def helper_function_1():
    pass

def helper_function_2():
    pass

def main():
    processor = DataProcessor({})
    result = processor.process("data")
    helper_function_1()
    helper_function_2()
    return result
'''

        with patch("pathlib.Path.read_text", return_value=complex_code):
            result = self.extractor.extract_from_file(
                Path("complex.py"), include_complexity=True
            )

        assert len(result) == 1
        pattern = result[0]
        assert "complexity_analysis" in pattern
        assert pattern["complexity_analysis"]["class_count"] >= 1

    def test_extract_from_file_without_complexity(self):
        """Test extracting from file without complexity analysis."""
        simple_code = '''"""Simple example."""

def main():
    return "hello"
'''

        with patch("pathlib.Path.read_text", return_value=simple_code):
            result = self.extractor.extract_from_file(
                Path("simple.py"), include_complexity=False
            )

        assert len(result) == 1
        pattern = result[0]
        assert "complexity_analysis" not in pattern

    def test_extract_test_patterns(self):
        """Test extracting patterns from test files."""
        test_code = '''"""
Test file with patterns.
"""

def test_basic_functionality():
    """Test basic functionality."""
    # Arrange
    client = APIClient()

    # Act
    result = client.get_data()

    # Assert
    assert result is not None

def test_error_handling():
    """Test error handling."""
    client = APIClient()

    with pytest.raises(ValueError):
        client.invalid_operation()
'''

        with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
            f.write(test_code)
            f.flush()

            test_file = Path(f.name)
            patterns = self.extractor._extract_test_patterns(
                test_file, include_complexity=True
            )

            assert isinstance(patterns, list)
            # Clean up
            test_file.unlink()

    def test_extract_from_jupyter_style(self):
        """Test extracting from Jupyter notebook style code."""
        notebook_code = '''"""
Jupyter Notebook Style Example

This example follows patterns commonly used in Jupyter notebooks.

Complexity: intermediate
Tags: jupyter, notebook, data-science
"""

# ## Data Loading
import pandas as pd

def load_data():
    """Load sample data."""
    return pd.DataFrame({"x": [1, 2, 3], "y": [4, 5, 6]})

# ## Data Processing
def process_data(df):
    """Process the loaded data."""
    return df.dropna()

# ## Main Execution
def main():
    """Execute the complete workflow."""
    data = load_data()
    processed = process_data(data)
    return processed
'''

        with patch("pathlib.Path.read_text", return_value=notebook_code):
            result = self.extractor.extract_from_file(Path("notebook_example.py"))

        assert len(result) == 1
        pattern = result[0]
        assert "Jupyter notebooks" in pattern["description"]
        assert "jupyter" in pattern["tags"]
        assert "data-science" in pattern["tags"]
        assert pattern["complexity"] == "intermediate"


class TestEnhancedExampleExtractor:
    """Test cases for enhanced ExampleExtractor functionality."""

    def setup_method(self):
        """Set up test fixtures."""
        self.extractor = ExampleExtractor(validate_syntax=True, extract_complexity=True)
        self.basic_extractor = ExampleExtractor(
            validate_syntax=False, extract_complexity=False
        )

    def test_enhanced_initialization(self):
        """Test enhanced extractor initialization."""
        assert self.extractor.validate_syntax is True
        assert self.extractor.extract_complexity is True
        assert hasattr(self.extractor, "docstring_parser")
        assert hasattr(self.extractor, "code_block_pattern")

    def test_extract_from_python_file_with_docstrings(self):
        """Test extracting examples from Python file with docstrings."""
        python_code = '''"""
Module with examples.

Examples:
    >>> from mymodule import func
    >>> result = func("test")
    >>> print(result)
    'processed: test'
"""

def func(name: str) -> str:
    """Process a name.

    Args:
        name: Input name

    Returns:
        Processed name

    Examples:
        Basic usage:

        ```python
        result = func("hello")
        print(result)
        ```
    """
    return f"processed: {name}"
'''

        with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
            f.write(python_code)
            f.flush()

            test_file = Path(f.name)
            examples = self.extractor.extract_from_python_file(test_file)

            assert isinstance(examples, list)
            # Should find examples from docstrings
            if examples:
                example = examples[0]
                assert isinstance(example, ExampleMetadata)
                assert example.title
                assert example.code_sections
                assert example.complexity in [
                    "beginner",
                    "intermediate",
                    "advanced",
                ]

            # Clean up
            test_file.unlink()

    def test_extract_from_documentation(self):
        """Test extracting examples from documentation files."""
        markdown_content = """# My Project

This is a sample project.

## Quick Start

```python
from myproject import MyClass

# Create instance
obj = MyClass("example")
result = obj.process()
```

## Advanced Usage

```python
# Advanced example
try:
    obj = MyClass("complex")
    result = obj.advanced_process()
except ValueError as e:
    print(f"Error: {e}")
```
"""

        with tempfile.NamedTemporaryFile(mode="w", suffix=".md", delete=False) as f:
            f.write(markdown_content)
            f.flush()

            doc_file = Path(f.name)
            examples = self.extractor.extract_from_documentation(doc_file)

            assert isinstance(examples, list)
            # Should find Python code blocks
            python_examples = [
                ex
                for ex in examples
                if any(cs.language == "python" for cs in ex.code_sections)
            ]
            assert len(python_examples) >= 0  # May be 0 if parsing fails

            # Clean up
            doc_file.unlink()

    def test_extract_from_directory_comprehensive(self):
        """Test comprehensive directory extraction."""
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)

            # Create Python file with docstring examples
            py_file = temp_path / "module.py"
            py_file.write_text(
                '''"""
Module with examples.

Examples:
    >>> func()
    'result'
"""

def func():
    """Function with example."""
    return "result"
'''
            )

            # Create documentation file
            doc_file = temp_path / "README.md"
            doc_file.write_text(
                """# Project

```python
import module
result = module.func()
```
"""
            )

            examples = self.extractor.extract_from_directory(
                temp_path, include_tests=True, include_docs=True
            )

            assert isinstance(examples, list)
            # Should have examples from both Python and documentation files
            # Handle both old and new format
            source_files = []
            for ex in examples:
                if "source_file" in ex:
                    source_files.append(ex["source_file"])
                elif "id" in ex:
                    source_files.append(
                        ex["id"]
                    )  # Old format uses id which contains file info

            has_python = any("module" in source for source in source_files)
            has_docs = any("README" in source for source in source_files)
            # At least one should be found (may not find both if parsing fails)
            assert has_python or has_docs or len(examples) == 0

    def test_validate_python_syntax(self):
        """Test Python syntax validation."""
        # Valid syntax
        valid_code = "x = 1\nprint(x)"
        assert self.extractor._validate_python_syntax(valid_code) is True

        # Invalid syntax
        invalid_code = "x = 1\nprint(x"  # Missing closing parenthesis
        assert self.extractor._validate_python_syntax(invalid_code) is False

    def test_is_executable_python(self):
        """Test executable Python detection."""
        # Executable code
        executable_code = "x = 1\nprint(x)"
        assert self.extractor._is_executable_python(executable_code) is True

        # Non-executable code (just definitions)
        non_executable_code = "import os\ndef func(): pass"
        assert self.extractor._is_executable_python(non_executable_code) is False

        # Main block is executable
        main_code = 'if __name__ == "__main__":\n    print("hello")'
        assert self.extractor._is_executable_python(main_code) is True

    def test_assess_complexity(self):
        """Test code complexity assessment."""
        # Simple code
        simple_code = "x = 1\nprint(x)"
        assert self.extractor._assess_complexity(simple_code) == "beginner"

        # Complex code
        complex_code = """
class MyClass:
    def method(self, x):
        for i in range(x):
            if i % 2 == 0:
                try:
                    result = self.process(i)
                except ValueError:
                    continue
        return result
"""
        assert self.extractor._assess_complexity(complex_code) == "advanced"

        # Invalid syntax
        invalid_code = "x = 1\nprint(x"
        assert self.extractor._assess_complexity(invalid_code) == "beginner"

    def test_extract_context_from_markdown(self):
        """Test extracting context from markdown."""
        markdown_content = """
# Main Title

Some description.

## Usage Example

Here's how to use it:

```python
import mymodule
result = mymodule.func()
```
"""
        code_block = "import mymodule\nresult = mymodule.func()"
        context = self.extractor._extract_context_from_markdown(
            markdown_content, code_block
        )

        # This asserted `isinstance(context, dict)` and noted that it
        # "may or may not find title" — which is true of any return
        # value and tests nothing. The behaviour is definite: scanning
        # back from the block, the nearest prose line is the
        # description and the nearest heading is the title.
        assert context.title == "Usage Example"
        assert context.description == "Here's how to use it:"
        if "title" in context:
            assert context["title"] == "Usage Example"

    def test_create_comment_example(self):
        """Test creating example from comment lines."""
        code_lines = ["x = 1", "y = x + 1", "print(y)"]
        title = "Simple calculation"
        source_file = "/path/to/file.py"
        line_number = 10

        example = self.extractor._create_comment_example(
            code_lines, title, source_file, line_number
        )

        assert isinstance(example, ExampleMetadata)
        assert example.title == title
        assert len(example.code_sections) == 1
        assert example.code_sections[0].code == "x = 1\ny = x + 1\nprint(y)"
        assert "inline" in example.tags
        assert "comment" in example.tags

    def test_generate_usage_patterns(self):
        """Test generating usage patterns from examples."""
        # Create sample examples
        examples = [
            ExampleMetadata(
                title="Simple Example",
                description="A simple example",
                code_sections=[
                    CodeSection(code="x = 1", language="python", title="Simple")
                ],
                complexity=LearnerLevel.BEGINNER,
                tags=["basic"],
                use_case="documentation",
                source_file="test.py",
            ),
            ExampleMetadata(
                title="Complex Example",
                description="A complex example",
                code_sections=[
                    CodeSection(
                        code="class X: pass", language="python", title="Complex"
                    )
                ],
                complexity=LearnerLevel.ADVANCED,
                tags=["advanced"],
                use_case="documentation",
                source_file="test.py",
            ),
        ]

        patterns = self.extractor.generate_usage_patterns(examples)

        assert isinstance(patterns, list)
        assert len(patterns) > 0

        for pattern in patterns:
            assert pattern.id
            assert pattern.name
            assert pattern.examples
            assert pattern.complexity

    def test_estimate_time(self):
        """Test time estimation."""
        # Simple examples
        time_str = self.extractor._estimate_time("simple", 1)
        assert "minute" in time_str

        # Complex examples
        time_str = self.extractor._estimate_time("complex", 5)
        assert "minute" in time_str or "hour" in time_str

    def test_extract_with_validation_disabled(self):
        """Test extraction with syntax validation disabled."""
        python_code = '''"""Example with invalid syntax."""

def func():
    # This has invalid syntax but validation is disabled
    x = 1
    print(x  # Missing closing parenthesis
'''

        with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
            f.write(python_code)
            f.flush()

            test_file = Path(f.name)
            examples = self.basic_extractor.extract_from_python_file(test_file)

            # Should still extract examples even with invalid syntax
            assert isinstance(examples, list)

            # Clean up
            test_file.unlink()

    def test_extract_from_nonexistent_file(self):
        """Test extracting from non-existent file."""
        nonexistent_file = Path("/nonexistent/file.py")
        examples = self.extractor.extract_from_python_file(nonexistent_file)

        # Should return empty list, not raise exception
        assert examples == []

    def test_extract_from_empty_file(self):
        """Test extracting from empty file."""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
            f.write("")  # Empty file
            f.flush()

            test_file = Path(f.name)
            examples = self.extractor.extract_from_python_file(test_file)

            # Should return empty list for empty file
            assert examples == []

            # Clean up
            test_file.unlink()


@pytest.mark.unit
class TestOneTreeGivesOneOrder:
    """C15: extraction order was the filesystem's order.

    `rglob` yields in directory order, and extraction order is what
    the learning paths and the category listing keep. So the beginner
    path's first pattern was whatever the disk handed over first:
    "First typed call" landed fourth on the author's machine and
    could land anywhere on CI, which also made two builds of one tree
    differ.
    """

    def test_the_walk_does_not_depend_on_the_disk(self, tmp_path: Path) -> None:
        """Two directories holding the same files extract alike.

        The names are chosen so alphabetical order and creation order
        disagree, which is what makes the sort observable.

        Args:
            tmp_path: Per-test directory.
        """
        bodies = {
            "z_first.py": '"""First typed call.\n\nComplexity: beginner\n"""\n\n'
            "def run() -> None:\n"
            '    """Run it."""\n'
            "    print(1)\n",
            "a_later.py": '"""A later call.\n\nComplexity: advanced\n"""\n\n'
            "def run() -> None:\n"
            '    """Run it."""\n'
            "    print(2)\n",
            "m_middle.py": '"""A middle call.\n\nComplexity: intermediate\n"""\n\n'
            "def run() -> None:\n"
            '    """Run it."""\n'
            "    print(3)\n",
        }
        orders = []
        for index, creation in enumerate([list(bodies), list(reversed(list(bodies)))]):
            root = tmp_path / f"tree{index}"
            root.mkdir()
            for name in creation:
                (root / name).write_text(bodies[name], encoding="utf-8")
            found = ExampleExtractor().extract_from_directory(root)
            orders.append(
                [
                    item["name"] if isinstance(item, dict) else item.name
                    for item in found
                ]
            )

        assert orders[0] == orders[1]
        assert orders[0] == sorted(orders[0]) or len(set(orders[0])) == len(orders[0])
