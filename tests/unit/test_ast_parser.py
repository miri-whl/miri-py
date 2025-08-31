"""
Unit tests for ASTParser class.
"""

import ast
import tempfile
from pathlib import Path
from unittest.mock import patch, mock_open

import pytest

from miri_py.parsers.ast_parser import MiriASTParser


class TestMiriASTParser:
    """Test cases for MiriASTParser."""

    def setup_method(self):
        """Set up test fixtures."""
        self.parser = MiriASTParser()

    def test_ast_parser_initialization(self):
        """Test AST parser initialization."""
        assert self.parser is not None

    def test_analyze_file_simple_class(self):
        """Test analyzing a file with a simple class."""
        python_code = '''
class TestClass:
    """A test class."""
    
    def __init__(self):
        """Initialize the class."""
        pass
    
    def test_method(self, param: str) -> str:
        """A test method."""
        return param
'''
        
        with patch("builtins.open", mock_open(read_data=python_code)):
            with patch("pathlib.Path.read_text", return_value=python_code):
                result = self.parser.analyze_file(Path("test.py"))
        
        assert "classes" in result
        assert "TestClass" in result["classes"]
        
        test_class = result["classes"]["TestClass"]
        assert test_class["name"] == "TestClass"
        assert test_class["docstring"] == "A test class."
        assert "methods" in test_class
        assert "__init__" in test_class["methods"]
        assert "test_method" in test_class["methods"]

    def test_analyze_file_simple_function(self):
        """Test analyzing a file with a simple function."""
        python_code = '''
def test_function(param: int) -> str:
    """A test function."""
    return str(param)

def another_function():
    """Another function without type hints."""
    pass
'''
        
        with patch("pathlib.Path.read_text", return_value=python_code):
            result = self.parser.analyze_file(Path("test.py"))
        
        assert "functions" in result
        assert "test_function" in result["functions"]
        assert "another_function" in result["functions"]
        
        test_func = result["functions"]["test_function"]
        assert test_func["name"] == "test_function"
        assert test_func["docstring"] == "A test function."

    def test_analyze_file_with_imports(self):
        """Test analyzing a file with various import statements."""
        python_code = '''
import os
import sys
from pathlib import Path
from typing import Dict, List

def test_function():
    pass
'''
        
        with patch("pathlib.Path.read_text", return_value=python_code):
            result = self.parser.analyze_file(Path("test.py"))
        
        assert "imports" in result
        imports = result["imports"]
        
        # Check for regular imports
        assert any(imp["module"] == "os" for imp in imports)
        assert any(imp["module"] == "sys" for imp in imports)
        
        # Check for from imports
        assert any(imp["module"] == "pathlib" and "Path" in imp["names"] for imp in imports)
        assert any(imp["module"] == "typing" and "Dict" in imp["names"] for imp in imports)

    def test_analyze_file_file_not_found(self):
        """Test analyzing a non-existent file."""
        with patch("pathlib.Path.read_text", side_effect=FileNotFoundError("File not found")):
            result = self.parser.analyze_file(Path("nonexistent.py"))
        
        assert result == {}

    def test_analyze_file_syntax_error(self):
        """Test analyzing a file with syntax errors."""
        invalid_python_code = '''
def invalid_function(
    # Missing closing parenthesis and colon
'''
        
        with patch("pathlib.Path.read_text", return_value=invalid_python_code):
            result = self.parser.analyze_file(Path("invalid.py"))
        
        assert result == {}

    def test_extract_class_info_with_inheritance(self):
        """Test extracting class information with inheritance."""
        python_code = '''
class BaseClass:
    """Base class."""
    pass

class DerivedClass(BaseClass):
    """Derived class."""
    
    def method_one(self):
        """First method."""
        pass
    
    def method_two(self, param: int) -> str:
        """Second method with type hints."""
        return str(param)
'''
        
        tree = ast.parse(python_code)
        analysis = {"classes": {}, "functions": {}, "imports": []}
        
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                class_info = self.parser._extract_class_info(node)
                analysis["classes"][node.name] = class_info
        
        assert "DerivedClass" in analysis["classes"]
        derived_class = analysis["classes"]["DerivedClass"]
        
        assert derived_class["name"] == "DerivedClass"
        assert derived_class["docstring"] == "Derived class."
        assert len(derived_class["methods"]) == 2
        assert "method_one" in derived_class["methods"]
        assert "method_two" in derived_class["methods"]

    def test_extract_function_info_with_decorators(self):
        """Test extracting function information with decorators."""
        python_code = '''
@property
def decorated_function(self) -> str:
    """A decorated function."""
    return "test"

@staticmethod
@classmethod
def multi_decorated(cls):
    """Function with multiple decorators."""
    pass
'''
        
        tree = ast.parse(python_code)
        analysis = {"classes": {}, "functions": {}, "imports": []}
        
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef):
                func_info = self.parser._extract_function_info(node)
                analysis["functions"][node.name] = func_info
        
        assert "decorated_function" in analysis["functions"]
        decorated_func = analysis["functions"]["decorated_function"]
        
        assert decorated_func["name"] == "decorated_function"
        assert decorated_func["docstring"] == "A decorated function."

    def test_extract_parameters_complex(self):
        """Test extracting parameters from complex function signatures."""
        python_code = '''
def complex_function(
    pos_arg: str,
    default_arg: int = 10,
    *args: tuple,
    keyword_arg: bool = True,
    **kwargs: dict
) -> dict:
    """Function with complex parameters."""
    return {}
'''
        
        tree = ast.parse(python_code)
        func_node = tree.body[0]  # Get the function node
        
        parameters = self.parser._extract_parameters(func_node.args)
        
        # Should extract parameter names and types
        param_names = [p["name"] for p in parameters]
        assert "pos_arg" in param_names
        assert "default_arg" in param_names
        assert "args" in param_names
        assert "keyword_arg" in param_names
        assert "kwargs" in param_names

    def test_extract_return_type(self):
        """Test extracting return type annotations."""
        python_code = '''
def typed_function() -> str:
    return "test"

def untyped_function():
    return 42
'''
        
        tree = ast.parse(python_code)
        
        # Test typed function
        typed_func = tree.body[0]
        return_type = self.parser._extract_return_type(typed_func)
        assert return_type == "str"
        
        # Test untyped function
        untyped_func = tree.body[1]
        return_type = self.parser._extract_return_type(untyped_func)
        assert return_type == "Any"

    def test_get_node_name_various_types(self):
        """Test getting node names for various AST node types."""
        # Test Name node
        name_node = ast.Name(id="test_name", ctx=ast.Load())
        assert self.parser._get_node_name(name_node) == "test_name"
        
        # Test Constant node
        const_node = ast.Constant(value="constant_value")
        assert self.parser._get_node_name(const_node) == "constant_value"
        
        # Test Attribute node
        attr_node = ast.Attribute(
            value=ast.Name(id="module", ctx=ast.Load()),
            attr="attribute",
            ctx=ast.Load()
        )
        assert self.parser._get_node_name(attr_node) == "module.attribute"

    def test_analyze_empty_file(self):
        """Test analyzing an empty Python file."""
        empty_code = ""
        
        with patch("pathlib.Path.read_text", return_value=empty_code):
            result = self.parser.analyze_file(Path("empty.py"))
        
        assert "classes" in result
        assert "functions" in result
        assert "imports" in result
        assert len(result["classes"]) == 0
        assert len(result["functions"]) == 0
        assert len(result["imports"]) == 0

    def test_analyze_file_with_nested_classes(self):
        """Test analyzing a file with nested classes."""
        python_code = '''
class OuterClass:
    """Outer class."""
    
    class InnerClass:
        """Inner class."""
        
        def inner_method(self):
            """Inner method."""
            pass
    
    def outer_method(self):
        """Outer method."""
        pass
'''
        
        with patch("pathlib.Path.read_text", return_value=python_code):
            result = self.parser.analyze_file(Path("nested.py"))
        
        assert "OuterClass" in result["classes"]
        outer_class = result["classes"]["OuterClass"]
        
        # Should have the outer method
        assert "outer_method" in outer_class["methods"]
        
        # Inner class should also be captured
        assert "InnerClass" in result["classes"]
