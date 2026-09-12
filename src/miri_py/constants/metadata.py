"""MIRI metadata field names and structures."""

from enum import Enum
from typing import Final

from .files import EGG_INFO_SUFFIX

# MIRI Standard Files
# The directory the standard requires metadata to live in. Declared here
# rather than beside its consumers: it was already spelled in
# `mcp/provider/constants.py` and hand-written in `core/generator.py`,
# which is a vocabulary with two homes and no link between them.
AGENT_METADATA_DIR: Final[str] = "agent-metadata"

# Installed-layout names. `.dist-info` was declared once in
# `core/wheel_enhancer.py` and written as a literal everywhere else.
SITE_PACKAGES_DIR: Final[str] = "site-packages"
DIST_INFO_SUFFIX: Final[str] = ".dist-info"

# Either suffix marks a metadata directory.
INFO_SUFFIXES: Final[tuple[str, ...]] = (DIST_INFO_SUFFIX, EGG_INFO_SUFFIX)

# A metadata directory is named `<distribution>-<version>`, so a
# well-formed one splits into at least these two parts.
VERSION_SEPARATOR: Final[str] = "-"
MIN_DISTRIBUTION_PARTS: Final[int] = 2

# What a version reads as when no metadata directory declared one.
VERSION_UNKNOWN: Final[str] = "unknown"

MIRI_MANIFEST_FILE: Final[str] = "sdk-manifest.json"
MIRI_PATTERNS_FILE: Final[str] = "usage-patterns.json"
MIRI_MIGRATION_FILE: Final[str] = "migration-guide.json"
MIRI_API_GRAPH_FILE: Final[str] = "api-graph.json"


class MetadataDocument(Enum):
    """One agent-metadata document, its schema and what it is for.

    The same four filenames were listed twice — once mapped to their
    schema files, for the legacy validator, and once to descriptions,
    for the compliance layer — with nothing tying the lists together.
    Both omitted `lifecycle.json`, which this project generates and the
    standard defines a schema for.

    Attributes:
        filename: The document's name inside `agent-metadata/`.
        schema: The vendored schema it validates against.
        purpose: What the document carries, as the report describes it.
    """

    SDK_MANIFEST = (
        MIRI_MANIFEST_FILE,
        "sdk-manifest-v1.json",
        "SDK manifest with API surface documentation",
    )
    USAGE_PATTERNS = (
        MIRI_PATTERNS_FILE,
        "usage-patterns-v1.json",
        "Usage patterns and code examples",
    )
    MIGRATION_GUIDE = (
        MIRI_MIGRATION_FILE,
        "migration-guide-v1.json",
        "Version migration guide",
    )
    API_GRAPH = (
        MIRI_API_GRAPH_FILE,
        "api-graph-v1.json",
        "API dependency graph",
    )

    def __init__(self, filename: str, schema: str, purpose: str) -> None:
        """Attach this document's name, schema and purpose.

        Args:
            filename: The document's name inside `agent-metadata/`.
            schema: The vendored schema it validates against.
            purpose: What the document carries.
        """
        self.filename = filename
        self.schema = schema
        self.purpose = purpose


# Common Field Names
FIELD_NAME: Final[str] = "name"
FIELD_DESCRIPTION: Final[str] = "description"
FIELD_GENERATED_AT: Final[str] = "generated_at"
FIELD_MIRI_VERSION: Final[str] = "miri_version"

FIELD_API_SURFACE: Final[str] = "api_surface"
FIELD_API_INDEX: Final[str] = "api_index"
FIELD_QUICK_REFERENCE: Final[str] = "quick_reference"

# Pattern Fields
FIELD_PATTERNS: Final[str] = "patterns"
FIELD_EXAMPLES: Final[str] = "examples"
FIELD_COMPLEXITY: Final[str] = "complexity"


FIELD_CLASSES: Final[str] = "classes"
FIELD_FUNCTIONS: Final[str] = "functions"

# Example Fields
FIELD_CODE: Final[str] = "code"

# Complexity Levels
COMPLEXITY_SIMPLE: Final[str] = "simple"
COMPLEXITY_MODERATE: Final[str] = "moderate"
COMPLEXITY_COMPLEX: Final[str] = "complex"
COMPLEXITY_BEGINNER: Final[str] = "beginner"
COMPLEXITY_INTERMEDIATE: Final[str] = "intermediate"
COMPLEXITY_ADVANCED: Final[str] = "advanced"
COMPLEXITY_UNKNOWN: Final[str] = "unknown"
