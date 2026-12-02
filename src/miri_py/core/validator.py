"""
MIRI Standard compliance validator

Validates Python packages for MIRI Standard compliance including:
- Directory structure validation
- Metadata file validation
- Schema compliance checking
- Example code validation
"""

import ast
import json
from pathlib import Path
from typing import Final

from miri_py.constants.files import (
    DIR_DOCS,
    DIR_EXAMPLES,
    DIR_TEMPLATES,
    FILE_PYPROJECT_TOML,
)
from miri_py.constants.validation import ComplianceLevel

from ..constants.files import ProjectDirectory
from ..constants.metadata import (
    MIRI_API_GRAPH_FILE,
    MIRI_MANIFEST_FILE,
    MIRI_MIGRATION_FILE,
    MIRI_PATTERNS_FILE,
    MetadataDocument,
)
from .json_types import JsonObject
from .models import ValidationResult
from .package_layout import (
    find_metadata_directory,
    find_package_directory,
    has_miri_config,
)
from .pyproject import PyprojectDocument
from .schema_loader import SchemaLoader
from .validation_reporting import ValidationReporting

# What a missing required field is filled in with, by field name. These
# were eight string literals in an if/elif chain whose branches also
# disagreed about the value type. The document is serialised straight
# after being built and never mutated, so the structured placeholders
# are safe to share.
FIELD_PLACEHOLDERS: Final[JsonObject] = {
    "sdk_version": "1.0.0",
    "generated_at": "2023-01-01T00:00:00Z",
    "miri_version": "1.0",
    "quick_reference": {},
    "api_index": {},
    "patterns": [],
}

# What `[tool.miri]` must declare.
REQUIRED_MIRI_FIELDS: Final[tuple[str, ...]] = ("enabled", "version")

# The directories a MIRI-ready package must ship as package data.
PACKAGE_DATA_DIRECTORIES: Final[tuple[str, ...]] = (
    ProjectDirectory.EXAMPLES,
    ProjectDirectory.DOCS,
    ProjectDirectory.TEMPLATES,
)

# The metadata documents a project must carry, and those it may.
REQUIRED_METADATA_DOCUMENTS: Final[tuple[str, ...]] = (
    MIRI_MANIFEST_FILE,
    MIRI_PATTERNS_FILE,
)
OPTIONAL_METADATA_DOCUMENTS: Final[tuple[str, ...]] = (
    MIRI_MIGRATION_FILE,
    MIRI_API_GRAPH_FILE,
)

# A document's schema is its name with the version suffix.
JSON_SUFFIX: Final[str] = ".json"
SCHEMA_V1_SUFFIX: Final[str] = "-v1.json"

WARNING_NO_METADATA_DIRECTORY: Final[str] = (
    "No agent-metadata directory found (will be auto-generated)"
)

TOOL_MIRI: Final[str] = "miri"

TODO_PREFIX: Final[str] = "TODO: Add "

# Quickstart plus at least one other, which is what the trailing
# comment on the bare `2` said.
MIN_EXAMPLE_FILES: Final[int] = 2


class MiriValidator(ValidationReporting):
    """Main validation engine for MIRI compliance."""

    def __init__(self, strict: bool = False) -> None:
        """Initialize validator.

        Args:
            strict: Use strict validation rules
        """
        self.strict = strict
        self.schema_loader = SchemaLoader()

    def validate_project(self, project_path: Path) -> ValidationResult:
        """Validate entire project for MIRI compliance.

        Args:
            project_path: Path to project directory

        Returns:
            ValidationResult with compliance status and issues
        """
        errors: list[str] = []
        warnings: list[str] = []
        suggestions = []

        # Check if project has MIRI configuration
        if not self._has_miri_config(project_path):
            errors.append("No MIRI configuration found in pyproject.toml")
            return ValidationResult(
                is_compliant=False,
                compliance_level=ComplianceLevel.NONE,
                errors=errors,
                warnings=warnings,
                suggestions=["Run 'miri init' to initialize MIRI Standard"],
            )

        # Validate project structure
        structure_errors, structure_warnings = self._validate_structure(project_path)
        errors.extend(structure_errors)
        warnings.extend(structure_warnings)

        # Validate metadata files
        metadata_errors, metadata_warnings = self._validate_metadata_files(project_path)
        errors.extend(metadata_errors)
        warnings.extend(metadata_warnings)

        # Validate examples
        examples_errors, examples_warnings = self._validate_examples(project_path)
        errors.extend(examples_errors)
        warnings.extend(examples_warnings)

        # Validate pyproject.toml configuration
        config_errors, config_warnings = self._validate_pyproject_config(project_path)
        errors.extend(config_errors)
        warnings.extend(config_warnings)

        # Determine compliance level
        compliance_level = self._determine_compliance_level(
            project_path, errors, warnings
        )

        # Generate suggestions
        suggestions = self._generate_suggestions(errors, warnings)

        return ValidationResult(
            is_compliant=len(errors) == 0,
            compliance_level=compliance_level,
            errors=errors,
            warnings=warnings,
            suggestions=suggestions,
        )

    def validate_metadata(self, project_path: Path) -> ValidationResult:
        """Validate agent metadata files only.

        Args:
            project_path: Path to project directory

        Returns:
            ValidationResult for metadata validation
        """
        errors = []
        warnings = []

        metadata_errors, metadata_warnings = self._validate_metadata_files(project_path)
        errors.extend(metadata_errors)
        warnings.extend(metadata_warnings)

        return ValidationResult(
            is_compliant=len(errors) == 0,
            compliance_level="metadata-only",  # Custom level for metadata-only validation
            errors=errors,
            warnings=warnings,
            suggestions=[],
        )

    def validate_schemas(self, project_path: Path) -> ValidationResult:
        """Validate JSON schemas only.

        Args:
            project_path: Path to project directory

        Returns:
            ValidationResult for schema validation
        """
        errors: list[str] = []
        warnings: list[str] = []

        package_dir = self._find_package_directory(project_path)
        if not package_dir:
            errors.append("Could not find package directory")
            return ValidationResult(
                is_compliant=False,
                compliance_level=ComplianceLevel.NONE,
                errors=errors,
                warnings=warnings,
                suggestions=[],
            )

        metadata_dir = find_metadata_directory(package_dir)
        if not metadata_dir.exists():
            errors.append("No agent-metadata directory found")
            return ValidationResult(
                is_compliant=False,
                compliance_level=ComplianceLevel.NONE,
                errors=errors,
                warnings=warnings,
                suggestions=[],
            )

        # Validate each metadata file against its schema
        for document in MetadataDocument:
            file_path = metadata_dir / document.filename
            if file_path.exists():
                schema_errors = self.schema_loader.validate_file(
                    file_path, document.schema
                )
                if schema_errors:
                    errors.extend(
                        [f"{document.filename}: {error}" for error in schema_errors]
                    )

        return ValidationResult(
            is_compliant=len(errors) == 0,
            compliance_level="schema-only",  # Custom level for schema-only validation
            errors=errors,
            warnings=warnings,
            suggestions=[],
        )

    def validate_examples(self, project_path: Path) -> ValidationResult:
        """Validate examples only.

        Args:
            project_path: Path to project directory

        Returns:
            ValidationResult for examples validation
        """
        errors: list[str] = []
        warnings: list[str] = []

        examples_errors, examples_warnings = self._validate_examples(project_path)
        errors.extend(examples_errors)
        warnings.extend(examples_warnings)

        return ValidationResult(
            is_compliant=len(errors) == 0,
            compliance_level="examples-only",  # Custom level for examples-only validation
            errors=errors,
            warnings=warnings,
            suggestions=[],
        )

    def quick_check(self, project_path: Path) -> ValidationResult:
        """Quick compliance check without full validation.

        Args:
            project_path: Path to project directory

        Returns:
            ValidationResult with basic compliance status
        """
        errors: list[str] = []
        warnings: list[str] = []

        # Quick checks
        if not self._has_miri_config(project_path):
            errors.append("No MIRI configuration found")

        package_dir = self._find_package_directory(project_path)
        if not package_dir:
            errors.append("Could not find package directory")
        else:
            # Check for required directories
            if not (package_dir / DIR_EXAMPLES).exists():
                errors.append("Missing examples directory")

            # Check for quickstart
            if not (package_dir / DIR_EXAMPLES / "quickstart.py").exists():
                errors.append("Missing quickstart.py example")

        compliance_level = ComplianceLevel.NONE if errors else ComplianceLevel.BASIC

        return ValidationResult(
            is_compliant=len(errors) == 0,
            compliance_level=compliance_level,
            errors=errors,
            warnings=warnings,
            suggestions=[],
        )

    def _has_miri_config(self, project_path: Path) -> bool:
        """Whether the project declares MIRI configuration.

        Delegates; this held a byte-identical twin of `cli/init.py`'s
        copy.

        Args:
            project_path: The project root.

        Returns:
            True when a `[tool.miri]` section is declared.
        """
        return has_miri_config(project_path)

    def _validate_structure(self, project_path: Path) -> tuple[list[str], list[str]]:
        """Validate directory structure."""
        errors: list[str] = []
        warnings: list[str] = []

        package_dir = self._find_package_directory(project_path)
        if not package_dir:
            errors.append("Could not find package directory")
            return errors, warnings

        # Required directories. The directory is an error; a missing
        # `__init__.py` inside it is a warning, because no wheel check
        # requires one: MIRI-PY-014 resolves an example by its path
        # inside the import package, and `examples/` ships as package
        # data either way. Reported as an ERROR, it failed a tree whose
        # wheel passed every MUST (miri-py #52).
        required_dirs = [DIR_EXAMPLES]
        for dir_name in required_dirs:
            dir_path = package_dir / dir_name
            if not dir_path.exists():
                errors.append(f"Missing required directory: {dir_name}")
            elif not (dir_path / "__init__.py").exists():
                warnings.append(
                    f"Missing {dir_name}/__init__.py — not required by any "
                    f"check; add it if you import examples as a package"
                )

        # Optional directories (warnings if missing)
        optional_dirs = [DIR_DOCS, DIR_TEMPLATES]
        for dir_name in optional_dirs:
            dir_path = package_dir / dir_name
            if not dir_path.exists():
                warnings.append(f"Missing optional directory: {dir_name}")
            elif dir_path.exists() and not (dir_path / "__init__.py").exists():
                warnings.append(f"Missing {dir_name}/__init__.py")

        return errors, warnings

    def _validate_metadata_files(
        self, project_path: Path
    ) -> tuple[list[str], list[str]]:
        """Validate agent metadata files.

        Args:
            project_path: The project root.

        Returns:
            Its errors and its warnings.
        """
        package_dir = self._find_package_directory(project_path)
        if not package_dir:
            return [], []

        metadata_dir = self._find_metadata_directory(package_dir)
        if not metadata_dir.exists():
            return [], [WARNING_NO_METADATA_DIRECTORY]

        errors: list[str] = []
        warnings: list[str] = []

        for filename in REQUIRED_METADATA_DOCUMENTS:
            path = metadata_dir / filename
            if not path.exists():
                errors.append(f"Missing required metadata file: {filename}")
                continue
            found_errors, found_warnings = self._read_metadata_document(
                path, filename, errors_as_warnings=False
            )
            errors.extend(found_errors)
            warnings.extend(found_warnings)

        for filename in OPTIONAL_METADATA_DOCUMENTS:
            path = metadata_dir / filename
            if not path.exists():
                continue
            # An optional file's schema failure is not fatal, so its
            # errors arrive as warnings. Named rather than implied by a
            # second copy of the loop, which is what stood here.
            _, found_warnings = self._read_metadata_document(
                path, filename, errors_as_warnings=True
            )
            warnings.extend(found_warnings)

        return errors, warnings

    def _read_metadata_document(
        self, path: Path, filename: str, *, errors_as_warnings: bool
    ) -> tuple[list[str], list[str]]:
        """Read one metadata document and validate it against its schema.

        Args:
            path: Where the document is.
            filename: Its name, which names its schema and labels its
                findings.
            errors_as_warnings: Whether a schema failure is fatal.

        Returns:
            Its errors and its warnings.
        """
        try:
            document = json.loads(path.read_text())
        except json.JSONDecodeError as error:
            message = f"Invalid JSON in {filename}: {error}"
            return ([], [message]) if errors_as_warnings else ([message], [])
        except (OSError, UnicodeDecodeError) as error:
            message = f"Error reading {filename}: {error}"
            return ([], [message]) if errors_as_warnings else ([message], [])

        schema_name = filename.replace(JSON_SUFFIX, SCHEMA_V1_SUFFIX)
        outcome = self.schema_loader.validate_data(document, schema_name)
        labelled = outcome.labelled(filename, errors_as_warnings=errors_as_warnings)

        return list(labelled.errors), list(labelled.warnings)

    def _validate_examples(self, project_path: Path) -> tuple[list[str], list[str]]:
        """Validate example files."""
        errors: list[str] = []
        warnings: list[str] = []

        package_dir = self._find_package_directory(project_path)
        if not package_dir:
            return errors, warnings

        examples_dir = package_dir / DIR_EXAMPLES
        if not examples_dir.exists():
            errors.append("Missing examples directory")
            return errors, warnings

        # Searched, not looked up at one path. MIRI-PY-014 accepts a
        # quickstart anywhere under `examples/`, and a reporter whose
        # file sits at `examples/getting_started/quickstart.py` had the
        # wheel pass every MUST while `miri validate` called the tree
        # NON-COMPLIANT for a missing quickstart (miri-py #52). Two
        # tools in one product disagreeing about one tree is worse than
        # either being wrong alone.
        found = sorted(examples_dir.rglob("quickstart.py"))
        quickstart_path = found[0] if found else examples_dir / "quickstart.py"
        if not found:
            errors.append("Missing required quickstart.py example")
        else:
            # Validate quickstart content
            try:
                content = quickstart_path.read_text()
                if "def main(" not in content:
                    errors.append("quickstart.py missing main() function")
                if 'if __name__ == "__main__"' not in content:
                    errors.append("quickstart.py missing main execution block")
            except Exception as e:
                errors.append(f"Error reading quickstart.py: {e}")

        # Check for example files
        example_files = list(examples_dir.rglob("*.py"))
        if len(example_files) < MIN_EXAMPLE_FILES:
            warnings.append("Consider adding more example files")

        # Validate example file structure
        for example_file in example_files:
            if example_file.name == "__init__.py":
                continue

            try:
                content = example_file.read_text()

                # Parsed, not pattern-matched. The test was
                # `content.strip().startswith('\"\"\"')`, so an example
                # beginning with a shebang or a `from __future__` import
                # was reported as having no docstring. One reporter got
                # 63 of these, every one false (miri-py #52).
                try:
                    documented = ast.get_docstring(ast.parse(content)) is not None
                except SyntaxError:
                    documented = True  # a parse failure is not this warning
                if not documented:
                    warnings.append(f"{example_file.name} missing docstring")

                # Check for executable structure
                if example_file.name != "__init__.py" and "def main(" not in content:
                    warnings.append(
                        f"{example_file.name} should have a main() function"
                    )

            except Exception as e:
                warnings.append(f"Error reading {example_file.name}: {e}")

        return errors, warnings

    def _validate_pyproject_config(
        self, project_path: Path
    ) -> tuple[list[str], list[str]]:
        """Validate pyproject.toml MIRI configuration.

        Args:
            project_path: The project root.

        Returns:
            Its errors and its warnings.
        """
        if not (project_path / FILE_PYPROJECT_TOML).exists():
            return [f"Missing {FILE_PYPROJECT_TOML}"], []

        document = PyprojectDocument.read(project_path)
        if document is None:
            return [f"Error parsing {FILE_PYPROJECT_TOML}"], []

        if not document.declares_miri():
            return [f"Missing [tool.{TOOL_MIRI}] section in {FILE_PYPROJECT_TOML}"], []

        errors = [
            f"Missing required field in [tool.{TOOL_MIRI}]: {field}"
            for field in document.missing_miri_fields(REQUIRED_MIRI_FIELDS)
        ]

        return errors, _package_data_warnings(document) + _lifecycle_warnings(document)

    def _find_package_directory(self, project_path: Path) -> Path | None:
        """The package directory this project contains.

        Delegates. This method held a second implementation that never
        received the fix its twin in `MetadataGenerator` did: a
        `src/<pkg>.egg-info/` directory defeated its single-candidate
        check, and it then answered with `src` itself — not a package —
        so structure validation and auto-fix suggestions were pointed at
        a directory no wheel contains.

        Args:
            project_path: The project root.

        Returns:
            The package directory, or None.
        """
        return find_package_directory(project_path)

    def _find_metadata_directory(self, package_dir: Path) -> Path:
        """Where this package's MIRI metadata lives.

        Delegates to `package_layout.find_metadata_directory`. The copy
        that stood here returned `miri-metadata`, while the generator
        writes — and the standard requires — `agent-metadata`. See that
        function for what the disagreement cost.

        Args:
            package_dir: Path to the package directory.

        Returns:
            Path where MIRI metadata should be located.
        """
        return find_metadata_directory(package_dir)

    def _determine_compliance_level(
        self, project_path: Path, errors: list[str], warnings: list[str]
    ) -> str:
        """Determine MIRI compliance level."""
        if errors:
            return "none"

        package_dir = self._find_package_directory(project_path)
        if not package_dir:
            return "none"

        # Check for minimal compliance
        has_examples = (package_dir / ProjectDirectory.EXAMPLES).exists()
        has_quickstart = (
            package_dir / ProjectDirectory.EXAMPLES / "quickstart.py"
        ).exists()

        if not (has_examples and has_quickstart):
            return "minimal"

        # Check for partial compliance
        has_docs = (package_dir / ProjectDirectory.DOCS).exists()
        has_metadata = find_metadata_directory(package_dir).exists()

        if has_docs and has_metadata:
            return "full"
        elif has_docs or has_metadata:
            return "partial"
        else:
            return "minimal"

    def validate_file_against_schema(
        self, file_path: Path, schema_name: str
    ) -> ValidationResult:
        """Validate a specific file against a MIRI schema.

        Args:
            file_path: Path to the file to validate
            schema_name: Name of the schema to validate against (e.g., 'manifest', 'patterns')

        Returns:
            ValidationResult with detailed validation information
        """
        if not file_path.exists():
            return ValidationResult(
                is_compliant=False,
                compliance_level="none",
                errors=[f"File not found: {file_path}"],
                warnings=[],
                suggestions=[f"Create the file: {file_path}"],
            )

        return self.schema_loader.validate_file(file_path, schema_name)


def _lifecycle_warnings(document: PyprojectDocument) -> list[str]:
    """What the lifecycle tables wrote that nothing will read.

    An unrecognised key is accepted and ignored, which for `purl` means
    the PyPI default is written as though the producer had declared
    nothing — the one outcome that table exists to prevent. Misspelling
    `lifecycle` itself does that to every field at once. Validation is
    where a producer finds out before the build does.

    Args:
        document: The project's pyproject.

    Returns:
        The warnings, empty when every declared key is recognised.
    """
    if document.miri is None:
        return []
    lifecycle = document.miri.lifecycle
    return [
        key.message()
        for key in document.miri.unknown_keys()
        + (lifecycle.unknown_keys() if lifecycle is not None else ())
    ]


def _package_data_warnings(document: PyprojectDocument) -> list[str]:
    """What a project's package-data declaration leaves out.

    One warning per missing directory per declared package, which is
    what the triple-nested loop this replaces produced — a project
    declaring two packages gets the warning twice.

    Args:
        document: The project's pyproject.

    Returns:
        The warnings.
    """
    return [
        f"Package data should include {directory} files"
        for patterns in document.package_data.values()
        for directory in PACKAGE_DATA_DIRECTORIES
        if not any(directory in pattern for pattern in patterns)
    ]
