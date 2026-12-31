"""Unit tests for MIRI metadata directory detection."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from miri_py.features.generate.engine.generator import MetadataGenerator
from miri_py.features.init.engine import ProjectTemplates, _find_metadata_directory
from miri_py.features.validate.engine.validator import (
    REQUIRED_METADATA_DOCUMENTS,
    MiriValidator,
)


def _installed(root: Path, name: str, dist_info: str) -> Path:
    """A package as pip leaves it: the code, and `.dist-info` beside it.

    Args:
        root: Where to build it.
        name: The import package.
        dist_info: The distribution's metadata folder.

    Returns:
        The package's directory.
    """
    package_dir = root / "site-packages" / name
    package_dir.mkdir(parents=True)
    (package_dir / "__init__.py").write_text("# Test package")
    beside = package_dir.parent / dist_info
    beside.mkdir()
    (beside / "METADATA").write_text(f"Name: {name}\nVersion: 1.0.0\n")
    (beside / "AGENT_EXAMPLES.json").write_text("{}")
    return package_dir


class TestMetadataDirectoryDetection:
    """Test MIRI metadata directory detection logic."""

    def test_source_project_uses_miri_metadata_directory(self, tmp_path: Path) -> None:
        """Source projects use package/agent-metadata (the standard's location)."""
        # Create source project structure
        src_dir = tmp_path / "src"
        package_dir = src_dir / "mypackage"
        package_dir.mkdir(parents=True)
        (package_dir / "__init__.py").write_text("# Test package")

        # Test MetadataGenerator
        generator = MetadataGenerator(tmp_path)
        expected = package_dir / "agent-metadata"
        assert generator.output_dir == expected

    @pytest.mark.parametrize(
        "dist_info", ["my_package-1.0.0.dist-info", "my-package-1.0.0.dist-info"]
    )
    def test_an_installed_package_keeps_it_inside_the_package(
        self, dist_info: str, tmp_path: Path
    ) -> None:
        """Pip installs `agent-metadata/` where the wheel had it (§3.1).

        The `.dist-info` folder beside the package was the answer here. It
        holds index files only, so every reader found no documents.

        Args:
            dist_info: The installed distribution's metadata folder.
            tmp_path: Pytest's temporary directory.
        """
        package_dir = _installed(tmp_path, "my_package", dist_info)

        assert _find_metadata_directory(package_dir) == package_dir / "agent-metadata"

    def test_the_generator_writes_where_the_others_read(self, tmp_path: Path) -> None:
        """The generator had its own copy of the lookup, with the same answer.

        Args:
            tmp_path: Pytest's temporary directory.
        """
        package_dir = _installed(tmp_path, "mypackage", "mypackage-1.0.0.dist-info")

        generator = MetadataGenerator(package_dir.parent)

        assert generator.output_dir == package_dir / "agent-metadata"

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
        found = validator._validate_metadata_files(tmp_path)
        errors = found.errors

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
        expected = package_dir / "agent-metadata"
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

    def test_the_validator_reads_an_installed_package(self, tmp_path: Path) -> None:
        """The validator finds the documents an installed package carries.

        Args:
            tmp_path: Pytest's temporary directory.
        """
        package_dir = _installed(tmp_path, "mypackage", "mypackage-1.0.0.dist-info")
        metadata = package_dir / "agent-metadata"
        metadata.mkdir()
        for document in REQUIRED_METADATA_DOCUMENTS:
            (metadata / document).write_text("{}")

        found = MiriValidator()._validate_metadata_files(package_dir.parent)

        assert not [text for text in found.errors if "Missing required" in text]

    @pytest.mark.parametrize("scaffold", ["package_init", "discovery_apis"])
    def test_a_scaffolded_package_reads_its_metadata_once_installed(
        self, scaffold: str, tmp_path: Path
    ) -> None:
        """`get_agent_metadata()` returns the manifest from site-packages.

        The code `miri init` writes looked in `.dist-info`, found no
        manifest there and fell back to listing the examples, so it worked
        in a source checkout and stopped once pip had installed it.

        Args:
            scaffold: Which template holds the function.
            tmp_path: Pytest's temporary directory.
        """
        package_dir = _installed(tmp_path, "mypackage", "mypackage-1.0.0.dist-info")
        templates = ProjectTemplates()
        source = {
            "package_init": templates.get_package_init_template("mypackage"),
            "discovery_apis": templates.get_discovery_apis_template("mypackage"),
        }[scaffold]
        (package_dir / "__init__.py").write_text(source)
        metadata = package_dir / "agent-metadata"
        metadata.mkdir()
        (metadata / "sdk-manifest.json").write_text('{"package": "mypackage"}')

        finished = subprocess.run(
            [
                sys.executable,
                "-c",
                "import json, mypackage; "
                "print(json.dumps(mypackage.get_agent_metadata()))",
            ],
            cwd=package_dir.parent,
            capture_output=True,
            text=True,
            check=True,
        )

        assert json.loads(finished.stdout) == {"package": "mypackage"}

    def test_no_infinite_loop_with_malformed_package_structure(
        self, tmp_path: Path
    ) -> None:
        """Test that malformed package structures don't cause infinite loops."""
        # Create a structure that might confuse the detection logic
        weird_structure = tmp_path / "site-packages" / "package.dist-info"
        weird_structure.mkdir(parents=True)
        (weird_structure / "__init__.py").write_text("# Weird structure")

        # This should not crash and should fallback gracefully
        metadata_dir = _find_metadata_directory(weird_structure)
        expected = weird_structure / "agent-metadata"
        assert metadata_dir == expected

    def test_empty_site_packages_directory(self, tmp_path: Path) -> None:
        """Test behavior with empty site-packages directory."""
        site_packages = tmp_path / "site-packages"
        package_dir = site_packages / "mypackage"

        package_dir.mkdir(parents=True)
        (package_dir / "__init__.py").write_text("# Test package")

        # No .dist-info directories exist
        metadata_dir = _find_metadata_directory(package_dir)
        expected = package_dir / "agent-metadata"
        assert metadata_dir == expected
