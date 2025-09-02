"""Unit tests for ProfileLoader functionality."""

import json
from pathlib import Path
from typing import Any, Dict, List
from unittest.mock import Mock, mock_open, patch

import pytest

from miri_py.linter.models.results import ValidationProfile
from miri_py.linter.rules.models import Rule
from miri_py.linter.rules.profile_loader import ProfileLoader
from miri_py.linter.rules.registry import RuleRegistry


class TestProfileLoader:
    """Test suite for ProfileLoader class."""

    @pytest.fixture
    def registry(self) -> RuleRegistry:
        """Create a rule registry with sample rules."""
        registry = RuleRegistry()

        # Add sample rules
        rules = [
            Rule(
                code="FILE-001",
                name="README Required",
                category="files",
                severity="error",
                applies_to=["wheel", "source"],
                tags=["files", "documentation"],
                short_message="Package must have README",
                long_message="Every package should include a README file",
                enabled=True,
                configurable=True,
                auto_fixable=False,
                validator_class="FileValidator",
                validator_config={},
            ),
            Rule(
                code="WHL-001",
                name="Valid ZIP Structure",
                category="wheel",
                severity="critical",
                applies_to=["wheel"],
                tags=["wheel", "structure"],
                short_message="Wheel must be valid ZIP",
                long_message="Wheel files must be valid ZIP archives",
                enabled=True,
                configurable=False,
                auto_fixable=False,
                validator_class="WheelValidator",
                validator_config={},
            ),
            Rule(
                code="MIRI-001",
                name="MIRI Manifest",
                category="miri-metadata",
                severity="error",
                applies_to=["wheel", "source"],
                tags=["miri", "metadata"],
                short_message="MIRI manifest required",
                long_message="Package should include sdk-manifest.json",
                enabled=True,
                configurable=True,
                auto_fixable=True,
                validator_class="MiriValidator",
                validator_config={},
            ),
        ]

        for rule in rules:
            registry.register_rule(rule)

        return registry

    @pytest.fixture
    def loader(self, registry: RuleRegistry) -> ProfileLoader:
        """Create a ProfileLoader instance."""
        return ProfileLoader(registry)

    @pytest.fixture
    def sample_profile_data(self) -> Dict[str, Any]:
        """Create sample profile data."""
        return {
            "name": "Test Profile",
            "description": "Profile for testing",
            "version": "1.0.0",
            "applies_to": ["wheel"],
            "rule_codes": ["FILE-001", "WHL-001"],
            "categories": ["files", "wheel"],
            "tags": [],  # No tag filtering since we specify exact rule codes
        }

    @pytest.fixture
    def sample_new_format_profile_data(self) -> Dict[str, Any]:
        """Create sample profile data in new format."""
        return {
            "metadata": {
                "name": "New Format Profile",
                "description": "Profile in new format",
                "version": "1.0.0",
            },
            "profile": {
                "applies_to": ["wheel"],
                "enabled_rules": ["FILE-001", "WHL-001"],
                "categories": ["files", "wheel"],
                "tags": ["test"],
            },
        }

    def test_load_profile_from_file_old_format(
        self, loader: ProfileLoader, tmp_path: Path, sample_profile_data: Dict[str, Any]
    ) -> None:
        """Test loading profile from file in old format."""
        profile_file = tmp_path / "test_profile.json"
        profile_file.write_text(json.dumps(sample_profile_data, indent=2))

        profile = loader.load_profile_from_file(profile_file)

        assert isinstance(profile, ValidationProfile)
        assert profile.name == "Test Profile"
        assert profile.description == "Profile for testing"
        assert profile.version == "1.0.0"
        assert "wheel" in profile.applies_to
        assert "FILE-001" in profile.rule_codes
        assert "WHL-001" in profile.rule_codes
        assert "files" in profile.categories
        assert "wheel" in profile.categories

    def test_load_profile_from_file_new_format(
        self,
        loader: ProfileLoader,
        tmp_path: Path,
        sample_new_format_profile_data: Dict[str, Any],
    ) -> None:
        """Test loading profile from file in new format."""
        profile_file = tmp_path / "test_profile.json"
        profile_file.write_text(json.dumps(sample_new_format_profile_data, indent=2))

        profile = loader.load_profile_from_file(profile_file)

        assert isinstance(profile, ValidationProfile)
        assert profile.name == "New Format Profile"
        assert profile.description == "Profile in new format"
        assert profile.version == "1.0.0"
        assert "wheel" in profile.applies_to
        assert "FILE-001" in profile.rule_codes
        assert "WHL-001" in profile.rule_codes

    def test_load_profile_from_file_not_found(self, loader: ProfileLoader) -> None:
        """Test loading profile from non-existent file."""
        with pytest.raises(FileNotFoundError):
            loader.load_profile_from_file(Path("nonexistent.json"))

    def test_load_profile_from_file_invalid_json(
        self, loader: ProfileLoader, tmp_path: Path
    ) -> None:
        """Test loading profile from file with invalid JSON."""
        profile_file = tmp_path / "invalid.json"
        profile_file.write_text("invalid json content")

        with pytest.raises(ValueError, match="Invalid profile format"):
            loader.load_profile_from_file(profile_file)

    def test_load_profile_from_file_missing_required_fields(
        self, loader: ProfileLoader, tmp_path: Path
    ) -> None:
        """Test loading profile with missing required fields."""
        incomplete_data = {"name": "Incomplete Profile"}  # Missing required fields
        profile_file = tmp_path / "incomplete.json"
        profile_file.write_text(json.dumps(incomplete_data, indent=2))

        with pytest.raises(ValueError, match="Invalid profile format"):
            loader.load_profile_from_file(profile_file)

    @patch("pathlib.Path.glob")
    @patch.object(ProfileLoader, "load_profile_from_file")
    def test_load_built_in_profiles_success(
        self,
        mock_load_file: Mock,
        mock_glob: Mock,
        loader: ProfileLoader,
        sample_profile_data: Dict[str, Any],
    ) -> None:
        """Test successful loading of built-in profiles."""
        # Mock file discovery
        mock_files = [Path("profile1.json"), Path("profile2.json")]
        mock_glob.return_value = mock_files

        # Create different profiles to avoid duplicate names
        profile1 = ValidationProfile(**sample_profile_data)
        profile2_data = sample_profile_data.copy()
        profile2_data["name"] = "Test Profile 2"
        profile2 = ValidationProfile(**profile2_data)

        # Mock profile loading
        mock_load_file.side_effect = [profile1, profile2]

        loader.load_built_in_profiles()

        # Should call load_profile_from_file for each discovered file
        assert mock_load_file.call_count == len(mock_files)
        assert len(loader.profiles) == len(mock_files)

    @patch("pathlib.Path.glob")
    @patch.object(ProfileLoader, "load_profile_from_file")
    def test_load_built_in_profiles_with_failures(
        self, mock_load_file: Mock, mock_glob: Mock, loader: ProfileLoader
    ) -> None:
        """Test loading built-in profiles with some failures."""
        mock_files = [Path("profile1.json"), Path("profile2.json")]
        mock_glob.return_value = mock_files

        # First file succeeds, second fails
        mock_load_file.side_effect = [
            Mock(),  # Success
            Exception("Load error"),  # Failure
        ]

        # Should not raise exception, just log errors
        loader.load_built_in_profiles()

        assert mock_load_file.call_count == len(mock_files)
        assert len(loader.profiles) == 1  # Only successful profile

    def test_get_profile_existing(
        self, loader: ProfileLoader, sample_profile_data: Dict[str, Any]
    ) -> None:
        """Test retrieving an existing profile."""
        profile = ValidationProfile(**sample_profile_data)
        loader.profiles[profile.name] = profile

        retrieved_profile = loader.get_profile(profile.name)
        assert retrieved_profile == profile

    def test_get_profile_nonexistent(self, loader: ProfileLoader) -> None:
        """Test retrieving a non-existent profile."""
        retrieved_profile = loader.get_profile("Nonexistent Profile")
        assert retrieved_profile is None

    def test_get_rules_for_profile_success(
        self, loader: ProfileLoader, sample_profile_data: Dict[str, Any]
    ) -> None:
        """Test getting rules for a valid profile."""
        profile = ValidationProfile(**sample_profile_data)
        loader.profiles[profile.name] = profile

        rules = loader.get_rules_for_profile(profile.name, "wheel")

        assert len(rules) == 2  # FILE-001 and WHL-001
        rule_codes = {rule.code for rule in rules}
        assert "FILE-001" in rule_codes
        assert "WHL-001" in rule_codes

    def test_get_rules_for_profile_not_found(self, loader: ProfileLoader) -> None:
        """Test getting rules for non-existent profile."""
        with pytest.raises(ValueError, match="Profile not found"):
            loader.get_rules_for_profile("Nonexistent Profile", "wheel")

    def test_get_rules_for_profile_wrong_package_type(
        self, loader: ProfileLoader, sample_profile_data: Dict[str, Any]
    ) -> None:
        """Test getting rules for profile with wrong package type."""
        profile = ValidationProfile(**sample_profile_data)
        loader.profiles[profile.name] = profile

        with pytest.raises(ValueError, match="does not apply to package type"):
            loader.get_rules_for_profile(profile.name, "installed")

    def test_filter_rules_by_criteria_categories(self, loader: ProfileLoader) -> None:
        """Test filtering rules by categories."""
        rules = loader.filter_rules_by_criteria(categories=["files"])

        assert len(rules) == 1
        assert rules[0].code == "FILE-001"

    def test_filter_rules_by_criteria_package_type(self, loader: ProfileLoader) -> None:
        """Test filtering rules by package type."""
        rules = loader.filter_rules_by_criteria(package_type="wheel")

        assert len(rules) == 3  # All rules apply to wheel

        rules = loader.filter_rules_by_criteria(package_type="source")
        assert len(rules) == 2  # FILE-001 and MIRI-001 apply to source

    def test_filter_rules_by_criteria_rule_codes(self, loader: ProfileLoader) -> None:
        """Test filtering rules by specific rule codes."""
        rules = loader.filter_rules_by_criteria(rule_codes=["FILE-001", "WHL-001"])

        assert len(rules) == 2
        rule_codes = {rule.code for rule in rules}
        assert rule_codes == {"FILE-001", "WHL-001"}

    def test_filter_rules_by_criteria_tags(self, loader: ProfileLoader) -> None:
        """Test filtering rules by tags."""
        rules = loader.filter_rules_by_criteria(tags=["files"])

        assert len(rules) == 1
        assert rules[0].code == "FILE-001"

    def test_filter_rules_by_criteria_severity_levels(
        self, loader: ProfileLoader
    ) -> None:
        """Test filtering rules by severity levels."""
        rules = loader.filter_rules_by_criteria(severity_levels=["critical"])

        assert len(rules) == 1
        assert rules[0].code == "WHL-001"

    def test_filter_rules_by_criteria_enabled_only(self, loader: ProfileLoader) -> None:
        """Test filtering with enabled_only parameter."""
        # Add a disabled rule
        disabled_rule = Rule(
            code="DISABLED-001",
            name="Disabled Rule",
            category="testing",
            severity="info",
            applies_to=["wheel"],
            tags=["test"],
            short_message="Disabled rule",
            long_message="This rule is disabled",
            enabled=False,  # Disabled
            configurable=True,
            auto_fixable=False,
            validator_class="TestValidator",
            validator_config={},
        )
        loader.rule_registry.register_rule(disabled_rule)

        # Filter enabled only
        enabled_rules = loader.filter_rules_by_criteria(enabled_only=True)
        assert len(enabled_rules) == 3  # Original 3 enabled rules

        # Include disabled
        all_rules = loader.filter_rules_by_criteria(enabled_only=False)
        assert len(all_rules) == 4  # Including disabled rule

    def test_filter_rules_by_criteria_multiple_filters(
        self, loader: ProfileLoader
    ) -> None:
        """Test filtering with multiple criteria combined."""
        rules = loader.filter_rules_by_criteria(
            package_type="wheel", categories=["files"], severity_levels=["error"]
        )

        assert len(rules) == 1
        assert rules[0].code == "FILE-001"

    def test_create_custom_profile(self, loader: ProfileLoader) -> None:
        """Test creating a custom profile."""
        profile = loader.create_custom_profile(
            name="Custom Test Profile",
            description="A custom profile for testing",
            package_type="wheel",
            rule_codes=["FILE-001", "WHL-001"],
            categories=["files", "wheel"],
            tags=["custom"],
        )

        assert isinstance(profile, ValidationProfile)
        assert profile.name == "Custom Test Profile"
        assert profile.description == "A custom profile for testing"
        assert "wheel" in profile.applies_to
        assert "FILE-001" in profile.rule_codes
        assert "WHL-001" in profile.rule_codes
        assert "custom" in profile.tags

        # Should be stored in profiles
        assert profile.name in loader.profiles

    def test_get_available_profiles_all(
        self, loader: ProfileLoader, sample_profile_data: Dict[str, Any]
    ) -> None:
        """Test getting all available profiles."""
        profile1 = ValidationProfile(**sample_profile_data)
        profile2_data = sample_profile_data.copy()
        profile2_data["name"] = "Another Profile"
        profile2 = ValidationProfile(**profile2_data)

        loader.profiles[profile1.name] = profile1
        loader.profiles[profile2.name] = profile2

        available = loader.get_available_profiles()
        assert len(available) == 2
        assert profile1.name in available
        assert profile2.name in available

    def test_get_available_profiles_filtered_by_package_type(
        self, loader: ProfileLoader, sample_profile_data: Dict[str, Any]
    ) -> None:
        """Test getting profiles filtered by package type."""
        # Profile that applies to wheel
        wheel_profile_data = sample_profile_data.copy()
        wheel_profile_data["name"] = "Wheel Profile"
        wheel_profile_data["applies_to"] = ["wheel"]
        wheel_profile = ValidationProfile(**wheel_profile_data)

        # Profile that applies to source
        source_profile_data = sample_profile_data.copy()
        source_profile_data["name"] = "Source Profile"
        source_profile_data["applies_to"] = ["source"]
        source_profile = ValidationProfile(**source_profile_data)

        loader.profiles[wheel_profile.name] = wheel_profile
        loader.profiles[source_profile.name] = source_profile

        # Filter by wheel
        wheel_profiles = loader.get_available_profiles("wheel")
        assert len(wheel_profiles) == 1
        assert "Wheel Profile" in wheel_profiles

        # Filter by source
        source_profiles = loader.get_available_profiles("source")
        assert len(source_profiles) == 1
        assert "Source Profile" in source_profiles


class TestProfileLoaderIntegration:
    """Integration tests for ProfileLoader with real files."""

    @pytest.fixture
    def temp_profiles_dir(self, tmp_path: Path) -> Path:
        """Create a temporary profiles directory with test profiles."""
        profiles_dir = tmp_path / "profiles"
        profiles_dir.mkdir()

        # Create basic profile
        basic_profile = {
            "name": "Basic Compliance",
            "description": "Basic package compliance rules",
            "version": "1.0.0",
            "applies_to": ["wheel", "source"],
            "rule_codes": ["FILE-001"],
            "categories": ["files"],
            "tags": [],  # No tag filtering since we specify exact rule codes
        }
        (profiles_dir / "basic.json").write_text(json.dumps(basic_profile, indent=2))

        # Create wheel profile
        wheel_profile = {
            "name": "Wheel Compliance",
            "description": "Wheel-specific compliance rules",
            "version": "1.0.0",
            "applies_to": ["wheel"],
            "rule_codes": ["WHL-001"],
            "categories": ["wheel"],
            "tags": [],  # No tag filtering since we specify exact rule codes
        }
        (profiles_dir / "wheel.json").write_text(json.dumps(wheel_profile, indent=2))

        return profiles_dir

    def test_end_to_end_profile_loading(self, temp_profiles_dir: Path) -> None:
        """Test complete profile loading workflow."""
        registry = RuleRegistry()

        # Add required rules
        registry.register_rule(
            Rule(
                code="FILE-001",
                name="README Required",
                category="files",
                severity="error",
                applies_to=["wheel", "source"],
                tags=["files"],
                short_message="README required",
                long_message="Package must have README",
                enabled=True,
                configurable=True,
                auto_fixable=False,
                validator_class="TestValidator",
                validator_config={},
            )
        )

        registry.register_rule(
            Rule(
                code="WHL-001",
                name="Valid ZIP",
                category="wheel",
                severity="critical",
                applies_to=["wheel"],
                tags=["wheel"],
                short_message="Valid ZIP required",
                long_message="Wheel must be valid ZIP",
                enabled=True,
                configurable=False,
                auto_fixable=False,
                validator_class="TestValidator",
                validator_config={},
            )
        )

        # Create loader with custom profiles directory
        loader = ProfileLoader(registry)

        # Manually load profiles from our test directory
        for profile_file in temp_profiles_dir.glob("*.json"):
            profile = loader.load_profile_from_file(profile_file)
            loader.profiles[profile.name] = profile

        # Test profile availability
        available_profiles = loader.get_available_profiles()
        assert len(available_profiles) == 2
        assert "Basic Compliance" in available_profiles
        assert "Wheel Compliance" in available_profiles

        # Test getting rules for profile
        basic_rules = loader.get_rules_for_profile("Basic Compliance", "wheel")
        assert len(basic_rules) == 1
        assert basic_rules[0].code == "FILE-001"

        wheel_rules = loader.get_rules_for_profile("Wheel Compliance", "wheel")
        assert len(wheel_rules) == 1
        assert wheel_rules[0].code == "WHL-001"
