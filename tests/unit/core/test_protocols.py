"""
Unit tests for MIRI core protocols module.

Tests that protocols are properly defined and can be used
for type checking and interface validation.
"""

from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest

from miri_py.core.models import PackageInfo, ValidationResult
from miri_py.core.protocols import (
    Builder,
    ConfigProvider,
    ExampleExtractor,
    MetadataGenerator,
    PackageInfoProvider,
    Parser,
    SchemaLoader,
    Validator,
)


class TestProtocolStructure:
    """Test that protocols have the expected structure."""

    def test_validator_protocol_methods(self):
        """Test that Validator protocol has required methods."""
        from inspect import signature

        # Check method signatures exist
        assert hasattr(Validator, "validate_project")
        assert hasattr(Validator, "quick_check")
        assert hasattr(Validator, "validate_metadata")
        assert hasattr(Validator, "validate_examples")

    def test_metadata_generator_protocol_methods(self):
        """Test that MetadataGenerator protocol has required methods."""
        assert hasattr(MetadataGenerator, "generate_sdk_manifest")
        assert hasattr(MetadataGenerator, "generate_usage_patterns")
        assert hasattr(MetadataGenerator, "generate_examples_index")
        assert hasattr(MetadataGenerator, "generate_api_graph")
        assert hasattr(MetadataGenerator, "generate_all_metadata")

    def test_parser_protocol_methods(self):
        """Test that Parser protocol has required methods."""
        assert hasattr(Parser, "analyze_file")

    def test_builder_protocol_methods(self):
        """Test that Builder protocol has required methods."""
        assert hasattr(Builder, "build")

    def test_schema_loader_protocol_methods(self):
        """Test that SchemaLoader protocol has required methods."""
        assert hasattr(SchemaLoader, "load_schema")
        assert hasattr(SchemaLoader, "validate_against_schema")

    def test_example_extractor_protocol_methods(self):
        """Test that ExampleExtractor protocol has required methods."""
        assert hasattr(ExampleExtractor, "extract_from_directory")
        assert hasattr(ExampleExtractor, "extract_from_file")

    def test_config_provider_protocol_properties(self):
        """Test that ConfigProvider protocol has required properties."""
        assert hasattr(ConfigProvider, "app_name")
        assert hasattr(ConfigProvider, "debug")
        assert hasattr(ConfigProvider, "log_level")
        assert hasattr(ConfigProvider, "validation_level")
        assert hasattr(ConfigProvider, "max_errors")
        assert hasattr(ConfigProvider, "timeout_seconds")

    def test_package_info_provider_protocol_methods(self):
        """Test that PackageInfoProvider protocol has required methods."""
        assert hasattr(PackageInfoProvider, "get_package_info")
        assert hasattr(PackageInfoProvider, "get_package_name")
        assert hasattr(PackageInfoProvider, "get_package_version")
        assert hasattr(PackageInfoProvider, "get_package_description")


class TestProtocolImplementations:
    """Test that classes can implement the protocols correctly."""

    def test_validator_implementation(self):
        """Test that a class can implement Validator protocol."""

        class TestValidator:
            def validate_project(self, project_path: Path) -> ValidationResult:
                return ValidationResult(is_compliant=True, compliance_level="full")

            def quick_check(self, project_path: Path) -> ValidationResult:
                return ValidationResult(is_compliant=True, compliance_level="partial")

            def validate_metadata(self, project_path: Path) -> ValidationResult:
                return ValidationResult(is_compliant=True, compliance_level="basic")

            def validate_examples(self, project_path: Path) -> ValidationResult:
                return ValidationResult(is_compliant=True, compliance_level="enhanced")

        validator = TestValidator()

        # Test that it works as expected
        result = validator.validate_project(Path("/test"))
        assert isinstance(result, ValidationResult)
        assert result.is_compliant is True

    def test_metadata_generator_implementation(self):
        """Test that a class can implement MetadataGenerator protocol."""

        class TestMetadataGenerator:
            def generate_sdk_manifest(
                self,
                manifest_path: Optional[Path] = None,
                include_complexity: bool = True,
            ) -> None:
                pass

            def generate_usage_patterns(
                self,
                patterns_path: Optional[Path] = None,
                include_complexity: bool = True,
            ) -> None:
                pass

            def generate_examples_index(
                self, examples_path: Optional[Path] = None
            ) -> None:
                pass

            def generate_api_graph(self, graph_path: Optional[Path] = None) -> None:
                pass

            def generate_all_metadata(self) -> None:
                pass

        generator = TestMetadataGenerator()

        # Test that methods can be called
        generator.generate_sdk_manifest()
        generator.generate_all_metadata()

    def test_parser_implementation(self):
        """Test that a class can implement Parser protocol."""

        class TestParser:
            def analyze_file(self, file_path: Path) -> Dict[str, Any]:
                return {"file": str(file_path), "type": "test"}

        parser = TestParser()
        result = parser.analyze_file(Path("/test.py"))

        assert isinstance(result, dict)
        assert "file" in result

    def test_builder_implementation(self):
        """Test that a class can implement Builder protocol."""

        class TestBuilder:
            def build(self, *args: Any, **kwargs: Any) -> Dict[str, Any]:
                return {"built": True, "args": args, "kwargs": kwargs}

        builder = TestBuilder()
        result = builder.build("arg1", key="value")

        assert isinstance(result, dict)
        assert result["built"] is True

    def test_schema_loader_implementation(self):
        """Test that a class can implement SchemaLoader protocol."""

        class TestSchemaLoader:
            def load_schema(self, schema_name: str) -> Dict[str, Any]:
                return {"schema": schema_name, "type": "object"}

            def validate_against_schema(
                self, data: Dict[str, Any], schema_name: str
            ) -> ValidationResult:
                return ValidationResult(is_compliant=True, compliance_level="full")

        loader = TestSchemaLoader()
        schema = loader.load_schema("test_schema")
        result = loader.validate_against_schema({"test": "data"}, "test_schema")

        assert isinstance(schema, dict)
        assert isinstance(result, ValidationResult)

    def test_example_extractor_implementation(self):
        """Test that a class can implement ExampleExtractor protocol."""

        class TestExampleExtractor:
            def extract_from_directory(
                self, directory: Path, include_complexity: bool = True
            ) -> List[Dict[str, Any]]:
                return [{"file": "test1.py"}, {"file": "test2.py"}]

            def extract_from_file(
                self, file_path: Path, include_complexity: bool = True
            ) -> Dict[str, Any]:
                return {"file": str(file_path), "complexity": include_complexity}

        extractor = TestExampleExtractor()
        dir_result = extractor.extract_from_directory(Path("/test"))
        file_result = extractor.extract_from_file(Path("/test.py"))

        assert isinstance(dir_result, list)
        assert len(dir_result) == 2
        assert isinstance(file_result, dict)

    def test_config_provider_implementation(self):
        """Test that a class can implement ConfigProvider protocol."""

        class TestConfigProvider:
            @property
            def app_name(self) -> str:
                return "test_app"

            @property
            def debug(self) -> bool:
                return True

            @property
            def log_level(self) -> str:
                return "DEBUG"

            @property
            def validation_level(self) -> str:
                return "strict"

            @property
            def max_errors(self) -> int:
                return 10

            @property
            def timeout_seconds(self) -> int:
                return 30

        config = TestConfigProvider()

        assert config.app_name == "test_app"
        assert config.debug is True
        assert config.log_level == "DEBUG"
        assert config.validation_level == "strict"
        assert config.max_errors == 10
        assert config.timeout_seconds == 30

    def test_package_info_provider_implementation(self):
        """Test that a class can implement PackageInfoProvider protocol."""

        class TestPackageInfoProvider:
            def get_package_info(self) -> PackageInfo:
                return PackageInfo(name="test_package", version="1.0.0")

            def get_package_name(self) -> str:
                return "test_package"

            def get_package_version(self) -> str:
                return "1.0.0"

            def get_package_description(self) -> Optional[str]:
                return "Test package description"

        provider = TestPackageInfoProvider()
        info = provider.get_package_info()

        assert isinstance(info, PackageInfo)
        assert provider.get_package_name() == "test_package"
        assert provider.get_package_version() == "1.0.0"
        assert provider.get_package_description() == "Test package description"


class TestProtocolImports:
    """Test that protocols can be imported correctly."""

    def test_all_protocols_importable(self):
        """Test that all protocols can be imported from the module."""
        from miri_py.core.protocols import (
            Builder,
            ConfigProvider,
            ExampleExtractor,
            MetadataGenerator,
            PackageInfoProvider,
            Parser,
            SchemaLoader,
            Validator,
        )

        # All imports should succeed
        assert Builder is not None
        assert ConfigProvider is not None
        assert ExampleExtractor is not None
        assert MetadataGenerator is not None
        assert PackageInfoProvider is not None
        assert Parser is not None
        assert SchemaLoader is not None
        assert Validator is not None

    def test_protocols_are_protocols(self):
        """Test that imported objects are actually Protocol classes."""
        from typing import get_origin

        # Check that they are protocols (this is a basic check)
        assert hasattr(Validator, "__annotations__")
        assert hasattr(MetadataGenerator, "__annotations__")
        assert hasattr(Parser, "__annotations__")
        assert hasattr(Builder, "__annotations__")
        assert hasattr(SchemaLoader, "__annotations__")
        assert hasattr(ExampleExtractor, "__annotations__")
        assert hasattr(ConfigProvider, "__annotations__")
        assert hasattr(PackageInfoProvider, "__annotations__")


class TestProtocolUsage:
    """Test common protocol usage patterns."""

    def test_protocol_as_type_hint(self):
        """Test using protocols as type hints."""

        def process_with_validator(
            validator: Validator, path: Path
        ) -> ValidationResult:
            return validator.validate_project(path)

        class MockValidator:
            def validate_project(self, project_path: Path) -> ValidationResult:
                return ValidationResult(is_compliant=True, compliance_level="full")

            def quick_check(self, project_path: Path) -> ValidationResult:
                return ValidationResult(is_compliant=True, compliance_level="partial")

            def validate_metadata(self, project_path: Path) -> ValidationResult:
                return ValidationResult(is_compliant=True, compliance_level="basic")

            def validate_examples(self, project_path: Path) -> ValidationResult:
                return ValidationResult(is_compliant=True, compliance_level="enhanced")

        # This should work with type checking
        mock_validator = MockValidator()
        result = process_with_validator(mock_validator, Path("/test"))

        assert isinstance(result, ValidationResult)
        assert result.is_compliant is True

    def test_multiple_protocol_implementations(self):
        """Test that a class can implement multiple protocols."""

        class MultiProtocolClass:
            def analyze_file(self, file_path: Path) -> Dict[str, Any]:
                return {"analyzed": True}

            def build(self, *args: Any, **kwargs: Any) -> Dict[str, Any]:
                return {"built": True}

        multi = MultiProtocolClass()

        # Should work as both Parser and Builder
        parse_result = multi.analyze_file(Path("/test.py"))
        build_result = multi.build("test")

        assert parse_result["analyzed"] is True
        assert build_result["built"] is True
