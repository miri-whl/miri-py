"""Protocol definitions for MIRI-py.

Interfaces for the application's components — and, at present, only
interfaces: nothing in `src/` imports this module, so no implementation
is checked against any protocol here and no parameter is typed by one.
They are published as public API in `agent-metadata/sdk-manifest.json`,
which is why they stay rather than being deleted.

That matters for reading them: a signature here has never been verified
against the class it describes. `ExampleExtractor.extract_from_file`
already disagreed with `ExampleExtractor` on parameter two — the
protocol named `include_complexity` where the implementation binds
`include_tests` — and nothing could catch it.

The documents these return are JSON, so they are typed `JsonValue`
rather than `Any`.
"""

from pathlib import Path
from typing import Protocol

from pydantic import JsonValue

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
        self, manifest_path: Path | None = None, include_complexity: bool = True
    ) -> None:
        """Generate SDK manifest file."""
        ...

    def generate_usage_patterns(
        self, patterns_path: Path | None = None, include_complexity: bool = True
    ) -> None:
        """Generate usage patterns file."""
        ...

    def generate_api_graph(self, graph_path: Path | None = None) -> None:
        """Generate API relationship graph."""
        ...

    def generate_all_metadata(self) -> None:
        """Generate all metadata files."""
        ...


class Parser(Protocol):
    """Protocol for parsing components."""

    def analyze_file(self, file_path: Path) -> dict[str, JsonValue]:
        """Analyze a file and return structured information."""
        ...


class Builder(Protocol):
    """Protocol for builder components."""

    def build(self, *args: JsonValue, **kwargs: JsonValue) -> dict[str, JsonValue]:
        """Build structured output from input data."""
        ...


class SchemaLoader(Protocol):
    """Protocol for schema loading components."""

    def load_schema(self, schema_name: str) -> dict[str, JsonValue]:
        """Load a JSON schema by name."""
        ...

    def validate_against_schema(
        self, data: dict[str, JsonValue], schema_name: str
    ) -> ValidationResult:
        """Validate data against a schema."""
        ...


class ExampleExtractor(Protocol):
    """Protocol for example extraction components."""

    def extract_from_directory(
        self, directory: Path, include_complexity: bool = True
    ) -> list[dict[str, JsonValue]]:
        """Extract patterns from all files in a directory."""
        ...

    def extract_from_file(
        self, file_path: Path, include_complexity: bool = True
    ) -> dict[str, JsonValue]:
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

    def get_package_description(self) -> str | None:
        """Get package description."""
        ...
