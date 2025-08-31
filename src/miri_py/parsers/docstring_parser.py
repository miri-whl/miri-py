"""
Docstring parser for MIRI Standard

Parses and extracts structured information from Python docstrings.
"""

import re
from typing import Any, Dict, List, Optional


class DocstringParser:
    """Parse and extract information from Python docstrings."""

    def __init__(self) -> None:
        """Initialize docstring parser."""
        pass

    def parse_docstring(self, docstring: str) -> Dict[str, Any]:
        """Parse a docstring and extract structured information.

        Args:
            docstring: Raw docstring text

        Returns:
            Parsed docstring information
        """
        if not docstring:
            return {}

        lines = docstring.strip().split("\n")

        parsed: Dict[str, Any] = {
            "summary": "",
            "description": "",
            "parameters": "",  # Will be parsed later
            "returns": "",
            "raises": "",  # Will be parsed later
            "examples": "",
            "notes": "",
        }

        # Extract summary (first line)
        if lines:
            parsed["summary"] = lines[0].strip()

        # Parse sections
        current_section = "description"
        current_content: List[str] = []

        for line in lines[1:]:
            line = line.strip()

            # Check for section headers
            if (
                line.lower().startswith("args:")
                or line.lower().startswith("arguments:")
                or line.lower().startswith("parameters:")
            ):
                if current_content:
                    parsed[current_section] = self._join_content(current_content)
                current_section = "parameters"
                current_content = []
            elif line.lower().startswith("returns:") or line.lower().startswith(
                "return:"
            ):
                if current_content:
                    parsed[current_section] = self._join_content(current_content)
                current_section = "returns"
                current_content = []
            elif line.lower().startswith("raises:") or line.lower().startswith(
                "except:"
            ):
                if current_content:
                    parsed[current_section] = self._join_content(current_content)
                current_section = "raises"
                current_content = []
            elif line.lower().startswith("example:") or line.lower().startswith(
                "examples:"
            ):
                if current_content:
                    parsed[current_section] = self._join_content(current_content)
                current_section = "examples"
                current_content = []
            elif line.lower().startswith("note:") or line.lower().startswith("notes:"):
                if current_content:
                    parsed[current_section] = self._join_content(current_content)
                current_section = "notes"
                current_content = []
            else:
                current_content.append(line)

        # Handle final section
        if current_content:
            parsed[current_section] = self._join_content(current_content)

        # Parse parameters if in parameters section
        if isinstance(parsed["parameters"], str) and parsed["parameters"]:
            parsed["parameters"] = self._parse_parameters(parsed["parameters"])
        else:
            parsed["parameters"] = []

        # Parse raises if in raises section
        if isinstance(parsed["raises"], str) and parsed["raises"]:
            parsed["raises"] = self._parse_raises(parsed["raises"])
        else:
            parsed["raises"] = []

        return parsed

    def _join_content(self, content: List[str]) -> str:
        """Join content lines into a single string."""
        return "\n".join(content).strip()

    def _parse_parameters(self, params_text: str) -> List[Dict[str, Any]]:
        """Parse parameters section into structured format."""
        parameters = []

        # Look for parameter patterns like "param_name (type): description"
        param_pattern = r"(\w+)\s*\(([^)]+)\):\s*(.+)"

        for line in params_text.split("\n"):
            line = line.strip()
            if not line:
                continue

            match = re.match(param_pattern, line)
            if match:
                param_name, param_type, description = match.groups()
                parameters.append(
                    {
                        "name": param_name.strip(),
                        "type": param_type.strip(),
                        "description": description.strip(),
                    }
                )
            else:
                # Simple format: "param_name: description"
                if ":" in line:
                    parts = line.split(":", 1)
                    if len(parts) == 2:
                        parameters.append(
                            {
                                "name": parts[0].strip(),
                                "type": "Any",
                                "description": parts[1].strip(),
                            }
                        )

        return parameters

    def _parse_raises(self, raises_text: str) -> List[Dict[str, str]]:
        """Parse raises section into structured format."""
        raises = []

        for line in raises_text.split("\n"):
            line = line.strip()
            if not line:
                continue

            # Look for "ExceptionType: description"
            if ":" in line:
                parts = line.split(":", 1)
                if len(parts) == 2:
                    raises.append(
                        {"exception": parts[0].strip(), "description": parts[1].strip()}
                    )
            else:
                raises.append({"exception": line.strip(), "description": ""})

        return raises
