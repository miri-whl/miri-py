"""
Unit tests for MetadataGenerator individual generation methods.

Tests the actual implementation of generate_sdk_manifest, generate_usage_patterns,
methods that were recently fixed.
"""

import json
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest
from packaging.version import Version
from pydantic import ValidationError

from miri_py.core.models import PackageInfo
from miri_py.features.generate.engine.generation import read_package_info
from miri_py.features.generate.engine.generator import MetadataGenerator


class TestMetadataGeneratorMethods:
    """Test cases for individual MetadataGenerator methods."""

    def setup_method(self):
        """Set up test fixtures."""
        # Create a temporary directory for testing
        self.temp_dir = Path(tempfile.mkdtemp())
        self.project_path = self.temp_dir / "test_project"
        self.project_path.mkdir()

        # Create a fake package structure
        self.package_dir = self.project_path / "src" / "test_package"
        self.package_dir.mkdir(parents=True)

        # Create some Python files
        (self.package_dir / "__init__.py").write_text('"""Test package."""')
        # A MIRI package ships examples; a fixture without them made the
        # generator's empty-patterns path look like the normal one.
        examples = self.package_dir / "examples"
        examples.mkdir()
        (examples / "quickstart.py").write_text(
            '"""Quickstart: call the package once and print what came back."""\n\n\ndef main() -> None:\n    """Run the example."""\n    print("ok")\n\n\nif __name__ == "__main__":\n    main()\n'
        )
        (self.package_dir / "module.py").write_text(
            '''
"""Test module."""

class TestClass:
    """A test class."""

    def test_method(self, param: str) -> str:
        """A test method."""
        return param

def test_function(x: int) -> int:
    """A test function."""
    return x * 2
'''
        )

        # Create pyproject.toml for package info
        (self.project_path / "pyproject.toml").write_text(
            """
[project]
name = "test-package"
version = "1.0.0"
description = "A test package"
"""
        )

    def teardown_method(self):
        """Clean up test fixtures."""
        import shutil

        shutil.rmtree(self.temp_dir)

    def test_generate_sdk_manifest_creates_directory(self):
        """Test that generate_sdk_manifest creates the output directory."""
        output_dir = self.temp_dir / "output"

        with patch.object(MetadataGenerator, "_find_package_directory") as mock_find:
            mock_find.return_value = self.package_dir

            generator = MetadataGenerator(
                project_path=self.project_path, output_dir=output_dir
            )

            # Output directory should not exist initially
            assert not output_dir.exists()

            # Generate SDK manifest
            generator.generate_sdk_manifest(include_complexity=False)

            # Output directory should now exist
            assert output_dir.exists()

            # Manifest file should exist
            manifest_path = output_dir / "sdk-manifest.json"
            assert manifest_path.exists()

    def test_generate_sdk_manifest_content(self):
        """Test the content of generated SDK manifest."""
        output_dir = self.temp_dir / "output"

        with patch.object(MetadataGenerator, "_find_package_directory") as mock_find:
            mock_find.return_value = self.package_dir

            generator = MetadataGenerator(
                project_path=self.project_path, output_dir=output_dir
            )

            generator.generate_sdk_manifest(include_complexity=False)

            # Read and validate manifest content
            manifest_path = output_dir / "sdk-manifest.json"
            with open(manifest_path) as f:
                manifest = json.load(f)

            # Check required fields
            assert "$schema" in manifest
            assert "sdk_version" in manifest
            assert "generated_at" in manifest
            assert "miri_version" in manifest
            assert "api_index" in manifest

            # Check that our test class and function are in the API index
            api_index = manifest["api_index"]
            assert "TestClass" in api_index
            assert "test_function" in api_index

            # Validate class structure
            test_class = api_index["TestClass"]
            assert test_class["type"] == "class"
            # `key_methods` is the schema's name for it, and what
            # MIRI-PY-031 and MIRI-PY-036 both read. We wrote `methods`
            # for four releases: schema-valid, because `api_component`
            # sets no `additionalProperties`, and invisible to every
            # consumer that walks the documented key.
            assert "key_methods" in test_class
            assert "test_method" in test_class["key_methods"]

    def test_generate_sdk_manifest_force_overwrite(self):
        """Test that force=True overwrites existing manifest."""
        output_dir = self.temp_dir / "output"
        output_dir.mkdir()
        manifest_path = output_dir / "sdk-manifest.json"

        # Create existing manifest
        manifest_path.write_text('{"old": "manifest"}')
        old_content = manifest_path.read_text()

        with patch.object(MetadataGenerator, "_find_package_directory") as mock_find:
            mock_find.return_value = self.package_dir

            generator = MetadataGenerator(
                project_path=self.project_path, output_dir=output_dir
            )

            generator.generate_sdk_manifest(include_complexity=False)

            # Content should be different (overwritten)
            new_content = manifest_path.read_text()
            assert new_content != old_content

            # Should be valid JSON with expected structure
            manifest = json.loads(new_content)
            assert "$schema" in manifest

    def test_generate_sdk_manifest_overwrites_a_stale_one(self):
        """An existing manifest is replaced, not kept.

        This asserted the opposite — "Content should be unchanged" —
        and passed for as long as the generator silently skipped three
        of its six documents. The plan says
        `sdk-manifest.json (always regenerated)`, and the run reads that
        same plan, so keeping a stale file made the preview describe
        work the run did not do.
        """
        output_dir = self.temp_dir / "output"
        output_dir.mkdir()
        manifest_path = output_dir / "sdk-manifest.json"

        # Create existing manifest
        original_content = '{"old": "manifest"}'
        manifest_path.write_text(original_content)

        with patch.object(MetadataGenerator, "_find_package_directory") as mock_find:
            mock_find.return_value = self.package_dir

            generator = MetadataGenerator(
                project_path=self.project_path, output_dir=output_dir
            )

            generator.generate_sdk_manifest(include_complexity=False)

            assert (
                manifest_path.read_text() != original_content
            ), "a stale manifest survived regeneration"
            import json

            regenerated = json.loads(manifest_path.read_text())
            assert "api_index" in regenerated
            assert "old" not in regenerated

    def test_generate_usage_patterns_creates_directory(self):
        """Test that generate_usage_patterns creates the output directory."""
        output_dir = self.temp_dir / "output"

        with patch.object(MetadataGenerator, "_find_package_directory") as mock_find:
            mock_find.return_value = self.package_dir

            generator = MetadataGenerator(
                project_path=self.project_path, output_dir=output_dir
            )

            # Output directory should not exist initially
            assert not output_dir.exists()

            # Generate usage patterns
            generator.generate_usage_patterns(include_complexity=False)

            # Output directory should now exist
            assert output_dir.exists()

            # Patterns file should exist
            patterns_path = output_dir / "usage-patterns.json"
            assert patterns_path.exists()

    def test_generate_usage_patterns_content(self):
        """Test the content of generated usage patterns."""
        output_dir = self.temp_dir / "output"

        with patch.object(MetadataGenerator, "_find_package_directory") as mock_find:
            mock_find.return_value = self.package_dir

            generator = MetadataGenerator(
                project_path=self.project_path, output_dir=output_dir
            )

            generator.generate_usage_patterns(include_complexity=False)

            # Read and validate patterns content
            patterns_path = output_dir / "usage-patterns.json"
            with open(patterns_path) as f:
                patterns = json.load(f)

            # Check required fields
            assert "$schema" in patterns
            assert "version" in patterns
            assert "generated_at" in patterns
            assert "patterns" in patterns
            assert "categories" in patterns

            # Patterns should be a list (might be empty if no examples)
            assert isinstance(patterns["patterns"], list)

            # Categories derive only from the patterns' own category
            # labels — no default categories are invented for empty input.
            categories = patterns["categories"]
            declared = {p.get("category", "general") for p in patterns["patterns"]}
            assert set(categories) == (declared if patterns["patterns"] else set())

    def test_generate_all_methods_work_together(self):
        """Test that all generation methods work together."""
        output_dir = self.temp_dir / "output"

        with patch.object(MetadataGenerator, "_find_package_directory") as mock_find:
            mock_find.return_value = self.package_dir

            generator = MetadataGenerator(
                project_path=self.project_path, output_dir=output_dir
            )

            # Generate all metadata
            result = generator.generate_all_metadata(include_complexity=False)

            # Check that all methods succeeded (or failed gracefully)
            assert isinstance(result, dict)
            assert "sdk-manifest.json" in result
            assert "usage-patterns.json" in result

            # All files should exist
            assert (output_dir / "sdk-manifest.json").exists()
            assert (output_dir / "usage-patterns.json").exists()

            # All files should contain valid JSON
            for filename in [
                "sdk-manifest.json",
                "usage-patterns.json",
            ]:
                with open(output_dir / filename) as f:
                    data = json.load(f)  # Should not raise exception
                    assert isinstance(data, dict)
                    assert "$schema" in data or "version" in data  # Basic validation

    @patch("builtins.print")
    def test_error_handling_in_generation_methods(self, mock_print):
        """Test error handling in generation methods."""
        output_dir = self.temp_dir / "output"

        with patch.object(MetadataGenerator, "_find_package_directory") as mock_find:
            mock_find.return_value = self.package_dir

            generator = MetadataGenerator(
                project_path=self.project_path, output_dir=output_dir
            )

            # Fail the write itself. Metadata is written atomically —
            # temporary file, fsync, rename — so patching builtins.open
            # no longer intercepts it; the double targets the helper every
            # write goes through instead.
            with (
                # Patched in `generation.documents`, where the writers
                # are looked up -- NOT in `generation.atomic`, where
                # they are defined. `documents` binds these names at
                # import; patching the defining module leaves that
                # binding alone and the double never takes effect.
                patch(
                    "miri_py.features.generate.engine.generation.documents.atomic_write_text",
                    side_effect=PermissionError("Access denied"),
                ),
                patch(
                    "miri_py.features.generate.engine.generation.documents.atomic_write_json",
                    side_effect=PermissionError("Access denied"),
                ),
            ):
                # This should not raise an exception but should print an error
                result = generator.generate_all_metadata()

                # All operations should fail but return False
                assert result["sdk-manifest.json"] is False
                assert result["usage-patterns.json"] is False


class TestPackageDirectoryResolution:
    """Round-4 S3-7: build metadata must not defeat package discovery."""

    def _project(self, tmp_path):
        """A src-layout project with an egg-info sibling (post-build state)."""
        project = tmp_path / "demo"
        (project / "src" / "demopkg").mkdir(parents=True)
        (project / "src" / "demopkg" / "__init__.py").write_text("")
        (project / "src" / "demopkg.egg-info").mkdir()
        (project / "pyproject.toml").write_text('[project]\nname="demopkg"\n')
        return project

    def test_egg_info_does_not_defeat_src_layout(self, tmp_path):
        """src/<pkg>.egg-info must not push metadata to src/agent-metadata."""
        project = self._project(tmp_path)
        generator = MetadataGenerator(project_path=project)
        assert generator.package_dir == project / "src" / "demopkg"
        assert generator.output_dir == (project / "src" / "demopkg" / "agent-metadata")

    def test_src_itself_is_never_the_package(self, tmp_path):
        """With no importable package under src/, resolution fails loudly."""
        project = tmp_path / "empty"
        (project / "src" / "notapkg.egg-info").mkdir(parents=True)
        with pytest.raises(ValueError, match="package directory"):
            MetadataGenerator(project_path=project)

    def test_string_output_dir_is_coerced(self, tmp_path):
        """Round-4 S3-6: a str output_dir must not crash path joins."""
        project = self._project(tmp_path)
        generator = MetadataGenerator(
            project_path=project, output_dir=str(tmp_path / "out")
        )
        assert generator.output_dir / "x.json" == tmp_path / "out" / "x.json"


class TestMigrationGuidePreservation:
    """Round-4 S3-8: regen preserves the guide but refreshes its stamp."""

    def test_hand_authored_guide_survives_regeneration(self, tmp_path):
        project = tmp_path / "demo"
        package = project / "src" / "demopkg"
        package.mkdir(parents=True)
        (package / "__init__.py").write_text('"""Demo."""\n')
        (package / "core.py").write_text(
            '"""Core."""\n\n\ndef fn() -> int:\n    """Answer.\n\n'
            '    Returns:\n        The answer.\n    """\n    return 1\n'
        )
        (project / "pyproject.toml").write_text(
            '[project]\nname="demopkg"\nversion="1.0.0"\n'
        )
        metadata_dir = package / "agent-metadata"
        metadata_dir.mkdir()
        guide_path = metadata_dir / "migration-guide.json"
        guide_path.write_text(
            json.dumps(
                {
                    "generated_at": "2020-01-01T00:00:00+00:00",
                    "hand_authored_note": "keep me",
                }
            )
        )

        generator = MetadataGenerator(project_path=project)
        results = generator.generate_all_metadata()

        assert results["migration-guide.json"] is True
        refreshed = json.loads(guide_path.read_text())
        assert refreshed["hand_authored_note"] == "keep me"
        assert refreshed["generated_at"] != "2020-01-01T00:00:00+00:00"


class TestPackageInfoAcrossPyprojectDialects:
    """Version detection must not depend on which table a project uses."""

    def _project(self, tmp_path, pyproject: str):
        """A src-layout project carrying the given pyproject."""
        project = tmp_path / "demo"
        (project / "src" / "demopkg").mkdir(parents=True)
        (project / "src" / "demopkg" / "__init__.py").write_text("")
        (project / "pyproject.toml").write_text(pyproject)
        return project

    def test_pep621_project_table(self, tmp_path):
        project = self._project(
            tmp_path,
            '[project]\nname = "demopkg"\nversion = "2.5.1"\n',
        )
        generator = MetadataGenerator(project_path=project)
        info = read_package_info(generator.package_dir, generator.project_path)
        assert info.name == "demopkg"
        assert info.version == "2.5.1"

    def test_poetry_table(self, tmp_path):
        """A Poetry project used to fall through to the 0.1.0 placeholder.

        The invented version then failed MIRI-PY-012/019 as a mismatch the
        author never made.
        """
        project = self._project(
            tmp_path,
            '[tool.poetry]\nname = "demopkg"\nversion = "0.10.7"\n',
        )
        generator = MetadataGenerator(project_path=project)
        info = read_package_info(generator.package_dir, generator.project_path)
        assert info.name == "demopkg"
        assert info.version == "0.10.7"

    def test_pep621_wins_when_both_are_present(self, tmp_path):
        """PEP 621 is the standard table; Poetry's is the fallback."""
        project = self._project(
            tmp_path,
            '[project]\nname = "demopkg"\nversion = "3.0.0"\n\n'
            '[tool.poetry]\nname = "other"\nversion = "1.0.0"\n',
        )
        generator = MetadataGenerator(project_path=project)
        info = read_package_info(generator.package_dir, generator.project_path)
        assert info.version == "3.0.0"


@pytest.mark.unit
class TestPackageInfoVersionIsPep440:
    """The generator must accept every version the checker accepts.

    `PackageInfo.version` carried a SemVer regex described as "semantic
    versioning" while MIRI-PY-003 parses PEP 440, so `miri generate`
    refused versions the linter would have passed — seven of ten valid
    versions tested, including CalVer and every pre/post/dev release.
    Reported by the standards team, who could not run the generator on
    their own package at all.
    """

    @pytest.mark.parametrize(
        "version",
        [
            "2.1",
            "2024.6",
            "1.0.0.post1",
            "1.0a1",
            "1.0.0.dev1",
            "1!2.0.0",
            "1.0.0rc1",
            "1.0.0",
            "1.2.3+local",
        ],
    )
    def test_valid_pep_440_versions_are_accepted(self, version: str) -> None:
        """Each of these parses under `packaging`, so each must be taken."""
        assert PackageInfo(name="demo", version=version).version == version

    def test_the_model_and_the_check_agree(self) -> None:
        """Both sides parse with the same function, so neither can drift."""
        for version in ("2024.6", "1.0a1", "1!2.0.0"):
            Version(version)
            PackageInfo(name="demo", version=version)

    def test_a_version_packaging_refuses_is_still_refused(self) -> None:
        """Widening to PEP 440 must not widen to anything at all."""
        with pytest.raises(ValidationError):
            PackageInfo(name="demo", version="not-a-version")


@pytest.mark.unit
class TestADescriptionMayNameItsPackage:
    """A description is refused only when the name is all it says.

    The rule looked for the name anywhere in the description, so a project
    described as "Requests is a simple, yet elegant, HTTP library." got no
    `sdk-manifest.json` and no `lifecycle.json`.
    """

    @pytest.mark.parametrize(
        ("name", "description"),
        [
            ("requests", "Requests is a simple, yet elegant, HTTP library."),
            ("rich", "Render rich text, tables and progress bars"),
            ("my-demo", "My Demo"),
            ("demo", "demonstrates the build"),
        ],
    )
    def test_a_description_that_says_more_is_accepted(
        self, name: str, description: str
    ) -> None:
        """The name may appear in it, as a word or inside one.

        Args:
            name: The package's name.
            description: What its pyproject says it is.
        """
        package = PackageInfo(name=name, version="1.0", description=description)
        assert package.description == description

    @pytest.mark.parametrize("description", ["my-demo", "My-Demo.", "  MY-DEMO  "])
    def test_the_name_alone_is_refused(self, description: str) -> None:
        """Case, outer spaces and a full stop do not make it say more.

        Args:
            description: The name, written another way.
        """
        with pytest.raises(ValidationError, match="only repeats the package name"):
            PackageInfo(name="my-demo", version="1.0", description=description)

    def test_generate_writes_the_manifest(self, tmp_path: Path) -> None:
        """The whole path works for a project whose description names it.

        Args:
            tmp_path: Holds the project.
        """
        package = tmp_path / "src" / "demo"
        package.mkdir(parents=True)
        (package / "__init__.py").write_text('"""Greets people."""\n')
        (tmp_path / "pyproject.toml").write_text(
            '[project]\nname = "demo"\nversion = "1.0"\n'
            'description = "Demo greets people."\n'
        )
        generator = MetadataGenerator(tmp_path)
        generator.generate_sdk_manifest()
        manifest = json.loads((generator.output_dir / "sdk-manifest.json").read_text())
        assert manifest["sdk_version"] == "1.0"


@pytest.mark.unit
class TestTheGeneratorRefusesVacuousPatterns:
    """A generator must not manufacture the artifact its linter rejects.

    `miri generate` wrote `patterns: []` when it could extract nothing,
    which is the exact shape MIRI-PY-008 clause 4 fires on — the vacuous
    document this project proposed to the committee and the standard
    adopted. The file looked generated and failed the next `miri score`.
    Reported by the standards team.
    """

    def test_a_package_with_no_examples_is_refused_not_emptied(
        self, tmp_path: Path
    ) -> None:
        """The refusal names what to do; an empty array named nothing."""
        project = tmp_path / "proj"
        package = project / "nothing_here"
        package.mkdir(parents=True)
        (project / "pyproject.toml").write_text(
            '[project]\nname = "nothing-here"\nversion = "1.0.0"\n'
        )
        (package / "__init__.py").write_text('"""No examples here."""\n')

        generator = MetadataGenerator(project_path=project, output_dir=tmp_path / "out")
        with pytest.raises(ValueError, match="no usage patterns could be extracted"):
            generator.generate_usage_patterns()

        assert not (
            tmp_path / "out" / "usage-patterns.json"
        ).exists(), "a refused document must not be left on disk"
