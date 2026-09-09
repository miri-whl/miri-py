"""Validation rules and error constants."""

from enum import StrEnum
from typing import Final

# A `class StrEnum(str, Enum)` shim stood here, labelled "Python < 3.11
# compatibility" — and shadowed the real `enum.StrEnum` imported on the
# line above it. The project requires 3.11, where `StrEnum` landed, so
# the shim could never be needed; it only changed behaviour. The two
# differ: `str()` and f-string interpolation give the member's value
# under `enum.StrEnum` and "ClassName.MEMBER" under the mixin, so every
# enum in this module formatted itself the wrong way.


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
REQUIRED_DIRECTORIES: Final[list[str]] = ["src", "tests", "docs"]
REQUIRED_FILES: Final[list[str]] = ["pyproject.toml", "README.md"]
OPTIONAL_FILES: Final[list[str]] = ["LICENSE", ".gitignore", "CHANGELOG.md"]

# Metadata Validation
REQUIRED_METADATA_FIELDS: Final[list[str]] = ["name", "version", "description"]
OPTIONAL_METADATA_FIELDS: Final[list[str]] = [
    "author",
    "license",
    "homepage",
    "repository",
]


class LintProfile(StrEnum):
    """A validation profile the linter can run under.

    The CLI offered four of these as `--profile` choices while a config
    validator listed three, so the two had already drifted: `miri-full`
    was selectable but absent from the list that checked it. That
    validator was dead — its decorator was commented out — so nothing
    caught the disagreement.
    """

    BASIC = "basic"
    STANDARD = "standard"
    STRICT = "strict"
    MIRI_FULL = "miri-full"


# The extensions a README may carry, including none at all.
README_EXTENSIONS: Final[tuple[str, ...]] = (".md", ".rst", ".txt", "")

# How pip is asked where its wheel cache lives. Spelled twice, with
# different error handling at each site.
PIP_CACHE_DIR_COMMAND: Final[tuple[str, ...]] = ("pip", "cache", "dir")


class FileRule(StrEnum):
    """The file-existence rules, by the code they report under.

    These codes were listed in three places — the extension-candidate
    set, the standard-WHL fallback and the violation categoriser — each
    spelling them out and each with its own idea of which belong
    together.
    """

    README = "FILE-001"
    LICENSE = "FILE-002"
    CHANGELOG = "FILE-003"
    MANIFEST = "FILE-004"
    PYPROJECT = "FILE-005"
    PACKAGE_INIT = "FILE-006"
    TESTS_DIRECTORY = "FILE-008"


# The rules `standard_whl` falls back to when no profile applies:
# README, LICENSE and CHANGELOG.
FALLBACK_FILE_RULES: Final[tuple[FileRule, ...]] = (
    FileRule.README,
    FileRule.LICENSE,
    FileRule.CHANGELOG,
)


# How a missing file announces itself in an error message. The same
# three phrases named the same three absences in two modules, one
# grading them critical and the other categorising them.
MISSING_README: Final[str] = "missing readme"
MISSING_LICENSE: Final[str] = "missing license"
MISSING_PACKAGE_INIT: Final[str] = "missing __init__"

# What marks an error as critical, beyond the missing-file phrases.
CRITICAL_ERROR_PHRASES: Final[tuple[str, ...]] = (
    "security vulnerability",
    MISSING_README,
    MISSING_LICENSE,
    MISSING_PACKAGE_INIT,
    "corrupted",
    "invalid wheel",
)
