"""
MIRI Standard compliance validator

Validates Python packages for MIRI Standard compliance including:
- Directory structure validation
- Metadata file validation
- Schema compliance checking
- Example code validation
"""

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from miri_py.constants.files import (
    DIR_DOCS,
    DIR_EXAMPLES,
    DIR_TEMPLATES,
)
from miri_py.constants.validation import (
    ComplianceLevel,
)

from .models import ValidationResult
from .schema_loader import SchemaLoader


class MiriValidator:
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
        errors: List[str] = []
        warnings: List[str] = []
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
        errors: List[str] = []
        warnings: List[str] = []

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

        metadata_dir = package_dir / "miri-metadata"  # TODO: Use constant from config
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
        schema_files = {
            "sdk-manifest.json": "sdk-manifest-v1.json",
            "usage-patterns.json": "usage-patterns-v1.json",
            "migration-guide.json": "migration-guide-v1.json",
            "api-graph.json": "api-graph-v1.json",
        }

        for metadata_file, schema_file in schema_files.items():
            file_path = metadata_dir / metadata_file
            if file_path.exists():
                schema_errors = self.schema_loader.validate_file(file_path, schema_file)
                if schema_errors:
                    errors.extend(
                        [f"{metadata_file}: {error}" for error in schema_errors]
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
        errors: List[str] = []
        warnings: List[str] = []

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
        errors: List[str] = []
        warnings: List[str] = []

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
        """Check if project has MIRI configuration."""
        pyproject_path = project_path / "pyproject.toml"
        if not pyproject_path.exists():
            return False

        try:
            content = pyproject_path.read_text()
            return "[tool.miri]" in content
        except Exception:
            return False

    def _validate_structure(self, project_path: Path) -> Tuple[List[str], List[str]]:
        """Validate directory structure."""
        errors: List[str] = []
        warnings: List[str] = []

        package_dir = self._find_package_directory(project_path)
        if not package_dir:
            errors.append("Could not find package directory")
            return errors, warnings

        # Required directories
        required_dirs = [DIR_EXAMPLES]
        for dir_name in required_dirs:
            dir_path = package_dir / dir_name
            if not dir_path.exists():
                errors.append(f"Missing required directory: {dir_name}")
            elif not (dir_path / "__init__.py").exists():
                errors.append(f"Missing {dir_name}/__init__.py")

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
    ) -> Tuple[List[str], List[str]]:
        """Validate agent metadata files."""
        errors: List[str] = []
        warnings: List[str] = []

        package_dir = self._find_package_directory(project_path)
        if not package_dir:
            return errors, warnings

        metadata_dir = self._find_metadata_directory(package_dir)

        # Check if metadata directory exists
        if not metadata_dir.exists():
            warnings.append(
                "No agent-metadata directory found (will be auto-generated)"
            )
            return errors, warnings

        # Required metadata files
        required_files = ["sdk-manifest.json", "usage-patterns.json"]
        for filename in required_files:
            file_path = metadata_dir / filename
            if not file_path.exists():
                errors.append(f"Missing required metadata file: {filename}")
            else:
                # Validate JSON structure
                try:
                    with open(file_path) as f:
                        data = json.load(f)

                    # Validate against schema using enhanced SchemaLoader
                    schema_name = filename.replace(".json", "-v1.json")
                    validation_result = self.schema_loader.validate_data(
                        data, schema_name
                    )

                    if not validation_result.is_compliant:
                        # Add schema validation errors with context
                        for error in validation_result.errors:
                            errors.append(f"{filename}: {error}")

                        # Add schema validation warnings
                        for warning in validation_result.warnings:
                            warnings.append(f"{filename}: {warning}")

                    # Add suggestions for improvement
                    if validation_result.suggestions:
                        for suggestion in validation_result.suggestions:
                            warnings.append(f"{filename} suggestion: {suggestion}")

                except json.JSONDecodeError as e:
                    errors.append(f"Invalid JSON in {filename}: {e}")
                except Exception as e:
                    errors.append(f"Error reading {filename}: {e}")

        # Optional metadata files
        optional_files = ["migration-guide.json", "api-graph.json"]
        for filename in optional_files:
            file_path = metadata_dir / filename
            if file_path.exists():
                try:
                    with open(file_path) as f:
                        data = json.load(f)

                    # Validate against schema using enhanced SchemaLoader
                    schema_name = filename.replace(".json", "-v1.json")
                    validation_result = self.schema_loader.validate_data(
                        data, schema_name
                    )

                    if not validation_result.is_compliant:
                        # For optional files, treat schema errors as warnings
                        for error in validation_result.errors:
                            warnings.append(f"{filename}: {error}")

                        # Add schema validation warnings
                        for warning in validation_result.warnings:
                            warnings.append(f"{filename}: {warning}")

                    # Add suggestions for improvement
                    if validation_result.suggestions:
                        for suggestion in validation_result.suggestions:
                            warnings.append(f"{filename} suggestion: {suggestion}")

                except json.JSONDecodeError as e:
                    warnings.append(f"Invalid JSON in {filename}: {e}")
                except Exception as e:
                    warnings.append(f"Error reading {filename}: {e}")

        return errors, warnings

    def _validate_examples(self, project_path: Path) -> Tuple[List[str], List[str]]:
        """Validate example files."""
        errors: List[str] = []
        warnings: List[str] = []

        package_dir = self._find_package_directory(project_path)
        if not package_dir:
            return errors, warnings

        examples_dir = package_dir / DIR_EXAMPLES
        if not examples_dir.exists():
            errors.append("Missing examples directory")
            return errors, warnings

        # Check for quickstart.py (required)
        quickstart_path = examples_dir / "quickstart.py"
        if not quickstart_path.exists():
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
        if len(example_files) < 2:  # At least quickstart + one other
            warnings.append("Consider adding more example files")

        # Validate example file structure
        for example_file in example_files:
            if example_file.name == "__init__.py":
                continue

            try:
                content = example_file.read_text()

                # Check for docstring
                if not content.strip().startswith(
                    '"""'
                ) and not content.strip().startswith("'''"):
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
    ) -> Tuple[List[str], List[str]]:
        """Validate pyproject.toml MIRI configuration."""
        errors: List[str] = []
        warnings: List[str] = []

        pyproject_path = project_path / "pyproject.toml"
        if not pyproject_path.exists():
            errors.append("Missing pyproject.toml")
            return errors, warnings

        try:
            # Try to parse TOML
            try:
                import tomllib

                with open(pyproject_path, "rb") as f:
                    data = tomllib.load(f)
            except ImportError:
                try:
                    import tomli

                    with open(pyproject_path, "rb") as f:
                        data = tomli.load(f)
                except ImportError:
                    warnings.append(
                        "Cannot validate TOML format (install tomli/tomllib)"
                    )
                    return errors, warnings

            # Check for MIRI configuration
            if "tool" not in data or "miri" not in data["tool"]:
                errors.append("Missing [tool.miri] section in pyproject.toml")
                return errors, warnings

            miri_config = data["tool"]["miri"]

            # Check required fields
            required_fields = ["enabled", "version"]
            for field in required_fields:
                if field not in miri_config:
                    errors.append(f"Missing required field in [tool.miri]: {field}")

            # Check package data configuration
            if "tool" in data and "setuptools" in data["tool"]:
                setuptools_config = data["tool"]["setuptools"]
                if "package-data" in setuptools_config:
                    package_data = setuptools_config["package-data"]
                    # Should include examples, docs, templates
                    for package_name, patterns in package_data.items():
                        if not any("examples" in pattern for pattern in patterns):
                            warnings.append(
                                "Package data should include examples files"
                            )
                        if not any("docs" in pattern for pattern in patterns):
                            warnings.append("Package data should include docs files")
                        if not any("templates" in pattern for pattern in patterns):
                            warnings.append(
                                "Package data should include templates files"
                            )

        except Exception as e:
            errors.append(f"Error parsing pyproject.toml: {e}")

        return errors, warnings

    def _find_package_directory(self, project_path: Path) -> Optional[Path]:
        """Find the main package directory."""
        # Check src/ layout
        src_dir = project_path / "src"
        if src_dir.exists():
            package_dirs = [
                d
                for d in src_dir.iterdir()
                if d.is_dir() and not d.name.startswith(".")
            ]
            if len(package_dirs) == 1:
                return package_dirs[0]

        # Check flat layout
        package_dirs = [
            d
            for d in project_path.iterdir()
            if d.is_dir()
            and not d.name.startswith(".")
            and d.name not in {"tests", "docs", "examples", "scripts", "build", "dist"}
        ]

        if len(package_dirs) == 1:
            return package_dirs[0]

        return None

    def _find_metadata_directory(self, package_dir: Path) -> Path:
        """Find the appropriate MIRI metadata directory.
        
        For installed packages: Look in .dist-info directory
        For source packages: Use package/miri-metadata
        
        Args:
            package_dir: Path to the package directory
            
        Returns:
            Path where MIRI metadata should be located
        """
        # Check if this is an installed package with .dist-info
        if package_dir.parent.name == "site-packages":
            # This is an installed package - look for .dist-info directory
            site_packages = package_dir.parent
            package_name = package_dir.name
            
            # Find corresponding .dist-info directory
            dist_info_dirs = list(site_packages.glob(f"{package_name}-*.dist-info"))
            if not dist_info_dirs:
                # Try with underscores replaced with hyphens
                alt_name = package_name.replace("_", "-")
                dist_info_dirs = list(site_packages.glob(f"{alt_name}-*.dist-info"))
                
            if dist_info_dirs:
                # Use the .dist-info directory for installed packages
                return dist_info_dirs[0]
        
        # Default: use package/miri-metadata (source development)
        return package_dir / "miri-metadata"

    def _determine_compliance_level(
        self, project_path: Path, errors: List[str], warnings: List[str]
    ) -> str:
        """Determine MIRI compliance level."""
        if errors:
            return "none"

        package_dir = self._find_package_directory(project_path)
        if not package_dir:
            return "none"

        # Check for minimal compliance
        has_examples = (package_dir / "examples").exists()
        has_quickstart = (package_dir / "examples" / "quickstart.py").exists()

        if not (has_examples and has_quickstart):
            return "minimal"

        # Check for partial compliance
        has_docs = (package_dir / "docs").exists()
        has_metadata = (package_dir / "miri-metadata").exists()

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

    def generate_validation_report(
        self, project_path: Path, output_format: str = "console"
    ) -> str:
        """Generate a detailed validation report.

        Args:
            project_path: Path to project directory
            output_format: Format for the report ('console', 'json', 'markdown')

        Returns:
            Formatted validation report
        """
        result = self.validate_project(project_path)

        if output_format == "json":
            return result.json(indent=2)
        elif output_format == "markdown":
            return self._generate_markdown_report(result, project_path)
        else:  # console
            return self._generate_console_report(result, project_path)

    def suggest_auto_fixes(self, project_path: Path) -> List[Dict[str, Any]]:
        """Suggest automatic fixes for common validation issues.

        Args:
            project_path: Path to project directory

        Returns:
            List of auto-fix suggestions with actions
        """
        result = self.validate_project(project_path)
        auto_fixes = []

        # Suggest creating missing metadata directory
        package_dir = self._find_package_directory(project_path)
        if package_dir:
            metadata_dir = package_dir / "miri-metadata"
            if not metadata_dir.exists():
                auto_fixes.append(
                    {
                        "type": "create_directory",
                        "path": str(metadata_dir),
                        "description": "Create agent-metadata directory",
                        "command": f"mkdir -p {metadata_dir}",
                    }
                )

        # Suggest creating missing pyproject.toml MIRI section
        pyproject_path = project_path / "pyproject.toml"
        if pyproject_path.exists() and not self._has_miri_config(project_path):
            auto_fixes.append(
                {
                    "type": "add_config",
                    "path": str(pyproject_path),
                    "description": "Add MIRI configuration to pyproject.toml",
                    "content": """
[tool.miri]
enabled = true
validation_level = "standard"
""",
                }
            )

        # Suggest creating missing metadata files
        if package_dir:
            metadata_dir = package_dir / "miri-metadata"
            required_files = {
                "sdk-manifest.json": "manifest",
                "usage-patterns.json": "patterns",
            }

            for filename, schema_alias in required_files.items():
                file_path = metadata_dir / filename
                if not file_path.exists():
                    # Get schema info to generate template
                    schema_info = self.schema_loader.get_schema_info(schema_alias)
                    auto_fixes.append(
                        {
                            "type": "create_file",
                            "path": str(file_path),
                            "description": f"Create {filename} template",
                            "template": self._generate_file_template(
                                filename, schema_info
                            ),
                        }
                    )

        return auto_fixes

    def _generate_console_report(
        self, result: ValidationResult, project_path: Path
    ) -> str:
        """Generate a console-formatted validation report."""
        lines = []
        lines.append(f"MIRI Validation Report for {project_path.name}")
        lines.append("=" * 50)
        lines.append(f"Compliance: {'✅ PASS' if result.is_compliant else '❌ FAIL'}")
        lines.append(f"Level: {result.compliance_level.upper()}")
        lines.append("")

        if result.errors:
            lines.append("🔴 ERRORS:")
            for error in result.errors:
                lines.append(f"  • {error}")
            lines.append("")

        if result.warnings:
            lines.append("🟡 WARNINGS:")
            for warning in result.warnings:
                lines.append(f"  • {warning}")
            lines.append("")

        if result.suggestions:
            lines.append("💡 SUGGESTIONS:")
            for suggestion in result.suggestions:
                lines.append(f"  • {suggestion}")
            lines.append("")

        # Add auto-fix suggestions
        auto_fixes = self.suggest_auto_fixes(project_path)
        if auto_fixes:
            lines.append("🔧 AUTO-FIX SUGGESTIONS:")
            for fix in auto_fixes:
                lines.append(f"  • {fix['description']}")
                if fix["type"] == "create_directory":
                    lines.append(f"    Command: {fix['command']}")
            lines.append("")

        return "\n".join(lines)

    def _generate_markdown_report(
        self, result: ValidationResult, project_path: Path
    ) -> str:
        """Generate a markdown-formatted validation report."""
        lines = []
        lines.append(f"# MIRI Validation Report: {project_path.name}")
        lines.append("")
        lines.append(
            f"**Status:** {'✅ COMPLIANT' if result.is_compliant else '❌ NON-COMPLIANT'}"
        )
        lines.append(f"**Compliance Level:** {result.compliance_level.upper()}")
        lines.append("")

        if result.errors:
            lines.append("## 🔴 Errors")
            lines.append("")
            for error in result.errors:
                lines.append(f"- {error}")
            lines.append("")

        if result.warnings:
            lines.append("## 🟡 Warnings")
            lines.append("")
            for warning in result.warnings:
                lines.append(f"- {warning}")
            lines.append("")

        if result.suggestions:
            lines.append("## 💡 Suggestions")
            lines.append("")
            for suggestion in result.suggestions:
                lines.append(f"- {suggestion}")
            lines.append("")

        return "\n".join(lines)

    def _generate_file_template(
        self, filename: str, schema_info: Optional[Dict[str, Any]]
    ) -> str:
        """Generate a basic template for a metadata file."""
        if not schema_info:
            return "{}"

        template = {}

        # Add required fields with placeholder values
        for field in schema_info.get("required_fields", []):
            if field == "sdk_version":
                template[field] = "1.0.0"
            elif field == "generated_at":
                template[field] = "2023-01-01T00:00:00Z"
            elif field == "miri_version":
                template[field] = "1.0"
            elif field in ["quick_reference", "api_index"]:
                template[field] = {}
            elif field == "patterns":
                template[field] = []
            else:
                template[field] = f"TODO: Add {field}"

        return json.dumps(template, indent=2)

    def _generate_suggestions(
        self, errors: List[str], warnings: List[str]
    ) -> List[str]:
        """Generate helpful suggestions based on validation results."""
        suggestions = []

        if any("Missing examples" in error for error in errors):
            suggestions.append("Run 'miri init' to create example structure")

        if any("Missing quickstart.py" in error for error in errors):
            suggestions.append("Create examples/quickstart.py with basic usage")

        if any("Missing miri-metadata" in warning for warning in warnings):
            suggestions.append("Run 'miri generate' to create agent metadata")

        if any("Package data" in warning for warning in warnings):
            suggestions.append(
                "Update pyproject.toml to include MIRI files in package data"
            )

        return suggestions
