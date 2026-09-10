"""Rule loader for loading rules from JSON files and directories.

Provides functionality to load rule definitions from various sources
including JSON files, directories, and built-in rule sets.
"""

import json
import logging
from pathlib import Path
from typing import Final

from .location import builtin_definitions_dir
from .models import Rule, RuleSet
from .registry import RuleRegistry
from .schema_validator import RuleSchemaValidator

# Rule definitions are JSON.
RULE_FILE_PATTERN: Final[str] = "*.json"

# A custom rule file holding a whole set names itself so.
RULE_SET_FILENAME_PREFIX: Final[str] = "ruleset_"

# Where custom rules are looked for, in order.
MIRI_CONFIG_DIR: Final[str] = ".miri"
RULES_DIR_NAME: Final[str] = "rules"
SYSTEM_RULES_DIR: Final[Path] = Path("/etc/miri/rules")


def _custom_rule_locations() -> tuple[Path, ...]:
    """Where custom rules are looked for, in order.

    A function rather than a constant because two of the three are
    resolved against the current directory and the user's home, and a
    module-level constant would fix them at import time.

    Returns:
        The directories to search.
    """
    return (
        Path.cwd() / MIRI_CONFIG_DIR / RULES_DIR_NAME,
        Path.home() / MIRI_CONFIG_DIR / RULES_DIR_NAME,
        SYSTEM_RULES_DIR,
    )


class RuleLoader:
    """Loads validation rules from various sources.

    Supports loading rules from:
    - Individual JSON files
    - Directories containing rule files
    - Built-in rule definitions
    """

    def __init__(self, registry: RuleRegistry, validate_schema: bool = True) -> None:
        """Initialize the rule loader.

        Args:
            registry: Rule registry to load rules into
            validate_schema: Whether to validate rule files against JSON schema
        """
        self.registry = registry
        self.logger = logging.getLogger(__name__)
        self.validate_schema = validate_schema

        # Initialize schema validator if requested
        self.schema_validator = None
        if validate_schema:
            self.schema_validator = RuleSchemaValidator()
            if not self.schema_validator.is_available():
                self.logger.warning(
                    "Schema validation requested but not available. "
                    "Install jsonschema: pip install jsonschema"
                )
                self.validate_schema = False

    def load_rule_from_file(self, file_path: Path) -> Rule:
        """Load a single rule from a JSON file.

        Args:
            file_path: Path to JSON file containing rule definition

        Returns:
            Loaded rule

        Raises:
            FileNotFoundError: If file doesn't exist
            ValueError: If file contains invalid JSON or rule definition
        """
        if not file_path.exists():
            raise FileNotFoundError(f"Rule file not found: {file_path}")

        try:
            with open(file_path, encoding="utf-8") as f:
                rule_data = json.load(f)

            rule = Rule(**rule_data)
            self.logger.debug(f"Loaded rule {rule.code} from {file_path}")
            return rule

        except json.JSONDecodeError as e:
            raise ValueError(f"Invalid JSON in rule file {file_path}: {e}")
        except Exception as e:
            raise ValueError(f"Invalid rule definition in {file_path}: {e}")

    def load_rule_set_from_file(self, file_path: Path) -> RuleSet:
        """Load a rule set from a JSON file.

        Args:
            file_path: Path to JSON file containing rule set definition

        Returns:
            Loaded rule set

        Raises:
            FileNotFoundError: If file doesn't exist
            ValueError: If file contains invalid JSON or rule set definition
        """
        if not file_path.exists():
            raise FileNotFoundError(f"Rule set file not found: {file_path}")

        # Validate against schema if enabled
        if self.validate_schema and self.schema_validator:
            is_valid, errors = self.schema_validator.validate_rule_file(file_path)
            if not is_valid:
                error_msg = f"Schema validation failed for {file_path}:\n" + "\n".join(
                    errors
                )
                raise ValueError(error_msg)

        try:
            with open(file_path, encoding="utf-8") as f:
                rule_set_data = json.load(f)

            rule_set = RuleSet(**rule_set_data)
            self.logger.info(f"Loaded rule set '{rule_set.name}' from {file_path}")
            return rule_set

        except json.JSONDecodeError as e:
            raise ValueError(f"Invalid JSON in rule set file {file_path}: {e}")
        except Exception as e:
            raise ValueError(f"Invalid rule set definition in {file_path}: {e}")

    def load_rules_from_directory(
        self, directory: Path, pattern: str = "*.json", recursive: bool = True
    ) -> list[Rule]:
        """Load all rules from a directory.

        Args:
            directory: Directory to scan for rule files
            pattern: File pattern to match (default: "*.json")
            recursive: Whether to scan subdirectories

        Returns:
            List of loaded rules
        """
        if not directory.exists():
            self.logger.warning(f"Rule directory not found: {directory}")
            return []

        rules = []

        rule_files = directory.rglob(pattern) if recursive else directory.glob(pattern)

        for rule_file in rule_files:
            try:
                # Try to load as rule set first (our JSON files are rule sets)
                rule_set = self.load_rule_set_from_file(rule_file)
                rules.extend(rule_set.rules)
            except Exception as e:
                # If that fails, try loading as individual rule
                try:
                    rule = self.load_rule_from_file(rule_file)
                    rules.append(rule)
                except Exception:
                    # A file that will not parse means its rules do not
                    # run. That was logged at DEBUG as "Schema mismatch
                    # (non-critical)", which is how twelve of this
                    # package's sixteen rules were silently dropped for
                    # a whole release: every one of them failed on a
                    # single field, and nothing above DEBUG ever said so.
                    #
                    # A dropped rule is not non-critical. It is a check
                    # the caller believes ran.
                    self.logger.warning(
                        f"Rule file {rule_file} did not load; its rules will "
                        f"not run: {e}"
                    )

        self.logger.info(f"Loaded {len(rules)} rules from {directory}")
        return rules

    def load_built_in_rules(self) -> None:
        """Load all built-in rule sets.

        Loads rules from the built-in rules directory included
        with the MIRI linter package, organized by PEP and category.
        """
        rules_dir = builtin_definitions_dir()

        if not rules_dir.exists():
            self.logger.warning("Built-in rules directory not found")
            return

        # Load rules in order: PEP rules, category rules, standards rules
        self._load_rules_from_directory(rules_dir / "pep", "PEP rules")
        self._load_rules_from_directory(rules_dir / "category", "Category rules")
        self._load_rules_from_directory(rules_dir / "standards", "Standards rules")

        # Also load any legacy rule files in the root definitions directory
        self._load_rules_from_directory(rules_dir, "Legacy rules", recursive=False)

    def _load_rules_from_directory(
        self, directory: Path, description: str, recursive: bool = True
    ) -> None:
        """Load rules from a specific directory.

        Args:
            directory: Directory to load rules from
            description: Description for logging
            recursive: Whether to search subdirectories
        """
        if not directory.exists():
            self.logger.debug(f"{description} directory not found: {directory}")
            return

        rule_files = (
            directory.rglob("*.json") if recursive else directory.glob("*.json")
        )
        loaded_count = 0

        for rule_file in rule_files:
            try:
                rule_set = self.load_rule_set_from_file(rule_file)
                self.registry.register_rule_set(rule_set)
                loaded_count += 1
            except Exception as e:
                # See the note in `load_rules_from_directory`: a rule set
                # that will not parse is a set of checks the caller
                # believes are running.
                self.logger.warning(
                    f"Rule set {rule_file} did not load; its rules will not "
                    f"run: {e}"
                )

        if loaded_count > 0:
            self.logger.info(f"Loaded {loaded_count} rule sets from {description}")

    def load_custom_rules(self, rules_path: Path | None = None) -> None:
        """Load custom rules from user-specified location.

        Args:
            rules_path: Path to custom rules directory or file. When
                None, the standard locations are searched in order.
        """
        target = rules_path or _first_existing(_custom_rule_locations())
        if target is None:
            self.logger.debug("No custom rules directory found")
            return

        if target.is_file():
            self._load_custom_file(target)
            return

        if not target.is_dir():
            self.logger.warning(f"Custom rules path not found: {target}")
            return

        for rule in self.load_rules_from_directory(target):
            try:
                self.registry.register_rule(rule)
            except Exception as error:
                # A rule may be rejected for any reason the registry
                # decides; one bad rule must not stop the rest.
                self.logger.error(f"Failed to register rule {rule.code}: {error}")

    def _load_custom_file(self, path: Path) -> None:
        """Load one custom rule file, which may hold a rule or a set.

        Args:
            path: The file to load.
        """
        try:
            if path.name.startswith(RULE_SET_FILENAME_PREFIX):
                self.registry.register_rule_set(self.load_rule_set_from_file(path))
            else:
                self.registry.register_rule(self.load_rule_from_file(path))
        except Exception as error:
            # A user-supplied file may fail in any way; report it and
            # carry on with the rules that did load.
            self.logger.error(f"Failed to load custom rules from {path}: {error}")

    def load_all_rules(self, custom_rules_path: Path | None = None) -> None:
        """Load all rules from built-in and custom sources.

        Args:
            custom_rules_path: Optional path to custom rules
        """
        self.logger.info("Loading all validation rules...")

        # Load built-in rules first
        self.load_built_in_rules()

        # Load custom rules (can override built-in rules)
        self.load_custom_rules(custom_rules_path)

        rule_count = self.registry.get_rule_count()
        category_counts = self.registry.get_rule_count_by_category()

        self.logger.info(f"Loaded {rule_count} total rules")
        for category, count in category_counts.items():
            self.logger.debug(f"  {category}: {count} rules")

    def export_rules_to_file(
        self, output_path: Path, rule_codes: list[str] | None = None
    ) -> None:
        """Export rules to a JSON file.

        Args:
            output_path: Path to write the exported rules
            rule_codes: Specific rule codes to export (None for all)
        """
        if rule_codes is None:
            rules = list(self.registry)
        else:
            # Looked the rule up twice per code — once to test it, once
            # to keep it — and the comprehension still typed as
            # `list[Rule | None]` because the two calls are unrelated to
            # a type checker.
            found = (self.registry.get_rule(code) for code in rule_codes)
            rules = [rule for rule in found if rule is not None]

        rule_data = [rule.dict() for rule in rules]

        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(rule_data, f, indent=2, default=str)

        self.logger.info(f"Exported {len(rules)} rules to {output_path}")

    def validate_rule_definitions(self, rules_path: Path) -> list[str]:
        """Validate rule definitions in a directory.

        Args:
            rules_path: Path to validate

        Returns:
            List of validation errors
        """
        if not rules_path.exists():
            return [f"Path does not exist: {rules_path}"]

        candidates = (
            [rules_path]
            if rules_path.is_file()
            else sorted(rules_path.rglob(RULE_FILE_PATTERN))
        )

        return [
            error
            for candidate in candidates
            if (error := self._rejection_of(candidate)) is not None
        ]

    def _rejection_of(self, rule_file: Path) -> str | None:
        """Why a rule file will not load, if it will not.

        Args:
            rule_file: The file to try.

        Returns:
            The reason, or None when the file loads.
        """
        try:
            self.load_rule_from_file(rule_file)
        except Exception as error:
            # Deliberately broad: this reports on files rather than
            # acting on them, and any failure to load is a finding.
            return f"Invalid rule file {rule_file}: {error}"
        return None


def _first_existing(candidates: tuple[Path, ...]) -> Path | None:
    """The first of several paths that exists.

    Args:
        candidates: Where to look, in order.

    Returns:
        The first that exists, or None.
    """
    return next((path for path in candidates if path.exists()), None)
