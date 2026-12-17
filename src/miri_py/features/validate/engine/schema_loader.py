"""
Schema loader and validator for MIRI Standard

Loads and validates JSON schemas for MIRI metadata files with enhanced
error reporting, version management, and integration with Pydantic models.
"""

import json
import logging
from enum import Enum
from importlib import resources
from pathlib import Path
from typing import TYPE_CHECKING, Final

from pydantic import BaseModel, ConfigDict, Field, JsonValue

try:
    from jsonschema import Draft7Validator

    HAS_JSONSCHEMA = True
except ImportError:
    HAS_JSONSCHEMA = False

if TYPE_CHECKING:
    # `jsonschema` is optional at runtime, so its error type is only
    # available to the type checker.
    from jsonschema.exceptions import ValidationError as SchemaValidationError

from ....constants.errors import ERROR_FILE_NOT_FOUND, ERROR_INVALID_JSON
from ....constants.files import PACKAGE_IMPORT_NAME, ProjectDirectory
from ....constants.metadata import (
    MIRI_API_GRAPH_FILE,
    MIRI_MANIFEST_FILE,
    MIRI_MIGRATION_FILE,
    MIRI_PATTERNS_FILE,
)
from ....constants.validation import ComplianceLevel
from ....core.json_types import JsonDocument, JsonObject
from ....core.models import SchemaValidationContext, ValidationResult

logger = logging.getLogger(__name__)

# What a schema that declares neither is described as. These were
# three literals inside the dict `get_schema_info` returned.
# How a validation error names where it occurred.
SCHEMA_ROOT_PATH: Final[str] = "root"
SCHEMA_PATH_SEPARATOR: Final[str] = " -> "

SCHEMA_TITLE_UNKNOWN: Final[str] = "Unknown"
SCHEMA_DESCRIPTION_MISSING: Final[str] = "No description"
SCHEMA_VERSION_UNKNOWN: Final[str] = "unknown"

# A schema `$id` is a URL; its version is the last path segment.
SCHEMA_ID_SEPARATOR: Final[str] = "/"

# The keyword a property uses to constrain its values.
SCHEMA_KEY_PATTERN: Final[str] = "pattern"

# Some schemas carry a plain `version` keyword beside the `$id`.
SCHEMA_KEY_VERSION: Final[str] = "version"


class SchemaKeyword(Enum):
    """A JSON Schema keyword whose failure fails the document.

    The keyword was matched twice per error — once against a three-item
    list to decide error-or-warning, and again through a three-branch
    if/elif to pick a suggestion. Same three keywords, two places, and a
    keyword added to one list and not the other would fail the document
    with no advice, or advise on something recorded as a warning.

    Attributes:
        keyword: The JSON Schema keyword, as jsonschema reports it.
        advice: What to tell the author, given the keyword's value.
    """

    REQUIRED = ("required", "Add required field: {value}")
    TYPE = ("type", "Expected type: {value}")
    FORMAT = ("format", "Use format: {value}")

    def __init__(self, keyword: str, advice: str) -> None:
        """Attach the keyword and its advice to the member.

        Args:
            keyword: The JSON Schema keyword.
            advice: The suggestion template.
        """
        self.keyword = keyword
        self.advice = advice

    @classmethod
    def named(cls, keyword: str) -> "SchemaKeyword | None":
        """The member for a keyword, if this classifies it.

        Args:
            keyword: The keyword jsonschema reported.

        Returns:
            Its member, or None for a keyword that only warns.
        """
        for member in cls:
            if member.keyword == keyword:
                return member
        return None

    def advise(self, value: object) -> str:
        """What to tell the author about this failure.

        Args:
            value: The keyword's value from the schema.

        Returns:
            The suggestion.
        """
        return self.advice.format(value=value)


def _error_path(error: "SchemaValidationError") -> str:
    """Where in the document a validation error occurred.

    Args:
        error: The jsonschema error.

    Returns:
        The path, arrow-separated, or `root`.
    """
    if not error.absolute_path:
        return SCHEMA_ROOT_PATH
    return SCHEMA_PATH_SEPARATOR.join(str(part) for part in error.absolute_path)


def _compliance_level(is_compliant: bool, has_warnings: bool) -> str:
    """The level a validation outcome earns.

    Args:
        is_compliant: Whether the document validated.
        has_warnings: Whether anything was reported short of an error.

    Returns:
        The level name.
    """
    if not is_compliant:
        return ComplianceLevel.NONE
    return ComplianceLevel.PARTIAL if has_warnings else ComplianceLevel.FULL


class SchemaInfo(BaseModel):
    """What is known about one schema.

    `get_schema_info` built this as a five-key dict literal and
    returned it as `JsonDocument | None`, so every read of it was a
    string key against `JsonValue` — `info["required_fields"]` is a
    `JsonValue` as far as a type checker knows, and iterating it is
    only safe because the producer happens to put a list there.

    Attributes:
        title: The schema's title, or a stand-in when it declares none.
        description: Its description, or a stand-in.
        version: The trailing segment of its `$id`.
        required_fields: The field names it requires.
        properties: The field names it defines.
        filename: The file it was read from. Only `list_schemas`
            knows this. It set the key by mutating the dict it had just
            been handed, and then by `model_copy(update={"filename":
            ...})`, which no type checker reads; it is passed in now.
    """

    model_config = ConfigDict(frozen=True)

    title: str = SCHEMA_TITLE_UNKNOWN
    description: str = SCHEMA_DESCRIPTION_MISSING
    version: str = SCHEMA_VERSION_UNKNOWN
    required_fields: tuple[str, ...] = ()
    properties: tuple[str, ...] = ()
    filename: str = ""


class JsonSchemaDocument(BaseModel):
    """A JSON Schema document, as `get_schema_info` reads it.

    Five keys of a foreign document, each read with its own guard: two
    `str()` coercions with a stand-in default, an `isinstance(list)`, an
    `isinstance(dict)` and a truthiness test. The fields are declared as
    JSON rather than as their apparent types because that is what they
    are — a schema is authored by hand and may carry anything under any
    of them, and the guards here are the same ones, in one place.

    One behaviour differs, on a document no vendored schema has: a
    schema declaring `"title": null` used to be summarised with the
    literal string "None", because `.get("title", default)` returns the
    null rather than the default and `str(None)` is "None". A missing
    title and a null one now read the same way. All ten vendored
    schemas summarise identically either way.

    Attributes:
        identifier: The schema's `$id`, whose trailing segment is read
            as its version.
        version_keyword: A plain `version` keyword, which the
            rule-definition schemas carry instead of an `$id`.
        title: Its title.
        description: Its description.
        required: The names it requires, when it declares a list.
        properties: The fields it defines, when it declares an object.
    """

    model_config = ConfigDict(frozen=True, extra="ignore", populate_by_name=True)

    identifier: JsonValue = Field(default=None, alias="$id")
    version_keyword: JsonValue = Field(default=None, alias=SCHEMA_KEY_VERSION)
    title: JsonValue = Field(default=None)
    description: JsonValue = Field(default=None)
    required: JsonValue = Field(default=None)
    properties: JsonValue = Field(default=None)

    @classmethod
    def of(cls, schema: JsonObject) -> "JsonSchemaDocument":
        """One parsed schema document.

        Args:
            schema: The document as loaded.

        Returns:
            The slice. `extra="ignore"`: a schema declares far more than
            the five keys read here.
        """
        return cls.model_validate(schema)

    def declared_version(self) -> str:
        """The value of a plain `version` keyword, when one is declared.

        Distinct from `version()`, which reads the trailing segment of
        the `$id`. The rule-definition schemas carry an explicit
        `version` instead; both spellings existed and neither module
        knew about the other's.

        Returns:
            The declared version as text, or "" when absent.
        """
        if isinstance(self.version_keyword, str | int | float):
            return str(self.version_keyword)
        return ""

    def version(self) -> str:
        """The version the `$id` names.

        Returns:
            The trailing path segment of the `$id`, or a stand-in when
            the document declares none.
        """
        if not self.identifier:
            return SCHEMA_VERSION_UNKNOWN
        return str(self.identifier).split(SCHEMA_ID_SEPARATOR)[-1]

    def required_names(self) -> tuple[str, ...]:
        """The field names this schema requires.

        Returns:
            The names, empty when `required` is absent or not a list.
        """
        if not isinstance(self.required, list):
            return ()
        return tuple(str(field) for field in self.required)

    def property_names(self) -> tuple[str, ...]:
        """The field names this schema defines.

        Returns:
            The names, empty when `properties` is absent or not an
            object.
        """
        if not isinstance(self.properties, dict):
            return ()
        return tuple(str(name) for name in self.properties)

    def property_named(self, name: str) -> JsonObject:
        """One declared property's own schema.

        Args:
            name: The property name, e.g. "id".

        Returns:
            Its sub-schema, empty when the document declares no such
            property or declares one of the wrong shape.
        """
        if not isinstance(self.properties, dict):
            return {}
        declared = self.properties.get(name)
        return declared if isinstance(declared, dict) else {}

    def pattern_of(self, name: str) -> str:
        """The regex one property constrains its values to.

        Args:
            name: The property name.

        Returns:
            The declared `pattern`, or "" when it declares none.
        """
        pattern = self.property_named(name).get(SCHEMA_KEY_PATTERN)
        return pattern if isinstance(pattern, str) else ""

    def summary(self, filename: str = "") -> SchemaInfo:
        """What is known about this schema.

        Args:
            filename: The file it was read from, when the caller knows.

        Returns:
            Its `SchemaInfo`.
        """
        return SchemaInfo(
            filename=filename,
            title=str(self.title) if self.title is not None else SCHEMA_TITLE_UNKNOWN,
            description=(
                str(self.description)
                if self.description is not None
                else SCHEMA_DESCRIPTION_MISSING
            ),
            version=self.version(),
            required_fields=self.required_names(),
            properties=self.property_names(),
        )


class SchemaLoader:
    """Load and validate JSON schemas for MIRI metadata.

    Provides comprehensive schema loading, validation, and error reporting
    with support for schema versioning and detailed validation messages.
    """

    # Schema name mappings for convenience
    SCHEMA_MAPPINGS = {
        "manifest": "sdk-manifest-v1.json",
        "patterns": "usage-patterns-v1.json",
        "migration": "migration-guide-v1.json",
        "api-graph": "api-graph-v1.json",
        MIRI_MANIFEST_FILE: "sdk-manifest-v1.json",
        MIRI_PATTERNS_FILE: "usage-patterns-v1.json",
        MIRI_MIGRATION_FILE: "migration-guide-v1.json",
        MIRI_API_GRAPH_FILE: "api-graph-v1.json",
    }

    def __init__(self, schemas_dir: Path | None = None) -> None:
        """Initialize schema loader.

        Args:
            schemas_dir: Directory containing schema files
        """
        if schemas_dir:
            self.schemas_dir = schemas_dir
        else:
            # The bundled schemas, found by package: the path relative to
            # this file broke when the loader moved into features/validate.
            self.schemas_dir = Path(
                str(resources.files(PACKAGE_IMPORT_NAME) / ProjectDirectory.SCHEMAS)
            )

        self._schema_cache: dict[str, JsonDocument] = {}
        self._validator_cache: dict[str, Draft7Validator] = {}
        self._available_schemas: set[str] | None = None

    def get_available_schemas(self) -> set[str]:
        """Get list of available schema files.

        Returns:
            Set of available schema file names
        """
        if self._available_schemas is None:
            self._available_schemas = set()
            if self.schemas_dir.exists():
                for schema_file in self.schemas_dir.glob("*.json"):
                    self._available_schemas.add(schema_file.name)

        return self._available_schemas

    def resolve_schema_name(self, schema_name: str) -> str:
        """Resolve schema name using mappings.

        Args:
            schema_name: Schema name or alias

        Returns:
            Actual schema file name
        """
        return self.SCHEMA_MAPPINGS.get(schema_name, schema_name)

    def load_schema(self, schema_name: str) -> JsonDocument | None:
        """Load a JSON schema by name.

        Args:
            schema_name: Name of schema file or alias (e.g., 'manifest' or 'sdk-manifest-v1.json')

        Returns:
            Loaded schema or None if not found
        """
        # Resolve schema name using mappings
        resolved_name = self.resolve_schema_name(schema_name)

        if resolved_name in self._schema_cache:
            return self._schema_cache[resolved_name]

        schema_path = self.schemas_dir / resolved_name
        if not schema_path.exists():
            return None

        try:
            with open(schema_path, encoding="utf-8") as f:
                schema_data = json.load(f)

            # Ensure we have a dictionary
            if not isinstance(schema_data, dict):
                logger.warning("Schema %s is not a valid JSON object", resolved_name)
                return None

            self._schema_cache[resolved_name] = schema_data
            return schema_data

        except json.JSONDecodeError as e:
            logger.warning("Invalid JSON in schema %s: %s", resolved_name, e)
            return None
        except Exception as e:
            logger.warning("Error loading schema %s: %s", resolved_name, e)
            return None

    def get_validator(self, schema_name: str) -> Draft7Validator | None:
        """Get a validator for a schema.

        Args:
            schema_name: Name of schema file or alias

        Returns:
            Validator instance or None if schema not found
        """
        if not HAS_JSONSCHEMA:
            return None

        resolved_name = self.resolve_schema_name(schema_name)

        if resolved_name in self._validator_cache:
            return self._validator_cache[resolved_name]

        schema = self.load_schema(schema_name)
        if not schema:
            return None

        try:
            validator = Draft7Validator(schema)
            self._validator_cache[resolved_name] = validator
            return validator
        except Exception as e:
            logger.warning("Error creating validator for %s: %s", resolved_name, e)
            return None

    def validate_data(self, data: JsonDocument, schema_name: str) -> ValidationResult:
        """Validate data against a schema.

        Args:
            data: Data to validate
            schema_name: Name of schema to validate against

        Returns:
            ValidationResult with detailed validation information
        """
        if not HAS_JSONSCHEMA:
            return ValidationResult(
                is_compliant=False,
                compliance_level="none",
                errors=["jsonschema package not available for validation"],
                warnings=[],
                suggestions=["Install jsonschema: pip install jsonschema"],
            )

        validator = self.get_validator(schema_name)
        if not validator:
            return ValidationResult(
                is_compliant=False,
                compliance_level="none",
                errors=[f"Schema {schema_name} not found or invalid"],
                warnings=[],
                suggestions=[
                    f"Available schemas: {', '.join(self.get_available_schemas())}"
                ],
            )

        errors: list[str] = []
        warnings: list[str] = []
        suggestions: list[str] = []

        try:
            for error in validator.iter_errors(data):
                message = f"At '{_error_path(error)}': {error.message}"
                keyword = SchemaKeyword.named(str(error.validator))

                if keyword is None:
                    # A keyword this does not classify is reported, but
                    # does not fail the document.
                    warnings.append(message)
                    continue

                errors.append(message)
                suggestions.append(keyword.advise(error.validator_value))

            is_compliant = not errors
            compliance_level = _compliance_level(is_compliant, bool(warnings))

            return ValidationResult(
                is_compliant=is_compliant,
                compliance_level=compliance_level,
                errors=errors,
                warnings=warnings,
                suggestions=suggestions,
                metadata=SchemaValidationContext(schema_name=schema_name),
            )

        except Exception as e:
            return ValidationResult(
                is_compliant=False,
                compliance_level="none",
                errors=[f"Validation error: {e}"],
                warnings=[],
                suggestions=["Check data format and schema compatibility"],
            )

    def validate_file(self, file_path: Path, schema_name: str) -> ValidationResult:
        """Validate a JSON file against a schema.

        Args:
            file_path: Path to JSON file to validate
            schema_name: Name of schema to validate against

        Returns:
            ValidationResult with detailed validation information
        """
        if not file_path.exists():
            return ValidationResult(
                is_compliant=False,
                compliance_level="none",
                errors=[ERROR_FILE_NOT_FOUND.format(path=file_path)],
                warnings=[],
                suggestions=[f"Create the file: {file_path}"],
            )

        try:
            with open(file_path, encoding="utf-8") as f:
                data = json.load(f)

            result = self.validate_data(data, schema_name)
            result.file_path = str(file_path)
            return result

        except json.JSONDecodeError as e:
            return ValidationResult(
                is_compliant=False,
                compliance_level="none",
                errors=[ERROR_INVALID_JSON.format(path=file_path, error=str(e))],
                warnings=[],
                suggestions=[
                    "Fix JSON syntax errors",
                    "Use a JSON validator to check format",
                ],
            )
        except Exception as e:
            return ValidationResult(
                is_compliant=False,
                compliance_level="none",
                errors=[f"Error reading file {file_path}: {e}"],
                warnings=[],
                suggestions=["Check file permissions and format"],
            )

    def get_schema_info(self, schema_name: str) -> SchemaInfo | None:
        """What is known about a schema.

        Args:
            schema_name: Name of schema file or alias

        Returns:
            Its `SchemaInfo`, or None when the schema cannot be loaded.
        """
        schema = self.load_schema(schema_name)
        if not schema:
            return None

        return JsonSchemaDocument.of(schema).summary()

    def list_schemas(self) -> list[SchemaInfo]:
        """Every available schema, with what is known about it.

        Returns:
            One `SchemaInfo` per schema that could be read, each
            carrying the file it came from.
        """
        schemas = []
        for schema_file in self.get_available_schemas():
            schema = self.load_schema(schema_file)
            if schema:
                schemas.append(JsonSchemaDocument.of(schema).summary(schema_file))

        return schemas
