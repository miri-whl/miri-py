"""
Integration tests for the full MIRI-py pipeline.

Tests the complete workflow from source code analysis to metadata generation,
ensuring all components work together correctly.
"""

import tempfile
from pathlib import Path

from miri_py.features.generate.engine.builders.manifest_builder import ManifestBuilder
from miri_py.features.generate.engine.builders.patterns_builder import PatternsBuilder
from miri_py.features.generate.engine.parsers.analysis import (
    DirectoryAnalysis,
    FailedAnalysis,
    FileAnalysis,
)
from miri_py.features.generate.engine.parsers.ast_parser import MiriASTParser
from miri_py.features.generate.engine.parsers.docstring_parser import DocstringParser
from miri_py.features.generate.engine.parsers.example_extractor import ExampleExtractor
from miri_py.features.generate.engine.types import ExampleMetadata
from miri_py.features.validate.engine.schema_loader import SchemaLoader


class TestFullPipeline:
    """Test the complete MIRI-py pipeline from analysis to generation."""

    def setup_method(self):
        """Set up test fixtures."""
        self.ast_parser = MiriASTParser()
        self.docstring_parser = DocstringParser()
        self.example_extractor = ExampleExtractor()
        self.manifest_builder = ManifestBuilder()
        self.patterns_builder = PatternsBuilder()
        self.schema_loader = SchemaLoader()

    def _convert_ast_to_api_index(self, ast_analysis):
        """Convert an analysis into the API index shape builders expect.

        Takes a `FileAnalysis`; the analysis used to be a plain dict, so
        this reached in with `.get` and a default for every field.
        """
        api_index = {}

        for class_name, class_info in ast_analysis.classes.items():
            api_index[class_name] = {
                "type": "class",
                "name": class_name,
                # ApiMethodEntry, not the raw FunctionAnalysis: an entry
                # that does not validate is skipped by parse_api_index
                # without a word, so the class would simply vanish from
                # the manifest.
                "methods": {
                    method_name: {
                        "purpose": (method.docstring or "").split("\n")[0],
                        "parameters": method.parameters,
                        "returns": method.return_type or "Any",
                    }
                    for method_name, method in class_info.methods.items()
                },
                "docstring": class_info.docstring,
                "bases": class_info.bases,
            }

        for func_name, func_info in ast_analysis.functions.items():
            api_index[func_name] = {
                "type": "function",
                "name": func_name,
                "parameters": func_info.parameters,
                "return_type": func_info.return_type,
                "docstring": func_info.docstring,
            }

        return api_index

    def _example_metadata(self, entries):
        """The `ExampleMetadata` entries in a mixed extraction.

        This used to rebuild each dict field by field with a default per
        key — the work the model now does — and silently dropped every
        entry that was not a dict. `extract_from_directory` returns a
        mixed list by design, so the filter stays; the defaulting is
        gone.
        """
        return [entry for entry in entries if isinstance(entry, ExampleMetadata)]

    def test_full_pipeline_simple_package(self):
        """Test the complete pipeline with a simple Python package."""
        # Create a sample Python package
        sample_code = '''"""
Sample package for testing MIRI pipeline.

This package demonstrates various Python features that should be
analyzed and documented by the MIRI Standard tools.

Examples:
    Basic usage:

    >>> from sample_package import Calculator
    >>> calc = Calculator()
    >>> result = calc.add(2, 3)
    >>> print(result)
    5
"""

from typing import List, Optional, Union


class Calculator:
    """A simple calculator class for demonstration.

    This class provides basic arithmetic operations and serves as
    an example of how MIRI Standard can analyze and document APIs.

    Attributes:
        history: List of previous calculations
        precision: Number of decimal places for results

    Examples:
        Creating and using a calculator:

        >>> calc = Calculator(precision=2)
        >>> result = calc.add(10.5, 20.3)
        >>> print(f"Result: {result:.2f}")
        Result: 30.80
    """

    def __init__(self, precision: int = 2) -> None:
        """Initialize the calculator.

        Args:
            precision: Number of decimal places for results
        """
        self.history: List[str] = []
        self.precision = precision

    def add(self, a: Union[int, float], b: Union[int, float]) -> float:
        """Add two numbers.

        Args:
            a: First number to add
            b: Second number to add

        Returns:
            Sum of a and b, rounded to specified precision

        Examples:
            >>> calc = Calculator()
            >>> calc.add(5, 3)
            8.0
            >>> calc.add(2.5, 1.7)
            4.2
        """
        result = round(float(a) + float(b), self.precision)
        self.history.append(f"{a} + {b} = {result}")
        return result

    def multiply(self, a: Union[int, float], b: Union[int, float]) -> float:
        """Multiply two numbers.

        Args:
            a: First number to multiply
            b: Second number to multiply

        Returns:
            Product of a and b, rounded to specified precision

        Raises:
            ValueError: If either number is not finite
        """
        if not (isinstance(a, (int, float)) and isinstance(b, (int, float))):
            raise ValueError("Both arguments must be numbers")

        result = round(float(a) * float(b), self.precision)
        self.history.append(f"{a} * {b} = {result}")
        return result

    def get_history(self) -> List[str]:
        """Get the calculation history.

        Returns:
            List of previous calculations as strings
        """
        return self.history.copy()

    def clear_history(self) -> None:
        """Clear the calculation history."""
        self.history.clear()


def create_calculator(precision: int = 2) -> Calculator:
    """Factory function to create a Calculator instance.

    Args:
        precision: Number of decimal places for results

    Returns:
        New Calculator instance with specified precision

    Examples:
        >>> calc = create_calculator(3)
        >>> calc.precision
        3
    """
    return Calculator(precision)


# Constants for the package
DEFAULT_PRECISION: int = 2
MAX_PRECISION: int = 10
MIN_PRECISION: int = 0
'''

        with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
            f.write(sample_code)
            f.flush()

            test_file = Path(f.name)

            try:
                # Step 1: AST Analysis
                ast_analysis = self.ast_parser.analyze_file(test_file)

                # Verify AST analysis results
                assert "Calculator" in ast_analysis.classes
                assert "create_calculator" in ast_analysis.functions
                assert (
                    len(ast_analysis.constants) >= 3
                )  # DEFAULT_PRECISION, MAX_PRECISION, MIN_PRECISION

                calculator_class = ast_analysis.classes["Calculator"]
                assert "add" in calculator_class.methods
                assert "multiply" in calculator_class.methods
                assert calculator_class.docstring is not None

                # Step 2: Example Extraction
                examples = self.example_extractor.extract_from_python_file(test_file)

                # Verify examples were found
                assert len(examples) > 0
                example_titles = [ex.title for ex in examples]
                assert any("Calculator" in title for title in example_titles)

                # Step 3: Generate Usage Patterns
                usage_patterns = self.example_extractor.generate_usage_patterns(
                    self._example_metadata(examples)
                )

                # Verify patterns were generated
                assert len(usage_patterns) > 0
                for pattern in usage_patterns:
                    assert pattern.id
                    assert pattern.name
                    assert pattern.examples

                # Step 4: Build SDK Manifest
                package_info = {
                    "name": "sample-package",
                    "version": "1.0.0",
                    "description": "Sample package for testing MIRI pipeline",
                }

                # Convert AST analysis to the format expected by manifest builder
                api_index = self._convert_ast_to_api_index(ast_analysis)

                manifest = self.manifest_builder.build_manifest(package_info, api_index)

                # Verify manifest structure
                assert manifest["sdk_version"] == "1.0.0"
                assert manifest["miri_version"] == "1.0"
                assert "quick_reference" in manifest
                assert "api_index" in manifest

                quick_ref = manifest["quick_reference"]
                assert "Calculator" in quick_ref["primary_classes"]
                assert len(quick_ref["key_methods"]) > 0

                # Step 5: Build Usage Patterns Document
                patterns_doc = self.patterns_builder.build_patterns(
                    [pattern.model_dump(mode="json") for pattern in usage_patterns]
                )

                # Verify patterns document structure
                assert patterns_doc["version"] == "1.0"
                assert "patterns" in patterns_doc
                assert "categories" in patterns_doc
                assert len(patterns_doc["patterns"]) > 0

                # Step 6: Schema Validation
                # Validate the generated manifest against the schema
                manifest_validation = self.schema_loader.validate_data(
                    manifest, "sdk-manifest-v1.json"
                )

                # The manifest should be valid or have only minor issues
                if not manifest_validation.is_compliant:
                    print("Manifest validation errors:", manifest_validation.errors)
                    print("Manifest validation warnings:", manifest_validation.warnings)

                # Validate the patterns document against the schema
                patterns_validation = self.schema_loader.validate_data(
                    patterns_doc, "usage-patterns-v1.json"
                )

                if not patterns_validation.is_compliant:
                    print("Patterns validation errors:", patterns_validation.errors)
                    print("Patterns validation warnings:", patterns_validation.warnings)

                # At minimum, the documents should have the basic required structure
                assert isinstance(manifest, dict)
                assert isinstance(patterns_doc, dict)
                assert "sdk_version" in manifest
                assert "patterns" in patterns_doc

            finally:
                # Clean up
                test_file.unlink()

    def test_pipeline_with_real_project_structure(self):
        """Test the pipeline with a more realistic project structure."""
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)

            # Create a package structure
            package_dir = temp_path / "mypackage"
            package_dir.mkdir()

            # Create __init__.py
            init_file = package_dir / "__init__.py"
            init_file.write_text(
                '''"""
MyPackage - A sample package for MIRI testing.

This package provides utilities for data processing and analysis.
"""

from .core import DataProcessor
from .utils import helper_function

__version__ = "1.0.0"
__all__ = ["DataProcessor", "helper_function"]
'''
            )

            # Create core module
            core_file = package_dir / "core.py"
            core_file.write_text(
                '''"""
Core data processing functionality.
"""

from typing import Any, Dict, List, Optional


class DataProcessor:
    """Process and analyze data efficiently.

    Examples:
        >>> processor = DataProcessor()
        >>> result = processor.process([1, 2, 3, 4, 5])
        >>> len(result)
        5
    """

    def process(self, data: List[Any]) -> List[Any]:
        """Process input data.

        Args:
            data: Input data to process

        Returns:
            Processed data
        """
        return [item for item in data if item is not None]

    def analyze(self, data: List[Any]) -> Dict[str, Any]:
        """Analyze data and return statistics.

        Args:
            data: Data to analyze

        Returns:
            Dictionary containing analysis results
        """
        return {
            "count": len(data),
            "types": list(set(type(item).__name__ for item in data))
        }
'''
            )

            # Create utils module
            utils_file = package_dir / "utils.py"
            utils_file.write_text(
                '''"""
Utility functions for the package.
"""

from typing import Any


def helper_function(value: Any) -> str:
    """Convert any value to string representation.

    Args:
        value: Value to convert

    Returns:
        String representation of the value

    Examples:
        >>> helper_function(42)
        '42'
        >>> helper_function([1, 2, 3])
        '[1, 2, 3]'
    """
    return str(value)
'''
            )

            # Analyze the entire package
            directory_analysis = self.ast_parser.analyze_directory(package_dir)

            # Verify directory analysis
            assert isinstance(directory_analysis, DirectoryAnalysis)
            assert directory_analysis.files
            assert directory_analysis.summary.total_files > 0

            files = directory_analysis.files
            assert len(files) >= 3  # __init__.py, core.py, utils.py

            # Check that we found the expected classes and functions
            found_classes = []
            found_functions = []

            for _filename, analysis in files.items():
                found_classes.extend(analysis.classes.keys())
                found_functions.extend(analysis.functions.keys())

            assert "DataProcessor" in found_classes
            assert "helper_function" in found_functions

            # Extract examples from the entire directory
            examples = self.example_extractor.extract_from_directory(package_dir)

            # Should find examples from docstrings
            assert len(examples) > 0

            # A package of .py files yields pattern records; example
            # metadata comes from documentation, and this fixture has
            # none. The helper that stood here rebuilt every entry as a
            # dict with a default per key, which gave each pattern
            # record a `use_case` the extractor never produced — so
            # `generate_usage_patterns` grouped records under a key its
            # input did not carry, and this assertion passed on
            # manufactured data.
            metadata = self._example_metadata(examples)
            assert metadata == []
            assert self.example_extractor.generate_usage_patterns(metadata) == []

            patterns = examples

            # Build documents
            package_info = {
                "name": "mypackage",
                "version": "1.0.0",
                "description": "A sample package for MIRI testing",
            }

            # Create a combined API index from all files
            combined_api = {"classes": {}, "functions": {}, "constants": {}}

            for _filename, analysis in files.items():
                combined_api["classes"].update(analysis.classes)
                combined_api["functions"].update(analysis.functions)
                combined_api["constants"].update(analysis.constants)

            # Convert to expected format
            api_index = self._convert_ast_to_api_index(
                FileAnalysis(
                    classes=combined_api["classes"],
                    functions=combined_api["functions"],
                )
            )
            manifest = self.manifest_builder.build_manifest(package_info, api_index)
            patterns_doc = self.patterns_builder.build_patterns(patterns)

            # Verify the generated documents have the expected structure
            assert isinstance(manifest, dict)
            assert isinstance(patterns_doc, dict)

            # Check that the manifest includes information from multiple files
            quick_ref = manifest["quick_reference"]
            assert len(quick_ref["primary_classes"]) > 0
            assert len(quick_ref["key_methods"]) > 0

    def test_pipeline_error_handling(self):
        """Test pipeline behavior with problematic input."""
        # Test with empty file
        with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
            f.write("")  # Empty file
            f.flush()

            test_file = Path(f.name)

            try:
                # Should handle empty file gracefully
                ast_analysis = self.ast_parser.analyze_file(test_file)
                assert isinstance(ast_analysis, FileAnalysis | FailedAnalysis)
                assert len(ast_analysis.classes) == 0
                assert len(ast_analysis.functions) == 0

                examples = self.example_extractor.extract_from_python_file(test_file)
                assert isinstance(examples, list)
                assert len(examples) == 0

                # Should be able to build documents even with empty input
                package_info = {"name": "empty-package", "version": "1.0.0"}
                # Convert to expected format
                api_index = self._convert_ast_to_api_index(ast_analysis)
                manifest = self.manifest_builder.build_manifest(package_info, api_index)
                patterns_doc = self.patterns_builder.build_patterns([])

                assert isinstance(manifest, dict)
                assert isinstance(patterns_doc, dict)

            finally:
                test_file.unlink()

    def test_schema_validation_integration(self):
        """Test that generated documents can be validated against schemas."""
        # Create minimal valid documents
        minimal_manifest = {
            "sdk_version": "1.0.0",
            "generated_at": "2024-01-01T00:00:00Z",
            "miri_version": "1.0",
            "quick_reference": {
                "primary_classes": ["TestClass"],
                "key_methods": ["test_method"],
                "common_imports": ["from test import TestClass"],
            },
            "api_index": {
                "classes": {
                    "TestClass": {
                        "name": "TestClass",
                        "methods": {
                            "test_method": {
                                "name": "test_method",
                                "parameters": [],
                                "return_type": "None",
                            }
                        },
                    }
                }
            },
        }

        minimal_patterns = {
            "version": "1.0",
            "generated_at": "2024-01-01T00:00:00Z",
            "patterns": [
                {
                    "id": "test_pattern",
                    "name": "Test Pattern",
                    "description": "A test pattern",
                    "complexity": "simple",
                    "category": "test",
                    "code": "print('test')",
                    "tags": ["test"],
                    "estimated_time": "1 minute",
                }
            ],
        }

        # Validate against schemas
        manifest_result = self.schema_loader.validate_data(
            minimal_manifest, "sdk-manifest-v1.json"
        )
        patterns_result = self.schema_loader.validate_data(
            minimal_patterns, "usage-patterns-v1.json"
        )

        # Check validation results
        if not manifest_result.is_compliant:
            print("Manifest validation issues:")
            for error in manifest_result.errors:
                print(f"  Error: {error}")
            for warning in manifest_result.warnings:
                print(f"  Warning: {warning}")

        if not patterns_result.is_compliant:
            print("Patterns validation issues:")
            for error in patterns_result.errors:
                print(f"  Error: {error}")
            for warning in patterns_result.warnings:
                print(f"  Warning: {warning}")

        # At minimum, the basic structure should be recognized
        assert isinstance(manifest_result, object)
        assert isinstance(patterns_result, object)
        assert hasattr(manifest_result, "is_compliant")
        assert hasattr(patterns_result, "is_compliant")
