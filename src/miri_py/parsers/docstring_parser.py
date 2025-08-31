"""
Comprehensive docstring parser for MIRI Standard

Parses and extracts structured information from Python docstrings in multiple formats:
- Google style docstrings
- NumPy/SciPy style docstrings
- Sphinx style docstrings
- Epytext style docstrings

Provides detailed extraction of parameters, returns, raises, examples, and code blocks.
"""

import ast
import re
from enum import Enum
from typing import Any, Dict, List, Optional, Set, Tuple, Union

from ..core.types import CodeSection, ExampleMetadata, JSONDict


class DocstringFormat(Enum):
    """Supported docstring formats."""

    GOOGLE = "google"
    NUMPY = "numpy"
    SPHINX = "sphinx"
    EPYTEXT = "epytext"
    AUTO = "auto"  # Auto-detect format


class DocstringSection(Enum):
    """Docstring section types."""

    SUMMARY = "summary"
    DESCRIPTION = "description"
    PARAMETERS = "parameters"
    RETURNS = "returns"
    YIELDS = "yields"
    RAISES = "raises"
    EXAMPLES = "examples"
    NOTES = "notes"
    REFERENCES = "references"
    SEE_ALSO = "see_also"
    ATTRIBUTES = "attributes"
    METHODS = "methods"


class ParameterInfo:
    """Information about a function parameter."""

    def __init__(
        self,
        name: str,
        type_hint: Optional[str] = None,
        description: str = "",
        optional: bool = False,
        default_value: Optional[str] = None,
    ) -> None:
        self.name = name
        self.type_hint = type_hint
        self.description = description
        self.optional = optional
        self.default_value = default_value

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary representation."""
        return {
            "name": self.name,
            "type": self.type_hint,
            "description": self.description,
            "optional": self.optional,
            "default": self.default_value,
        }


class ReturnInfo:
    """Information about function return value."""

    def __init__(
        self,
        type_hint: Optional[str] = None,
        description: str = "",
        name: Optional[str] = None,
    ) -> None:
        self.type_hint = type_hint
        self.description = description
        self.name = name  # For named returns in some formats

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary representation."""
        return {
            "type": self.type_hint,
            "description": self.description,
            "name": self.name,
        }


class ExceptionInfo:
    """Information about exceptions that can be raised."""

    def __init__(self, exception_type: str, description: str = "") -> None:
        self.exception_type = exception_type
        self.description = description

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary representation."""
        return {"exception": self.exception_type, "description": self.description}


class DocstringParser:
    """Comprehensive docstring parser supporting multiple formats.

    Supports parsing of:
    - Google style docstrings
    - NumPy/SciPy style docstrings
    - Sphinx style docstrings
    - Epytext style docstrings

    Provides detailed extraction of parameters, returns, raises, examples, and code blocks.
    """

    def __init__(
        self, format_preference: DocstringFormat = DocstringFormat.AUTO
    ) -> None:
        """Initialize docstring parser.

        Args:
            format_preference: Preferred docstring format for parsing
        """
        self.format_preference = format_preference
        self._setup_patterns()

    def _setup_patterns(self) -> None:
        """Set up regex patterns for different docstring formats."""
        # Google style patterns
        self.google_section_pattern = re.compile(r"^(\s*)(\w+):\s*$", re.MULTILINE)

        # NumPy style patterns
        self.numpy_section_pattern = re.compile(
            r"^(\s*)(\w+)\s*\n\s*-+\s*$", re.MULTILINE
        )

        # Sphinx style patterns
        self.sphinx_param_pattern = re.compile(
            r":param\s+(\w+)\s+(\w+):\s*(.+)", re.MULTILINE
        )
        self.sphinx_type_pattern = re.compile(r":type\s+(\w+):\s*(.+)", re.MULTILINE)
        self.sphinx_return_pattern = re.compile(r":returns?:\s*(.+)", re.MULTILINE)
        self.sphinx_rtype_pattern = re.compile(r":rtype:\s*(.+)", re.MULTILINE)
        self.sphinx_raises_pattern = re.compile(
            r":raises\s+(\w+):\s*(.+)", re.MULTILINE
        )

        # Code block patterns
        self.code_block_pattern = re.compile(r"```(\w+)?\n(.*?)```", re.DOTALL)
        self.doctest_pattern = re.compile(r">>>\s+(.+?)(?=\n(?!\s*\.{3})|$)", re.DOTALL)

    def parse_docstring(
        self, docstring: str, format_hint: Optional[DocstringFormat] = None
    ) -> Dict[str, Any]:
        """Parse a docstring and extract comprehensive structured information.

        Args:
            docstring: Raw docstring text
            format_hint: Optional format hint to override auto-detection

        Returns:
            Comprehensive parsed docstring information including:
            - summary: Brief one-line description
            - description: Detailed description
            - parameters: List of parameter information
            - returns: Return value information
            - yields: Yield information for generators
            - raises: Exception information
            - examples: Code examples and doctests
            - notes: Additional notes
            - references: References and citations
            - see_also: Related functions/classes
            - format: Detected docstring format
            - code_blocks: Extracted code blocks
            - validation: Validation results for examples
        """
        if not docstring or not docstring.strip():
            return self._empty_result()

        # Clean and normalize docstring
        cleaned_docstring = self._clean_docstring(docstring)

        # Detect format
        detected_format = format_hint or self._detect_format(cleaned_docstring)

        # Parse based on detected format
        if detected_format == DocstringFormat.GOOGLE:
            result = self._parse_google_style(cleaned_docstring)
        elif detected_format == DocstringFormat.NUMPY:
            result = self._parse_numpy_style(cleaned_docstring)
        elif detected_format == DocstringFormat.SPHINX:
            result = self._parse_sphinx_style(cleaned_docstring)
        elif detected_format == DocstringFormat.EPYTEXT:
            result = self._parse_epytext_style(cleaned_docstring)
        else:
            # Fallback to basic parsing
            result = self._parse_basic_style(cleaned_docstring)

        # Add metadata
        result["format"] = detected_format.value
        result["raw_docstring"] = docstring

        # Extract and validate code examples
        result["code_blocks"] = self._extract_code_blocks(cleaned_docstring)
        result["doctests"] = self._extract_doctests(cleaned_docstring)
        result["validation"] = self._validate_examples(
            result["code_blocks"], result["doctests"]
        )

        return result

    def _empty_result(self) -> Dict[str, Any]:
        """Return empty parsing result."""
        return {
            "summary": "",
            "description": "",
            "parameters": [],
            "returns": None,
            "yields": None,
            "raises": [],
            "examples": [],
            "notes": "",
            "references": [],
            "see_also": [],
            "format": "none",
            "code_blocks": [],
            "doctests": [],
            "validation": {"valid": True, "errors": []},
        }

    def _clean_docstring(self, docstring: str) -> str:
        """Clean and normalize docstring text."""
        # Remove common indentation
        lines = docstring.expandtabs().splitlines()
        if not lines:
            return ""

        # Find minimum indentation (excluding first line and empty lines)
        indents = []
        for line in lines[1:]:
            stripped = line.lstrip()
            if stripped:
                indents.append(len(line) - len(stripped))

        if indents:
            min_indent = min(indents)
            # Remove common indentation
            lines = [lines[0]] + [
                line[min_indent:] if len(line) >= min_indent else line
                for line in lines[1:]
            ]

        return "\n".join(lines).strip()

    def _detect_format(self, docstring: str) -> DocstringFormat:
        """Auto-detect docstring format based on patterns."""
        # Check for Sphinx style (most specific patterns first)
        if (
            re.search(r":param\s+\w+:", docstring)
            or re.search(r":returns?:", docstring)
            or re.search(r":raises\s+\w+:", docstring)
        ):
            return DocstringFormat.SPHINX

        # Check for NumPy style (section headers with underlines)
        if re.search(r"\w+\s*\n\s*-{3,}", docstring):
            return DocstringFormat.NUMPY

        # Check for Google style (section headers with colons)
        google_sections = [
            "Args:",
            "Arguments:",
            "Parameters:",
            "Returns:",
            "Return:",
            "Yields:",
            "Yield:",
            "Raises:",
            "Note:",
            "Notes:",
            "Example:",
            "Examples:",
        ]
        for section in google_sections:
            if section in docstring:
                return DocstringFormat.GOOGLE

        # Check for Epytext style
        if re.search(r"@\w+:", docstring):
            return DocstringFormat.EPYTEXT

        # Default to Google style for structured content, basic otherwise
        if ":" in docstring and any(
            word in docstring.lower() for word in ["args", "returns", "raises"]
        ):
            return DocstringFormat.GOOGLE

        return DocstringFormat.GOOGLE  # Default fallback

    def _parse_google_style(self, docstring: str) -> Dict[str, Any]:
        """Parse Google style docstring."""
        result = self._empty_result()

        lines = docstring.split("\n")
        if not lines:
            return result

        # Extract summary (first non-empty line)
        summary_lines = []
        desc_start = 0

        for i, line in enumerate(lines):
            if line.strip():
                summary_lines.append(line.strip())
                if line.strip().endswith(".") or i == len(lines) - 1:
                    desc_start = i + 1
                    break
            elif summary_lines:
                desc_start = i
                break

        result["summary"] = " ".join(summary_lines)

        # Parse sections
        sections = self._parse_google_sections(lines[desc_start:])

        # Extract description (content before first section)
        if "description" in sections:
            result["description"] = sections["description"]

        # Parse parameters
        if "args" in sections or "arguments" in sections or "parameters" in sections:
            params_text = (
                sections.get("args")
                or sections.get("arguments")
                or sections.get("parameters", "")
            )
            result["parameters"] = self._parse_google_parameters(params_text)

        # Parse returns
        if "returns" in sections or "return" in sections:
            returns_text = sections.get("returns") or sections.get("return", "")
            result["returns"] = self._parse_google_returns(returns_text)

        # Parse yields
        if "yields" in sections or "yield" in sections:
            yields_text = sections.get("yields") or sections.get("yield", "")
            result["yields"] = self._parse_google_returns(yields_text)

        # Parse raises
        if "raises" in sections:
            result["raises"] = self._parse_google_raises(sections["raises"])

        # Parse examples
        if "examples" in sections or "example" in sections:
            examples_text = sections.get("examples") or sections.get("example", "")
            result["examples"] = self._parse_examples_section(examples_text)

        # Parse notes
        if "note" in sections or "notes" in sections:
            result["notes"] = sections.get("note") or sections.get("notes", "")

        return result

    def _parse_google_sections(self, lines: List[str]) -> Dict[str, str]:
        """Parse Google style sections from docstring lines."""
        sections = {}
        current_section = "description"
        current_content = []

        section_headers = {
            "args:",
            "arguments:",
            "parameters:",
            "param:",
            "params:",
            "returns:",
            "return:",
            "yields:",
            "yield:",
            "raises:",
            "raise:",
            "note:",
            "notes:",
            "example:",
            "examples:",
            "see also:",
            "references:",
        }

        for line in lines:
            line_lower = line.strip().lower()

            # Check if this line is a section header
            if line_lower in section_headers and line.strip().endswith(":"):
                # Save previous section
                if current_content:
                    sections[current_section] = "\n".join(current_content).strip()

                # Start new section
                current_section = line_lower.rstrip(":")
                current_content = []
            else:
                current_content.append(line)

        # Save final section
        if current_content:
            sections[current_section] = "\n".join(current_content).strip()

        return sections

    def _parse_google_parameters(self, params_text: str) -> List[Dict[str, Any]]:
        """Parse Google style parameters section."""
        parameters = []

        # Pattern: param_name (type): description
        # Also supports: param_name: description
        param_lines = []
        current_param = []

        for line in params_text.split("\n"):
            stripped = line.strip()
            if stripped:
                # Check if this starts a new parameter (starts with word followed by colon or parentheses)
                if (re.match(r"^\s*\w+\s*[\(:)]", line) and ":" in line) or (
                    not line.startswith("    ")
                    and ":" in line
                    and re.match(r"^\s*\w+\s*:", line)
                ):
                    if current_param:
                        param_lines.append("\n".join(current_param))
                    current_param = [line]
                else:
                    current_param.append(line)
            elif current_param:
                current_param.append(line)

        if current_param:
            param_lines.append("\n".join(current_param))

        for param_text in param_lines:
            param_info = self._parse_single_parameter(param_text.strip())
            if param_info:
                parameters.append(param_info.to_dict())

        return parameters

    def _parse_single_parameter(self, param_text: str) -> Optional[ParameterInfo]:
        """Parse a single parameter from text."""
        if not param_text or ":" not in param_text:
            return None

        # Try pattern: name (type): description
        match = re.match(r"(\w+)\s*\(([^)]+)\):\s*(.*)", param_text, re.DOTALL)
        if match:
            name, type_hint, description = match.groups()
            return ParameterInfo(
                name=name.strip(),
                type_hint=type_hint.strip(),
                description=description.strip(),
                optional="optional" in type_hint.lower()
                or "default" in description.lower(),
            )

        # Try pattern: name: description
        match = re.match(r"(\w+):\s*(.*)", param_text, re.DOTALL)
        if match:
            name, description = match.groups()
            return ParameterInfo(name=name.strip(), description=description.strip())

        return None

    def _parse_google_returns(self, returns_text: str) -> Optional[Dict[str, Any]]:
        """Parse Google style returns section."""
        if not returns_text.strip():
            return None

        # Try pattern: type: description
        match = re.match(r"([^:]+):\s*(.*)", returns_text.strip(), re.DOTALL)
        if match:
            type_hint, description = match.groups()
            return ReturnInfo(
                type_hint=type_hint.strip(), description=description.strip()
            ).to_dict()

        # Just description
        return ReturnInfo(description=returns_text.strip()).to_dict()

    def _parse_google_raises(self, raises_text: str) -> List[Dict[str, Any]]:
        """Parse Google style raises section."""
        exceptions = []

        for line in raises_text.split("\n"):
            line = line.strip()
            if not line:
                continue

            # Pattern: ExceptionType: description
            if ":" in line:
                parts = line.split(":", 1)
                exceptions.append(
                    ExceptionInfo(
                        exception_type=parts[0].strip(), description=parts[1].strip()
                    ).to_dict()
                )
            else:
                exceptions.append(ExceptionInfo(exception_type=line.strip()).to_dict())

        return exceptions

    def _parse_numpy_style(self, docstring: str) -> Dict[str, Any]:
        """Parse NumPy style docstring (simplified implementation)."""
        # For now, fall back to Google style parsing with some adaptations
        # Full NumPy parsing would require more complex section detection
        return self._parse_google_style(docstring)

    def _parse_sphinx_style(self, docstring: str) -> Dict[str, Any]:
        """Parse Sphinx style docstring."""
        result = self._empty_result()

        # Extract summary and description
        lines = docstring.split("\n")
        summary_lines = []
        desc_lines = []

        in_description = True
        for line in lines:
            if line.strip() and not line.startswith(":"):
                if in_description:
                    if not summary_lines:
                        summary_lines.append(line.strip())
                    else:
                        desc_lines.append(line.strip())
            elif line.startswith(":"):
                in_description = False
                break
            else:
                desc_lines.append(line)

        result["summary"] = " ".join(summary_lines)
        result["description"] = "\n".join(desc_lines).strip()

        # Parse Sphinx directives
        result["parameters"] = self._parse_sphinx_parameters(docstring)
        result["returns"] = self._parse_sphinx_returns(docstring)
        result["raises"] = self._parse_sphinx_raises(docstring)

        return result

    def _parse_sphinx_parameters(self, docstring: str) -> List[Dict[str, Any]]:
        """Parse Sphinx :param: directives."""
        parameters = []

        # Find all :param: directives
        param_matches = self.sphinx_param_pattern.findall(docstring)
        type_matches = {
            match[0]: match[1] for match in self.sphinx_type_pattern.findall(docstring)
        }

        for param_type, param_name, description in param_matches:
            type_hint = type_matches.get(param_name, param_type)
            parameters.append(
                ParameterInfo(
                    name=param_name,
                    type_hint=type_hint,
                    description=description.strip(),
                ).to_dict()
            )

        return parameters

    def _parse_sphinx_returns(self, docstring: str) -> Optional[Dict[str, Any]]:
        """Parse Sphinx :returns: directive."""
        return_match = self.sphinx_return_pattern.search(docstring)
        rtype_match = self.sphinx_rtype_pattern.search(docstring)

        if return_match:
            return ReturnInfo(
                type_hint=rtype_match.group(1) if rtype_match else None,
                description=return_match.group(1).strip(),
            ).to_dict()

        return None

    def _parse_sphinx_raises(self, docstring: str) -> List[Dict[str, Any]]:
        """Parse Sphinx :raises: directives."""
        exceptions = []

        raises_matches = self.sphinx_raises_pattern.findall(docstring)
        for exception_type, description in raises_matches:
            exceptions.append(
                ExceptionInfo(
                    exception_type=exception_type, description=description.strip()
                ).to_dict()
            )

        return exceptions

    def _parse_epytext_style(self, docstring: str) -> Dict[str, Any]:
        """Parse Epytext style docstring (simplified implementation)."""
        # For now, fall back to basic parsing
        return self._parse_basic_style(docstring)

    def _parse_basic_style(self, docstring: str) -> Dict[str, Any]:
        """Parse basic/unstructured docstring."""
        result = self._empty_result()

        lines = docstring.split("\n")
        if lines:
            result["summary"] = lines[0].strip()
            if len(lines) > 1:
                result["description"] = "\n".join(lines[1:]).strip()

        return result

    def _parse_examples_section(self, examples_text: str) -> List[Dict[str, Any]]:
        """Parse examples section and extract code examples."""
        examples = []

        # Split by common example separators
        example_blocks = re.split(r"\n\s*(?:Example|>>>|\.\.\. )", examples_text)

        for i, block in enumerate(example_blocks):
            if block.strip():
                examples.append(
                    {
                        "title": f"Example {i+1}",
                        "code": block.strip(),
                        "language": "python",
                        "executable": ">>>" in block,
                    }
                )

        return examples

    def _extract_code_blocks(self, docstring: str) -> List[Dict[str, Any]]:
        """Extract code blocks from docstring."""
        code_blocks = []

        # Find markdown-style code blocks
        for match in self.code_block_pattern.finditer(docstring):
            language = match.group(1) or "python"
            code = match.group(2).strip()

            code_blocks.append(
                {
                    "language": language,
                    "code": code,
                    "type": "code_block",
                    "executable": language.lower() == "python",
                }
            )

        return code_blocks

    def _extract_doctests(self, docstring: str) -> List[Dict[str, Any]]:
        """Extract doctest examples from docstring."""
        doctests = []

        # Find doctest patterns (>>> ...)
        lines = docstring.split("\n")
        current_test = []
        in_test = False

        for line in lines:
            stripped = line.strip()
            if stripped.startswith(">>>"):
                if current_test and not in_test:
                    # Save previous test
                    doctests.append(
                        {
                            "code": "\n".join(current_test),
                            "type": "doctest",
                            "executable": True,
                        }
                    )
                    current_test = []

                current_test.append(line)
                in_test = True
            elif stripped.startswith("...") and in_test:
                current_test.append(line)
            elif in_test and stripped and not stripped.startswith(">>>"):
                # This might be expected output
                current_test.append(line)
                in_test = False
            elif not stripped and in_test:
                current_test.append(line)
            else:
                if current_test and in_test:
                    doctests.append(
                        {
                            "code": "\n".join(current_test),
                            "type": "doctest",
                            "executable": True,
                        }
                    )
                    current_test = []
                in_test = False

        # Handle final test
        if current_test:
            doctests.append(
                {"code": "\n".join(current_test), "type": "doctest", "executable": True}
            )

        return doctests

    def _validate_examples(
        self, code_blocks: List[Dict[str, Any]], doctests: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Validate code examples for syntax correctness."""
        validation = {"valid": True, "errors": []}

        # Validate code blocks
        for i, block in enumerate(code_blocks):
            if block.get("executable") and block.get("language") == "python":
                try:
                    ast.parse(block["code"])
                except SyntaxError as e:
                    validation["valid"] = False
                    validation["errors"].append(f"Code block {i+1}: {e}")

        # Validate doctests (simplified - just check if they parse)
        for i, test in enumerate(doctests):
            if test.get("executable"):
                try:
                    # Extract just the Python code (lines starting with >>> or ...)
                    code_lines = []
                    for line in test["code"].split("\n"):
                        if line.strip().startswith(">>>"):
                            code_lines.append(line.strip()[4:])  # Remove '>>> '
                        elif line.strip().startswith("..."):
                            code_lines.append(line.strip()[4:])  # Remove '... '

                    if code_lines:
                        ast.parse("\n".join(code_lines))
                except SyntaxError as e:
                    validation["valid"] = False
                    validation["errors"].append(f"Doctest {i+1}: {e}")

        return validation

    def extract_metadata(self, docstring: str) -> ExampleMetadata:
        """Extract metadata for MIRI Standard from docstring.

        Args:
            docstring: Raw docstring text

        Returns:
            ExampleMetadata object with extracted information
        """
        parsed = self.parse_docstring(docstring)

        return ExampleMetadata(
            title=parsed["summary"] or "Untitled",
            description=parsed["description"] or "",
            code_sections=[
                CodeSection(
                    code=block["code"],
                    language=block.get("language", "python"),
                    title=block.get("title", f"Code Block"),
                    executable=block.get("executable", False),
                )
                for block in parsed["code_blocks"] + parsed["doctests"]
            ],
            complexity="simple" if len(parsed["parameters"]) <= 3 else "moderate",
            tags=[],
            use_case="documentation",
        )
