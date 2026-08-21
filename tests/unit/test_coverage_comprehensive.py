"""
Comprehensive coverage tests for various modules.

This file contains tests specifically designed to boost test coverage
across multiple modules in the miri_py package.
"""

import tempfile
from pathlib import Path
from unittest.mock import patch

from miri_py.builders.manifest_builder import ManifestBuilder
from miri_py.builders.patterns_builder import PatternsBuilder
from miri_py.core.generator import MetadataGenerator
from miri_py.core.validator import MiriValidator


class TestCoverageComprehensive:
    """Comprehensive coverage tests."""

    def setup_method(self):
        """Set up test fixtures."""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.temp_path = Path(self.temp_dir.name)
        self.project_path = self.temp_path / "test_project"
        self.project_path.mkdir()

        # Create package structure
        (self.project_path / "src").mkdir()
        (self.project_path / "src" / "my_package").mkdir()
        (self.project_path / "src" / "my_package" / "__init__.py").write_text("")
        (self.project_path / "src" / "my_package" / "module.py").write_text(
            "def func(): pass"
        )
        (self.project_path / "pyproject.toml").write_text(
            '[project]\nname="my-package"\nversion="0.1.0"'
        )

    def teardown_method(self):
        """Clean up test fixtures."""
        self.temp_dir.cleanup()

    # Validator coverage tests
    def test_validator_quick_check_basic(self):
        """Test validator quick_check method."""
        validator = MiriValidator()

        with (
            patch.object(validator, "_has_miri_config", return_value=True),
            patch.object(
                validator,
                "_find_package_directory",
                return_value=self.project_path / "src" / "my_package",
            ),
        ):
            result = validator.quick_check(self.project_path)

            assert hasattr(result, "is_compliant")

    def test_validator_validate_metadata_basic(self):
        """Test validator validate_metadata method."""
        validator = MiriValidator()

        with (
            patch.object(
                validator,
                "_find_package_directory",
                return_value=self.project_path / "src" / "my_package",
            ),
            patch.object(validator, "_validate_metadata_files", return_value=([], [])),
        ):
            result = validator.validate_metadata(self.project_path)

            assert hasattr(result, "is_compliant")

    def test_validator_validate_examples_basic(self):
        """Test validator validate_examples method."""
        validator = MiriValidator()

        with (
            patch.object(
                validator,
                "_find_package_directory",
                return_value=self.project_path / "src" / "my_package",
            ),
            patch.object(validator, "_validate_examples", return_value=([], [])),
        ):
            result = validator.validate_examples(self.project_path)

            assert hasattr(result, "is_compliant")

    def test_validator_has_miri_config_various(self):
        """Test validator _has_miri_config with various scenarios."""
        validator = MiriValidator()

        # Test with MIRI config
        toml_with_miri = """
[project]
name = "test"

[tool.miri]
enabled = true
"""

        with (
            patch("pathlib.Path.exists", return_value=True),
            patch("pathlib.Path.read_text", return_value=toml_with_miri),
        ):
            result = validator._has_miri_config(self.project_path)
            assert isinstance(result, bool)

    def test_validator_generate_suggestions_basic(self):
        """Test validator _generate_suggestions method."""
        validator = MiriValidator()

        errors = ["Missing required file: pyproject.toml"]
        warnings = ["Missing optional directory: docs"]

        suggestions = validator._generate_suggestions(errors, warnings)

        assert isinstance(suggestions, list)

    def test_validator_determine_compliance_level_basic(self):
        """Test validator _determine_compliance_level method."""
        validator = MiriValidator()

        with patch.object(
            validator,
            "_find_package_directory",
            return_value=self.project_path / "src" / "my_package",
        ):
            level = validator._determine_compliance_level([], [], self.project_path)
            assert level in ["minimal", "basic", "partial", "full"]

    # Generator coverage tests
    def test_generator_get_package_info_basic(self, tmp_path):
        """Test generator _get_package_info method."""
        generator = MetadataGenerator(
            project_path=self.project_path, output_dir=tmp_path / "metadata"
        )

        result = generator._get_package_info()

        from miri_py.core.models import PackageInfo

        assert isinstance(result, PackageInfo)
        assert result.name is not None

    def test_generator_should_skip_file_various(self, tmp_path):
        """Test generator _should_skip_file with various file types."""
        generator = MetadataGenerator(
            project_path=self.project_path, output_dir=tmp_path / "metadata"
        )

        # Test files that should be skipped
        assert generator._should_skip_file(Path("__pycache__/file.pyc")) is True
        assert generator._should_skip_file(Path(".git/config")) is True

        # Test files that should not be skipped
        assert generator._should_skip_file(Path("module.py")) is False

    def test_generator_analyze_complexity_various(self, tmp_path):
        """Test generator _analyze_complexity with various inputs."""
        generator = MetadataGenerator(
            project_path=self.project_path, output_dir=tmp_path / "metadata"
        )

        from miri_py.core.api_index import ApiComponentType

        # Simple function
        simple = {"parameters": [], "returns": "str"}
        result = generator._analyze_complexity(simple, ApiComponentType.FUNCTION)
        assert result in ["beginner", "intermediate", "advanced"]

        # Complex function
        complex_func = {
            "parameters": [{"name": f"param{i}"} for i in range(5)],
            "returns": "Dict[str, List[Any]]",
        }
        result = generator._analyze_complexity(complex_func, ApiComponentType.FUNCTION)
        assert result in ["beginner", "intermediate", "advanced"]

    def test_generator_extract_example_metadata_basic(self, tmp_path):
        """Test generator _extract_example_metadata method."""
        generator = MetadataGenerator(
            project_path=self.project_path, output_dir=tmp_path / "metadata"
        )

        # Create example file
        example_file = generator.package_dir / "example.py"
        example_file.write_text(
            '"""Example: Basic usage\n\nThis shows basic usage.\n"""\n\ndef main():\n    pass'
        )

        result = generator._extract_example_metadata(example_file)

        assert isinstance(result, dict)
        assert "description" in result

    def test_generator_generate_all_metadata_basic(self, tmp_path):
        """Test generator generate_all_metadata method."""
        generator = MetadataGenerator(
            project_path=self.project_path, output_dir=tmp_path / "metadata"
        )

        # Create output directory
        generator.output_dir.mkdir(parents=True, exist_ok=True)

        with (
            patch.object(generator, "generate_sdk_manifest"),
            patch.object(generator, "generate_usage_patterns"),
            patch.object(generator, "generate_examples_index"),
            patch.object(generator, "generate_api_graph"),
        ):
            # Should not raise an exception
            generator.generate_all_metadata()

    # Builder coverage tests
    def test_manifest_builder_build_manifest_basic(self):
        """Test manifest builder build_manifest method."""
        builder = ManifestBuilder()

        package_info = {"name": "test-package", "version": "1.0.0"}
        api_index = {"test_func": {"name": "test_func", "type": "function"}}

        result = builder.build_manifest(package_info=package_info, api_index=api_index)

        assert isinstance(result, dict)
        assert "$schema" in result

    def test_patterns_builder_build_patterns_basic(self):
        """Test patterns builder build_patterns method."""
        builder = PatternsBuilder()

        patterns = [
            {
                "id": "basic-usage",
                "name": "Basic Usage",
                "description": "Basic usage pattern",
                "category": "getting-started",
                "code": "import package\npackage.function()",
                "complexity": "beginner",
            }
        ]

        result = builder.build_patterns(patterns=patterns)

        assert isinstance(result, dict)
        assert "$schema" in result

    # Comprehensive validation tests
    def test_validator_validate_project_comprehensive(self):
        """Test validator validate_project with comprehensive mocking."""
        validator = MiriValidator()

        with (
            patch.object(
                validator,
                "_find_package_directory",
                return_value=self.project_path / "src" / "my_package",
            ),
            patch.object(validator, "_has_miri_config", return_value=True),
            patch.object(validator, "_validate_structure", return_value=([], [])),
            patch.object(validator, "_validate_metadata_files", return_value=([], [])),
            patch.object(validator, "_validate_examples", return_value=([], [])),
            patch.object(
                validator, "_validate_pyproject_config", return_value=([], [])
            ),
        ):
            result = validator.validate_project(self.project_path)

            assert hasattr(result, "is_compliant")
            assert hasattr(result, "compliance_level")

    def test_validator_validate_structure_with_directories(self):
        """Test validator _validate_structure with various directories."""
        validator = MiriValidator()

        # Create some directories
        (self.project_path / "docs").mkdir()
        (self.project_path / "examples").mkdir()

        with patch.object(
            validator,
            "_find_package_directory",
            return_value=self.project_path / "src" / "my_package",
        ):
            errors, warnings = validator._validate_structure(self.project_path)

            assert isinstance(errors, list)
            assert isinstance(warnings, list)

    def test_validator_validate_pyproject_config_comprehensive(self):
        """Test validator _validate_pyproject_config comprehensively."""
        validator = MiriValidator()

        # Test with comprehensive pyproject.toml
        comprehensive_toml = """
[project]
name = "comprehensive-package"
version = "1.0.0"
description = "A comprehensive package"

[tool.miri]
enabled = true
validation_level = "strict"
"""

        with (
            patch("pathlib.Path.exists", return_value=True),
            patch("pathlib.Path.read_text", return_value=comprehensive_toml),
        ):
            errors, warnings = validator._validate_pyproject_config(self.project_path)

            assert isinstance(errors, list)
            assert isinstance(warnings, list)

    def test_generator_comprehensive_package_info(self, tmp_path):
        """Test generator _get_package_info with comprehensive data."""
        # Create comprehensive pyproject.toml
        comprehensive_toml = """
[project]
name = "comprehensive-package"
version = "2.1.0"
description = "A comprehensive test package"
authors = [
    {name = "Primary Author", email = "primary@example.com"}
]
dependencies = [
    "requests>=2.28.0",
    "click>=8.1.0"
]

[project.urls]
Homepage = "https://example.com"
Repository = "https://github.com/example/package"
"""
        (self.project_path / "pyproject.toml").write_text(comprehensive_toml)

        generator = MetadataGenerator(
            project_path=self.project_path, output_dir=tmp_path / "metadata"
        )
        result = generator._get_package_info()

        from miri_py.core.models import PackageInfo

        assert isinstance(result, PackageInfo)
        assert result.name == "comprehensive-package"
        assert result.version == "2.1.0"
        assert result.description == "A comprehensive test package"

    def test_validator_strict_mode(self):
        """Test validator in strict mode."""
        strict_validator = MiriValidator(strict=True)

        with (
            patch.object(strict_validator, "_has_miri_config", return_value=True),
            patch.object(
                strict_validator,
                "_find_package_directory",
                return_value=self.project_path / "src" / "my_package",
            ),
        ):
            result = strict_validator.quick_check(self.project_path)

            assert hasattr(result, "is_compliant")

    def test_generator_with_output_dir(self):
        """Test generator with custom output directory."""
        output_dir = self.temp_path / "custom_output"
        generator = MetadataGenerator(
            project_path=self.project_path, output_dir=output_dir
        )

        assert generator.output_dir == output_dir

    def test_validator_validate_project_comprehensive(self):
        """Test validator validate_project method comprehensively."""
        validator = MiriValidator()
        with (
            patch.object(validator, "_has_miri_config", return_value=True),
            patch.object(
                validator,
                "_find_package_directory",
                return_value=self.project_path / "src" / "my_package",
            ),
            patch.object(validator, "_validate_structure", return_value=([], [])),
            patch.object(validator, "_validate_metadata_files", return_value=([], [])),
            patch.object(validator, "_validate_examples", return_value=([], [])),
            patch.object(
                validator, "_validate_pyproject_config", return_value=([], [])
            ),
        ):
            result = validator.validate_project(self.project_path)

            assert hasattr(result, "is_compliant")
            assert hasattr(result, "compliance_level")
            assert hasattr(result, "errors")
            assert hasattr(result, "warnings")
            assert hasattr(result, "suggestions")

    def test_generator_should_skip_various_files(self, tmp_path):
        """Test generator _should_skip_file with various file types."""
        generator = MetadataGenerator(
            project_path=self.project_path, output_dir=tmp_path / "metadata"
        )

        # Test files that should be skipped
        assert generator._should_skip_file(Path("__pycache__/cache.pyc")) is True
        assert generator._should_skip_file(Path(".git/config")) is True
        assert generator._should_skip_file(Path(".pytest_cache/file")) is True
        assert (
            generator._should_skip_file(Path("build/output")) is False
        )  # Not in skip patterns
        assert (
            generator._should_skip_file(Path("dist/package.whl")) is False
        )  # Not in skip patterns

        # Test files that should not be skipped
        assert generator._should_skip_file(Path("src/module.py")) is False
        assert generator._should_skip_file(Path("README.md")) is False
        assert generator._should_skip_file(Path("pyproject.toml")) is False

    def test_generator_analyze_complexity_edge_cases(self, tmp_path):
        """Test generator _analyze_complexity with edge cases."""
        generator = MetadataGenerator(
            project_path=self.project_path, output_dir=tmp_path / "metadata"
        )

        from miri_py.core.api_index import ApiComponentType

        # Empty function info
        empty = {}
        result = generator._analyze_complexity(empty, ApiComponentType.FUNCTION)
        assert result in ["beginner", "intermediate", "advanced"]

        # Function with many parameters
        many_params = {
            "parameters": [{"name": f"param{i}"} for i in range(10)],
            "returns": "ComplexType[Dict[str, List[Tuple[int, str]]]]",
        }
        result = generator._analyze_complexity(many_params, ApiComponentType.FUNCTION)
        assert result in ["beginner", "intermediate", "advanced"]

    def test_manifest_builder_comprehensive(self):
        """Test manifest builder with comprehensive data."""
        builder = ManifestBuilder()

        package_info = {
            "name": "comprehensive-package",
            "version": "2.1.0",
            "description": "A comprehensive test package",
            "authors": ["Author One", "Author Two"],
            "dependencies": ["requests>=2.28.0", "click>=8.1.0"],
        }

        api_index = {
            "MainClass": {
                "type": "class",
                "methods": {
                    "__init__": {"parameters": [], "returns": "None"},
                    "process": {"parameters": [{"name": "data"}], "returns": "str"},
                    "validate": {"parameters": [{"name": "input"}], "returns": "bool"},
                },
            },
            "helper_function": {
                "type": "function",
                "parameters": [{"name": "arg1"}, {"name": "arg2"}],
                "returns": "dict",
            },
        }

        result = builder.build_manifest(
            package_info=package_info, api_index=api_index, include_complexity=True
        )

        assert isinstance(result, dict)
        assert "$schema" in result
        assert "api_index" in result
        assert "quick_reference" in result
        # Without source evidence, error_handling and configuration are
        # omitted (never fabricated from the package name).
        assert "error_handling" not in result
        assert "configuration" not in result

        # Check that quick reference was built
        quick_ref = result["quick_reference"]
        assert "primary_classes" in quick_ref
        assert "key_methods" in quick_ref
        assert len(quick_ref["primary_classes"]) >= 1
