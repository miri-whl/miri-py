"""Validation profile loader for the MIRI linter.

This module provides functionality to load and apply validation profiles
that define specific sets of rules for different validation contexts.
"""

import logging
from pathlib import Path

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, ValidationError

from ..models.results import ValidationProfile
from .models import Rule
from .registry import RuleRegistry

logger = logging.getLogger(__name__)


class ProfileIdentity(BaseModel):
    """What a profile calls itself.

    Attributes:
        name: The profile's name.
        description: What it selects, in prose.
        version: Its version.
    """

    model_config = ConfigDict(extra="allow")

    # Required, because `ValidationProfile` requires them. Defaulting
    # these to "" would let an incomplete profile load with blanks
    # instead of being rejected, which is what
    # `test_load_profile_from_file_missing_required_fields` guards.
    name: str
    description: str
    version: str


class ProfileBody(BaseModel):
    """Which rules a profile selects.

    Attributes:
        applies_to: The package types it covers.
        rule_codes: The rules it enables. The two shipped file formats
            name this differently — `rule_codes` in the flat one,
            `enabled_rules` in the nested one — which is why the loader
            had two branches reading two keys for one thing.
        categories: The rule categories it enables.
        tags: The rule tags it enables.
        target_score: The score the profile aims at. Declared by every
            nested profile with a real value (80, 85, 95) and read by
            nothing — `ValidationProfile` declares the field and the
            loader never filled it. Carried through now; still nothing
            reads it.
    """

    model_config = ConfigDict(extra="allow")

    # Required for the same reason as the identity fields above.
    applies_to: list[str]
    rule_codes: list[str] = Field(
        default_factory=list,
        validation_alias=AliasChoices("rule_codes", "enabled_rules"),
    )
    categories: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    target_score: float | None = None


class ProfileDocument(BaseModel):
    """A profile file, in either shipped format.

    The nested format puts identity under `metadata` and selection under
    `profile`; the flat format puts both at the top level. `extra="allow"`
    keeps `disabled_rules` and `rule_overrides`, which every nested
    profile declares and nothing reads.

    Attributes:
        metadata: The nested format's identity block.
        profile: The nested format's selection block.
    """

    model_config = ConfigDict(extra="allow")

    metadata: ProfileIdentity | None = None
    profile: ProfileBody | None = None

    def as_profile(self) -> ValidationProfile:
        """This document as the profile the registry uses.

        Returns:
            The profile, read from whichever format the file used.
        """
        identity = self.metadata or ProfileIdentity.model_validate(
            self.model_extra or {}
        )
        body = self.profile or ProfileBody.model_validate(self.model_extra or {})

        return ValidationProfile(
            name=identity.name,
            description=identity.description,
            version=identity.version,
            applies_to=body.applies_to,
            rule_codes=body.rule_codes,
            categories=body.categories,
            tags=body.tags,
            target_score=body.target_score,
        )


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
        """Load one profile from its JSON file.

        Two file formats ship, and the loader read each with its own
        branch and its own string keys — `enabled_rules` in one,
        `rule_codes` in the other, for the same thing. `ProfileDocument`
        reads both as one shape.

        Args:
            profile_path: The file to read.

        Returns:
            The profile.

        Raises:
            FileNotFoundError: If profile file doesn't exist.
            ValueError: If profile format is invalid.
        """
        if not profile_path.exists():
            raise FileNotFoundError(f"Profile file not found: {profile_path}")

        try:
            document = ProfileDocument.model_validate_json(
                profile_path.read_text(encoding="utf-8")
            )
            # Inside the try: a document that parses but names no
            # description, version or applies_to fails here rather than
            # at `model_validate_json`, and the caller is promised one
            # error for "this file is not a profile".
            return document.as_profile()
        except (OSError, UnicodeDecodeError, ValidationError) as error:
            raise ValueError(
                f"Invalid profile format in {profile_path}: {error}"
            ) from error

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
