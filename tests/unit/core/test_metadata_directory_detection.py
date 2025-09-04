"""Unit tests for MIRI metadata directory detection."""

import pytest
from pathlib import Path
from unittest.mock import Mock, patch
import tempfile
import shutil

from miri_py.core.generator import MetadataGenerator
from miri_py.core.validator import MiriValidator
from miri_py.core.templates import _find_metadata_directory


class TestMetadataDirectoryDetection:
    """Test MIRI metadata directory detection logic."""

    def test_source_project_uses_miri_metadata_directory(self, tmp_path: Path) -> None:
        """Test that source projects use package/miri-metadata directory."""
        # Create source project structure
        src_dir = tmp_path / "src"
        package_dir = src_dir / "mypackage"
        package_dir.mkdir(parents=True)
        (package_dir / "__init__.py").write_text("# Test package")
        
        # Test MetadataGenerator
        generator = MetadataGenerator(tmp_path)
        expected = package_dir / "miri-metadata"
        assert generator.output_dir == expected
        
    def test_installed_package_uses_dist_info_directory(self, tmp_path: Path) -> None:
        """Test that installed packages use .dist-info directory."""
        # Create installed package structure
        site_packages = tmp_path / "site-packages"
        package_dir = site_packages / "mypackage"
        dist_info_dir = site_packages / "mypackage-1.0.0.dist-info"
        
        package_dir.mkdir(parents=True)
        dist_info_dir.mkdir(parents=True)
        (package_dir / "__init__.py").write_text("# Test package")
        (dist_info_dir / "METADATA").write_text("Name: mypackage\nVersion: 1.0.0")
        
        # Test helper function directly
        metadata_dir = _find_metadata_directory(package_dir)
        assert metadata_dir == dist_info_dir
        
    def test_installed_package_with_underscore_name(self, tmp_path: Path) -> None:
        """Test that installed packages with underscores work correctly."""
        # Create installed package structure with underscore/hyphen conversion
        site_packages = tmp_path / "site-packages"
        package_dir = site_packages / "my_package"
        dist_info_dir = site_packages / "my-package-1.0.0.dist-info"  # Hyphens in dist-info
        
        package_dir.mkdir(parents=True)
        dist_info_dir.mkdir(parents=True)
        (package_dir / "__init__.py").write_text("# Test package")
        (dist_info_dir / "METADATA").write_text("Name: my-package\nVersion: 1.0.0")
        
        # Test helper function directly
        metadata_dir = _find_metadata_directory(package_dir)
        assert metadata_dir == dist_info_dir
        
    def test_validator_finds_correct_metadata_directory(self, tmp_path: Path) -> None:
        """Test that validator finds correct metadata directory."""
        # Create source project structure
        src_dir = tmp_path / "src"
        package_dir = src_dir / "mypackage"
        metadata_dir = package_dir / "miri-metadata"
        
        package_dir.mkdir(parents=True)
        metadata_dir.mkdir(parents=True)
        (package_dir / "__init__.py").write_text("# Test package")
        
        # Create valid metadata files
        (metadata_dir / "sdk-manifest.json").write_text('{"version": "1.0"}')
        (metadata_dir / "usage-patterns.json").write_text('{"patterns": []}')
        
        # Test validator
        validator = MiriValidator()
        errors, warnings = validator._validate_metadata_files(tmp_path)
        
        # Should not have errors for missing metadata directory
        metadata_errors = [e for e in errors if "Missing required metadata file" in e]
        assert len(metadata_errors) == 0
        
    def test_fallback_to_miri_metadata_when_no_dist_info(self, tmp_path: Path) -> None:
        """Test fallback to miri-metadata when no .dist-info directory found."""
        # Create package structure without .dist-info
        site_packages = tmp_path / "site-packages"
        package_dir = site_packages / "mypackage"
        
        package_dir.mkdir(parents=True)
        (package_dir / "__init__.py").write_text("# Test package")
        
        # Test helper function - should fallback to miri-metadata
        metadata_dir = _find_metadata_directory(package_dir)
        expected = package_dir / "miri-metadata"
        assert metadata_dir == expected
        
    def test_generator_with_custom_output_dir(self, tmp_path: Path) -> None:
        """Test that custom output_dir parameter overrides detection logic."""
        # Create source project structure
        src_dir = tmp_path / "src"
        package_dir = src_dir / "mypackage"
        custom_output = tmp_path / "custom-metadata"
        
        package_dir.mkdir(parents=True)
        (package_dir / "__init__.py").write_text("# Test package")
        
        # Test MetadataGenerator with custom output
        generator = MetadataGenerator(tmp_path, output_dir=custom_output)
        assert generator.output_dir == custom_output
        
    def test_validator_with_installed_package_structure(self, tmp_path: Path) -> None:
        """Test validator with installed package that has metadata in .dist-info."""
        # Create installed package structure
        site_packages = tmp_path / "site-packages"
        package_dir = site_packages / "mypackage"
        dist_info_dir = site_packages / "mypackage-1.0.0.dist-info"
        
        package_dir.mkdir(parents=True)
        dist_info_dir.mkdir(parents=True)
        (package_dir / "__init__.py").write_text("# Test package")
        
        # Create metadata files in .dist-info
        (dist_info_dir / "sdk-manifest.json").write_text('{"version": "1.0"}')
        (dist_info_dir / "usage-patterns.json").write_text('{"patterns": []}')
        
        # Create a temporary project structure that contains this package
        # Since the validator expects a project path, we need to mock the package discovery
        validator = MiriValidator()
        
        # Mock the _find_package_directory to return our test package
        with patch.object(validator, '_find_package_directory', return_value=package_dir):
            errors, warnings = validator._validate_metadata_files(tmp_path)
            
            # Should not have errors for missing metadata files
            metadata_errors = [e for e in errors if "Missing required metadata file" in e]
            assert len(metadata_errors) == 0

    def test_dist_info_detection_priority_order(self, tmp_path: Path) -> None:
        """Test that exact name match takes priority over underscore conversion."""
        # Create installed package with both exact and converted names
        site_packages = tmp_path / "site-packages"
        package_dir = site_packages / "my_package"
        
        # Create both possible .dist-info directories
        exact_dist_info = site_packages / "my_package-1.0.0.dist-info"
        converted_dist_info = site_packages / "my-package-1.0.0.dist-info"
        
        package_dir.mkdir(parents=True)
        exact_dist_info.mkdir(parents=True)
        converted_dist_info.mkdir(parents=True)
        
        (package_dir / "__init__.py").write_text("# Test package")
        
        # Test helper function - should prefer exact match
        metadata_dir = _find_metadata_directory(package_dir)
        assert metadata_dir == exact_dist_info

    def test_no_infinite_loop_with_malformed_package_structure(self, tmp_path: Path) -> None:
        """Test that malformed package structures don't cause infinite loops."""
        # Create a structure that might confuse the detection logic
        weird_structure = tmp_path / "site-packages" / "package.dist-info"
        weird_structure.mkdir(parents=True)
        (weird_structure / "__init__.py").write_text("# Weird structure")
        
        # This should not crash and should fallback gracefully
        metadata_dir = _find_metadata_directory(weird_structure)
        expected = weird_structure / "miri-metadata"
        assert metadata_dir == expected

    def test_empty_site_packages_directory(self, tmp_path: Path) -> None:
        """Test behavior with empty site-packages directory."""
        site_packages = tmp_path / "site-packages"
        package_dir = site_packages / "mypackage"
        
        package_dir.mkdir(parents=True)
        (package_dir / "__init__.py").write_text("# Test package")
        
        # No .dist-info directories exist
        metadata_dir = _find_metadata_directory(package_dir)
        expected = package_dir / "miri-metadata"
        assert metadata_dir == expected
