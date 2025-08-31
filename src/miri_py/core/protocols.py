"""
Protocol definitions for MIRI-py.

This module contains Protocol classes that define interfaces
for various components in the application.
"""

from pathlib import Path
from typing import Any, Dict, List, Optional, Protocol

from .models import PackageInfo, ValidationResult


class Validator(Protocol):
    """Protocol for validation components."""

    def validate_project(self, project_path: Path) -> ValidationResult:
        """Validate a project for MIRI compliance."""
        ...

    def quick_check(self, project_path: Path) -> ValidationResult:
        """Perform a quick validation check."""
        ...

    def validate_metadata(self, project_path: Path) -> ValidationResult:
        """Validate project metadata."""
        ...

    def validate_examples(self, project_path: Path) -> ValidationResult:
        """Validate project examples."""
        ...


class MetadataGenerator(Protocol):
    """Protocol for metadata generation components."""

    def generate_sdk_manifest(
        self, manifest_path: Optional[Path] = None, include_complexity: bool = True
    ) -> None:
        """Generate SDK manifest file."""
        ...

    def generate_usage_patterns(
        self, patterns_path: Optional[Path] = None, include_complexity: bool = True
    ) -> None:
        """Generate usage patterns file."""
        ...

    def generate_examples_index(self, examples_path: Optional[Path] = None) -> None:
        """Generate examples index file."""
        ...

    def generate_api_graph(self, graph_path: Optional[Path] = None) -> None:
        """Generate API relationship graph."""
        ...

    def generate_all_metadata(self) -> None:
        """Generate all metadata files."""
        ...


class Parser(Protocol):
    """Protocol for parsing components."""

    def analyze_file(self, file_path: Path) -> Dict[str, Any]:
        """Analyze a file and return structured information."""
        ...


class Builder(Protocol):
    """Protocol for builder components."""

    def build(self, *args: Any, **kwargs: Any) -> Dict[str, Any]:
        """Build structured output from input data."""
        ...


class SchemaLoader(Protocol):
    """Protocol for schema loading components."""

    def load_schema(self, schema_name: str) -> Dict[str, Any]:
        """Load a JSON schema by name."""
        ...

    def validate_against_schema(
        self, data: Dict[str, Any], schema_name: str
    ) -> ValidationResult:
        """Validate data against a schema."""
        ...


class ExampleExtractor(Protocol):
    """Protocol for example extraction components."""

    def extract_from_directory(
        self, directory: Path, include_complexity: bool = True
    ) -> List[Dict[str, Any]]:
        """Extract patterns from all files in a directory."""
        ...

    def extract_from_file(
        self, file_path: Path, include_complexity: bool = True
    ) -> Dict[str, Any]:
        """Extract pattern from a single file."""
        ...


class ConfigProvider(Protocol):
    """Protocol for configuration providers."""

    @property
    def app_name(self) -> str:
        """Get application name."""
        ...

    @property
    def debug(self) -> bool:
        """Get debug mode setting."""
        ...

    @property
    def log_level(self) -> str:
        """Get log level setting."""
        ...

    @property
    def validation_level(self) -> str:
        """Get validation level setting."""
        ...

    @property
    def max_errors(self) -> int:
        """Get maximum errors setting."""
        ...

    @property
    def timeout_seconds(self) -> int:
        """Get timeout setting."""
        ...


class PackageInfoProvider(Protocol):
    """Protocol for package information providers."""

    def get_package_info(self) -> PackageInfo:
        """Get package information."""
        ...

    def get_package_name(self) -> str:
        """Get package name."""
        ...

    def get_package_version(self) -> str:
        """Get package version."""
        ...

    def get_package_description(self) -> Optional[str]:
        """Get package description."""
        ...
