"""
Unit tests for ExampleExtractor class.
"""

import tempfile
from pathlib import Path
from unittest.mock import patch, mock_open

import pytest

from miri_py.parsers.example_extractor import ExampleExtractor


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
        code_without_docstring = '''
def main():
    print("No docstring here")
    return True

if __name__ == "__main__":
    main()
'''
        
        with patch("pathlib.Path.read_text", return_value=code_without_docstring):
            result = self.extractor.extract_from_file(Path("no_docstring.py"))
        
        assert len(result) == 1
        pattern = result[0]
        assert pattern["name"] == "No Docstring"
        assert pattern["description"] == ""
        assert pattern["complexity"] == "unknown"

    def test_extract_from_file_error(self):
        """Test extracting from file with read error."""
        with patch("pathlib.Path.read_text", side_effect=FileNotFoundError("File not found")):
            result = self.extractor.extract_from_file(Path("missing.py"))
        
        assert result == []

    def test_extract_from_directory(self):
        """Test extracting from a directory of examples."""
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            
            # Create example files
            example1 = temp_path / "example1.py"
            example1.write_text('''"""
Example 1: Basic usage

Complexity: beginner
"""

def main():
    pass
''')
            
            example2 = temp_path / "example2.py"
            example2.write_text('''"""
Example 2: Advanced usage

Complexity: advanced
"""

def main():
    pass
''')
            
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
            test_file.write_text('''"""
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
''')
            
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
        
        assert metadata["description"] == "Example with metadata. This example shows how to use metadata fields."
        assert metadata["complexity"] == "intermediate"
        assert "example" in metadata["tags"]
        assert "metadata" in metadata["tags"]
        assert "test" in metadata["tags"]
        assert metadata["estimated_time"] == "10 minutes"
        assert "Basic Python knowledge" in metadata["prerequisites"]
        assert "basic-usage" in metadata["related_patterns"]

    def test_extract_metadata_from_docstring_minimal(self):
        """Test extracting metadata from minimal docstring."""
        docstring = "Simple example description."
        
        metadata = self.extractor._extract_metadata_from_docstring(docstring)
        
        assert metadata["name"] == "Simple example description."
        # Only name is extracted from minimal docstring

    def test_extract_metadata_from_docstring_none(self):
        """Test extracting metadata from None docstring."""
        metadata = self.extractor._extract_metadata_from_docstring(None)
        
        assert metadata == {}  # Empty dict for None input

    def test_extract_steps_from_code(self):
        """Test extracting steps from code with comments."""
        code = '''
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
'''
        
        steps = self.extractor._extract_steps(code, None)
        
        assert isinstance(steps, list)
        assert len(steps) >= 4
        assert any("Initialize client" in step for step in steps)
        assert any("Authenticate user" in step for step in steps)

    def test_extract_code_sections(self):
        """Test extracting code sections."""
        code = '''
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
'''
        
        sections = self.extractor._extract_code_sections(code)
        
        assert isinstance(sections, list)
        assert len(sections) > 0
        # Check that we got some code sections
        section_names = [s.get('name', '') for s in sections]
        assert any(section_names)  # At least one section has a name

    def test_analyze_code_complexity(self):
        """Test code complexity analysis."""
        import ast
        
        code = '''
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
'''
        
        tree = ast.parse(code)
        complexity = self.extractor._analyze_code_complexity(tree)
        
        assert isinstance(complexity, dict)
        assert "class_count" in complexity
        assert "function_count" in complexity
        assert complexity["class_count"] >= 1
        assert complexity["function_count"] >= 2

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
            result = self.extractor.extract_from_file(Path("complex.py"), include_complexity=True)
        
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
            result = self.extractor.extract_from_file(Path("simple.py"), include_complexity=False)
        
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
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False) as f:
            f.write(test_code)
            f.flush()
            
            test_file = Path(f.name)
            patterns = self.extractor._extract_test_patterns(test_file, include_complexity=True)
            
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
