"""Validation rules and error constants."""

from enum import Enum
from typing import Final, List


# Python < 3.11 compatibility for StrEnum
class StrEnum(str, Enum):
    """String enumeration for Python < 3.11 compatibility."""

    pass


# Validation Levels
class ValidationLevel(StrEnum):
    """Validation strictness levels."""

    BASIC = "basic"
    STANDARD = "standard"
    STRICT = "strict"


# Compliance Levels
class ComplianceLevel(StrEnum):
    """MIRI compliance levels."""

    NONE = "none"
    MINIMAL = "minimal"
    BASIC = "basic"
    PARTIAL = "partial"
    FULL = "full"
    ENHANCED = "enhanced"


# Error Categories
ERROR_CATEGORY_SCHEMA: Final[str] = "schema"
ERROR_CATEGORY_STRUCTURE: Final[str] = "structure"
ERROR_CATEGORY_CONTENT: Final[str] = "content"
ERROR_CATEGORY_FORMAT: Final[str] = "format"
ERROR_CATEGORY_METADATA: Final[str] = "metadata"
ERROR_CATEGORY_EXAMPLES: Final[str] = "examples"

# Validation Thresholds
MIN_COVERAGE_THRESHOLD: Final[float] = 0.5
RECOMMENDED_COVERAGE_THRESHOLD: Final[float] = 0.8
EXCELLENT_COVERAGE_THRESHOLD: Final[float] = 0.95

# Validation Rules
REQUIRED_DIRECTORIES: Final[List[str]] = ["src", "tests", "docs"]
REQUIRED_FILES: Final[List[str]] = ["pyproject.toml", "README.md"]
OPTIONAL_FILES: Final[List[str]] = ["LICENSE", ".gitignore", "CHANGELOG.md"]

# Metadata Validation
REQUIRED_METADATA_FIELDS: Final[List[str]] = ["name", "version", "description"]
OPTIONAL_METADATA_FIELDS: Final[List[str]] = [
    "author",
    "license",
    "homepage",
    "repository",
]
