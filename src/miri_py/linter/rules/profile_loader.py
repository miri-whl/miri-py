"""Validation profile loader for the MIRI linter.

This module provides functionality to load and apply validation profiles
that define specific sets of rules for different validation contexts.
"""

import json
import logging
from pathlib import Path

from ..models.results import ValidationProfile
from .models import Rule
from .registry import RuleRegistry

logger = logging.getLogger(__name__)


class ProfileLoader:
    """Loads and manages validation profiles for rule execution."""

    def __init__(self, rule_registry: RuleRegistry) -> None:
        """Initialize profile loader.

        Args:
            rule_registry: Rule registry to filter rules from
        """
        self.rule_registry = rule_registry
        self.profiles: dict[str, ValidationProfile] = {}

    def load_profile_from_file(self, profile_path: Path) -> ValidationProfile:
        """Load a validation profile from JSON file.

        Args:
            profile_path: Path to profile JSON file

        Returns:
            Loaded validation profile

        Raises:
            FileNotFoundError: If profile file doesn't exist
            ValueError: If profile format is invalid
        """
        if not profile_path.exists():
            raise FileNotFoundError(f"Profile file not found: {profile_path}")

        try:
            with open(profile_path, encoding="utf-8") as f:
                data = json.load(f)

            # Handle both old and new profile formats
            if "metadata" in data and "profile" in data:
                # New format with metadata and profile sections
                metadata = data["metadata"]
                profile_data = data["profile"]
                profile = ValidationProfile(
                    name=metadata["name"],
                    description=metadata["description"],
                    version=metadata["version"],
                    applies_to=profile_data["applies_to"],
                    rule_codes=profile_data.get("enabled_rules", []),
                    categories=profile_data.get("categories", []),
                    tags=profile_data.get("tags", []),
                )
            else:
                # Old format - direct structure
                profile = ValidationProfile(
                    name=data["name"],
                    description=data["description"],
                    version=data["version"],
                    applies_to=data["applies_to"],
                    rule_codes=data.get("rule_codes", []),
                    categories=data.get("categories", []),
                    tags=data.get("tags", []),
                )

            return profile

        except (json.JSONDecodeError, KeyError) as e:
            raise ValueError(f"Invalid profile format in {profile_path}: {e}")

    def load_built_in_profiles(self) -> None:
        """Load all built-in validation profiles."""
        profiles_dir = Path(__file__).parent / "profiles"

        if not profiles_dir.exists():
            logger.warning("Built-in profiles directory not found")
            return

        for profile_file in profiles_dir.glob("*.json"):
            try:
                profile = self.load_profile_from_file(profile_file)
                self.profiles[profile.name] = profile
                logger.debug(f"Loaded profile: {profile.name}")
            except Exception as e:
                logger.error(f"Failed to load profile {profile_file}: {e}")

    def get_profile(self, name: str) -> ValidationProfile | None:
        """Get a profile by name.

        Args:
            name: Profile name

        Returns:
            Profile if found, None otherwise
        """
        return self.profiles.get(name)

    def get_rules_for_profile(self, profile_name: str, package_type: str) -> list[Rule]:
        """Get rules for a specific validation profile.

        Args:
            profile_name: Name of validation profile
            package_type: Type of package being validated

        Returns:
            List of rules for the profile

        Raises:
            ValueError: If profile not found or doesn't apply to package type
        """
        profile = self.get_profile(profile_name)
        if not profile:
            raise ValueError(f"Profile not found: {profile_name}")

        # `package_type not in profile.applies_to` was the profile's own
        # rule, decided at the call site.
        if not profile.applies_to_package_type(package_type):
            raise ValueError(
                f"Profile '{profile_name}' does not apply to package type "
                f"'{package_type}'"
            )

        return self.filter_rules_by_criteria(
            package_type=package_type,
            rule_codes=profile.rule_codes,
            categories=profile.categories,
            tags=profile.tags,
        )

    def filter_rules_by_criteria(
        self,
        package_type: str | None = None,
        rule_codes: list[str] | None = None,
        categories: list[str] | None = None,
        tags: list[str] | None = None,
        severity_levels: list[str] | None = None,
        enabled_only: bool = True,
    ) -> list[Rule]:
        """Filter rules based on multiple criteria.

        Args:
            package_type: Type of package being validated
            rule_codes: Specific rule codes to include
            categories: Rule categories to include
            tags: Rule tags to include (any match)
            severity_levels: Severity levels to include
            enabled_only: Only include enabled rules

        Returns:
            List of filtered rules
        """
        # Start with all rules (enabled or all)
        if enabled_only:
            all_rules = self.rule_registry.get_enabled_rules()
        else:
            all_rules = list(self.rule_registry._rules.values())

        filtered_rules = []

        for rule in all_rules:
            # Check if rule applies to package type
            if package_type and package_type not in rule.applies_to:
                continue

            # Check if rule is in specific rule codes
            if rule_codes and rule.code not in rule_codes:
                continue

            # Check if rule category is in specified categories
            if categories and rule.category not in categories:
                continue

            # Check if rule has any of the specified tags
            if tags and not any(tag in rule.tags for tag in tags):
                continue

            # Check if rule severity is in specified levels
            if severity_levels and rule.severity not in severity_levels:
                continue

            filtered_rules.append(rule)
        return filtered_rules

    def create_custom_profile(
        self,
        name: str,
        description: str = "",
        package_type: str = "wheel",
        rule_codes: list[str] | None = None,
        categories: list[str] | None = None,
        tags: list[str] | None = None,
    ) -> ValidationProfile:
        """Create a custom validation profile.

        Args:
            name: Profile name
            description: Profile description
            package_type: Package type the profile applies to
            rule_codes: Specific rule codes to include
            categories: Rule categories to include
            tags: Rule tags to include

        Returns:
            Custom validation profile
        """
        profile = ValidationProfile(
            name=name,
            description=description or f"Custom profile: {name}",
            version="1.0.0",
            applies_to=[package_type],
            rule_codes=rule_codes or [],
            categories=categories or [],
            tags=tags or [],
        )

        self.profiles[name] = profile
        return profile

    def get_available_profiles(self, package_type: str | None = None) -> list[str]:
        """Get list of available profile names.

        Args:
            package_type: Optional package type to filter by

        Returns:
            List of profile names
        """
        if package_type is None:
            return list(self.profiles.keys())

        return [
            name
            for name, profile in self.profiles.items()
            if package_type in profile.applies_to
        ]
