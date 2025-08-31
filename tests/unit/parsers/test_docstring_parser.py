"""
Unit tests for DocstringParser class.
"""

import pytest

from miri_py.parsers.docstring_parser import DocstringParser


class TestDocstringParser:
    """Test cases for DocstringParser."""

    def setup_method(self):
        """Set up test fixtures."""
        self.parser = DocstringParser()

    def test_docstring_parser_initialization(self):
        """Test docstring parser initialization."""
        assert self.parser is not None

    def test_parse_empty_docstring(self):
        """Test parsing empty docstring."""
        result = self.parser.parse_docstring("")
        # New parser returns structured result even for empty docstring
        assert result["summary"] == ""
        assert result["description"] == ""
        assert result["parameters"] == []

        # Test None input
        result_none = self.parser.parse_docstring(None)
        assert result_none["summary"] == ""

    def test_parse_simple_docstring(self):
        """Test parsing a simple docstring."""
        docstring = "Simple function description."

        result = self.parser.parse_docstring(docstring)

        assert result["summary"] == "Simple function description."
        assert result["description"] == ""

    def test_parse_docstring_with_description(self):
        """Test parsing docstring with summary and description."""
        docstring = """
        Simple function description.

        This is a longer description that explains
        what the function does in more detail.
        """

        result = self.parser.parse_docstring(docstring)

        assert result["summary"] == "Simple function description."
        assert "longer description" in result["description"]

    def test_parse_docstring_with_args(self):
        """Test parsing docstring with Args section."""
        docstring = """
        Function with arguments.

        Args:
            param1: First parameter
            param2: Second parameter
        """

        result = self.parser.parse_docstring(docstring)

        assert result["summary"] == "Function with arguments."
        # Parameters should be parsed as a list
        assert isinstance(result["parameters"], list)
        assert len(result["parameters"]) == 2

    def test_parse_docstring_with_returns(self):
        """Test parsing docstring with Returns section."""
        docstring = """
        Function with return value.

        Returns:
            str: The return value description
        """

        result = self.parser.parse_docstring(docstring)

        assert result["summary"] == "Function with return value."
        # New parser returns structured return info
        assert result["returns"]["description"] == "The return value description"
        assert result["returns"]["type"] == "str"

    def test_parse_docstring_with_raises(self):
        """Test parsing docstring with Raises section."""
        docstring = """
        Function that raises exceptions.

        Raises:
            ValueError: If input is invalid
            TypeError: If wrong type provided
        """

        result = self.parser.parse_docstring(docstring)

        assert result["summary"] == "Function that raises exceptions."
        # Raises should be parsed as a list
        assert isinstance(result["raises"], list)
        assert len(result["raises"]) == 2

    def test_parse_docstring_with_examples(self):
        """Test parsing docstring with Examples section."""
        docstring = """
        Function with examples.

        Examples:
            >>> result = function()
            >>> print(result)
            'output'
        """

        result = self.parser.parse_docstring(docstring)

        assert result["summary"] == "Function with examples."
        # New parser returns structured examples
        assert len(result["examples"]) > 0
        # Check if any example contains doctest syntax
        has_doctest = any(">>>" in ex["code"] for ex in result["examples"])
        assert has_doctest

    def test_parse_docstring_with_notes(self):
        """Test parsing docstring with Notes section."""
        docstring = """
        Function with notes.

        Notes:
            This function is thread-safe.
            Use with caution in production.
        """

        result = self.parser.parse_docstring(docstring)

        assert result["summary"] == "Function with notes."
        assert "thread-safe" in result["notes"]

    def test_parse_complex_docstring(self):
        """Test parsing a complex docstring with all sections."""
        docstring = """
        Complex function with all sections.

        This function demonstrates all possible docstring sections
        that can be parsed by the DocstringParser.

        Args:
            param1 (str): First parameter with type
            param2 (int): Second parameter

        Returns:
            dict: Dictionary with results

        Raises:
            ValueError: If param1 is empty
            TypeError: If param2 is not int

        Examples:
            Basic usage:
            >>> result = complex_function("test", 42)
            >>> print(result)
            {'success': True}

        Notes:
            This function is for demonstration purposes.
        """

        result = self.parser.parse_docstring(docstring)

        assert result["summary"] == "Complex function with all sections."
        assert "demonstrates all possible" in result["description"]
        assert isinstance(result["parameters"], list)
        assert len(result["parameters"]) == 2
        # New parser returns structured return info
        assert result["returns"]["description"] == "Dictionary with results"
        assert result["returns"]["type"] == "dict"
        assert isinstance(result["raises"], list)
        assert len(result["raises"]) == 2
        # Check if examples contain the expected content
        has_basic_usage = any("Basic usage:" in ex["code"] for ex in result["examples"])
        assert has_basic_usage
        assert "demonstration purposes" in result["notes"]

    def test_parse_docstring_malformed_sections(self):
        """Test parsing docstring with malformed sections."""
        docstring = """
        Function with malformed sections.

        Args:
            param1 - Missing colon (should still work)
            param2: Proper parameter

        Returns:
        Missing description but should work
        """

        result = self.parser.parse_docstring(docstring)

        assert result["summary"] == "Function with malformed sections."
        # Should still parse what it can
        assert isinstance(result["parameters"], list)
        # New parser returns structured return info
        assert result["returns"]["description"] == "Missing description but should work"

    def test_parse_docstring_with_indentation(self):
        """Test parsing docstring with various indentation levels."""
        docstring = """
            Indented function description.

            This description has various indentation levels.

            Args:
                param1: Parameter with indentation
                    Additional details about param1
                param2: Another parameter

            Returns:
                The return value with indentation
        """

        result = self.parser.parse_docstring(docstring)

        assert result["summary"] == "Indented function description."
        assert "various indentation" in result["description"]
        assert isinstance(result["parameters"], list)

    def test_parse_docstring_google_style(self):
        """Test parsing Google-style docstring."""
        docstring = """
        Google style docstring.

        Args:
            name: The name parameter
            age: The age parameter

        Returns:
            A formatted string
        """

        result = self.parser.parse_docstring(docstring)

        assert result["summary"] == "Google style docstring."
        assert isinstance(result["parameters"], list)
        assert len(result["parameters"]) == 2

    def test_parse_docstring_with_unicode(self):
        """Test parsing docstring with Unicode characters."""
        docstring = """
        Function with Unicode: αβγ, 中文, 🚀

        Args:
            param: Parameter with émojis 🎉

        Returns:
            str: Unicode string ✨
        """

        result = self.parser.parse_docstring(docstring)

        assert "αβγ" in result["summary"]
        assert "🚀" in result["summary"]
        assert isinstance(result["parameters"], list)
        # New parser returns structured return info
        assert "✨" in result["returns"]["description"]

    def test_parse_docstring_multiline_sections(self):
        """Test parsing docstring with multiline section content."""
        docstring = """
        Function with multiline sections.

        Args:
            config: Configuration dictionary containing:
                - host: Server hostname
                - port: Server port number
                - timeout: Connection timeout
            data: Input data that will be processed
                according to configuration

        Returns:
            A complex return value that spans
            multiple lines and contains detailed
            information about the result.
        """

        result = self.parser.parse_docstring(docstring)

        assert result["summary"] == "Function with multiline sections."
        assert isinstance(result["parameters"], list)
        # New parser correctly identifies 2 main parameters (config and data)
        assert len(result["parameters"]) == 2
        # New parser returns structured return info
        assert "multiple lines" in result["returns"]["description"]
