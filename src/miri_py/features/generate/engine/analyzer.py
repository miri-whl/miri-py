"""Code analyzer for MIRI Standard.

Analyzes Python source code to extract information for metadata
generation.
"""

from pathlib import Path

from .parsers.analysis import FileAnalysis

# Both methods returned a stub document — `{"classes": {}, "functions":
# {}, "modules": {}, "complexity": "unknown"}` — marked "Placeholder
# implementation". The class is exported from `miri_py/__init__.py` and
# published in this project's own sdk-manifest with the purpose
# "Analyze Python source code for MIRI metadata extraction", so a caller
# reading the manifest got an answer shaped like a measurement and could
# not tell it from a project that genuinely has no classes.
#
# They raise now. A caller that wants this analysis has `MiriASTParser`
# (`features.generate.engine.parsers`), which is what the generator itself uses.
NOT_IMPLEMENTED: str = (
    "CodeAnalyzer is not implemented. Use "
    "miri_py.features.generate.engine.parsers.MiriASTParser, "
    "which is what the generator uses to analyze source."
)


class CodeAnalyzer:
    """Analyze Python source code for MIRI metadata extraction."""

    def __init__(self) -> None:
        """Initialize code analyzer."""

    def analyze_project(self, project_path: Path) -> dict[str, FileAnalysis]:
        """Analyze entire project structure and code.

        Args:
            project_path: Path to project directory.

        Returns:
            One analysis per source file.

        Raises:
            NotImplementedError: Always. Returning an empty result made
                "not implemented" indistinguishable from "found
                nothing".
        """
        raise NotImplementedError(NOT_IMPLEMENTED)

    def analyze_file(self, file_path: Path) -> FileAnalysis:
        """Analyze a single Python file.

        Args:
            file_path: Path to Python file.

        Returns:
            The file's analysis.

        Raises:
            NotImplementedError: Always. See `analyze_project`.
        """
        raise NotImplementedError(NOT_IMPLEMENTED)
