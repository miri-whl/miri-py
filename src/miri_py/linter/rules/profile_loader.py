"""Validation profile loader for the MIRI linter.

This module provides functionality to load and apply validation profiles
that define specific sets of rules for different validation contexts.
"""

import json
import logging
from pathlib import Path
from typing import Dict, List, Optional, Set

from ..models.results import ValidationProfile
from .models import Rule
from .registry import RuleRegistry

logger = logging.getLogger(__name__)


class ProfileLoader:
    """Loads and manages validation profiles for rule execution."""

    def __init__(self, rule_registry: RuleRegistry):
        """Initialize profile loader.

        Args:
            rule_registry: Rule registry to filter rules from
        """
        self.rule_registry = rule_registry
        self.profiles: Dict[str, ValidationProfile] = {}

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
            with open(profile_path, "r", encoding="utf-8") as f:
                data = json.load(f)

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

    def get_profile(self, name: str) -> Optional[ValidationProfile]:
        """Get a profile by name.

        Args:
            name: Profile name

        Returns:
            Profile if found, None otherwise
        """
        return self.profiles.get(name)

    def get_rules_for_profile(self, profile_name: str, package_type: str) -> List[Rule]:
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

        if package_type not in profile.applies_to:
            raise ValueError(
                f"Profile '{profile_name}' does not apply to package type '{package_type}'"
            )

        # Start with all enabled rules
        all_rules = self.rule_registry.get_enabled_rules()

        # Filter by profile criteria
        filtered_rules = []

        for rule in all_rules:
            # Check if rule applies to package type
            if package_type not in rule.applies_to:
                continue

            # Check if rule is in profile's specific rule codes
            if profile.rule_codes and rule.code not in profile.rule_codes:
                continue

            # Check if rule category is in profile categories
            if profile.categories and rule.category not in profile.categories:
                continue

            # Check if rule has any of the profile tags
            if profile.tags and not any(tag in rule.tags for tag in profile.tags):
                continue

            filtered_rules.append(rule)

        return filtered_rules

    def get_available_profiles(self, package_type: Optional[str] = None) -> List[str]:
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
