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
MIRI_PROMPT_TEMPLATES_FILE: Final[str] = "prompt-templates.md"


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
FIELD_VERSION: Final[str] = "version"
FIELD_DESCRIPTION: Final[str] = "description"
FIELD_AUTHOR: Final[str] = "author"
FIELD_AUTHORS: Final[str] = "authors"
FIELD_LICENSE: Final[str] = "license"
FIELD_HOMEPAGE: Final[str] = "homepage"
FIELD_REPOSITORY: Final[str] = "repository"
FIELD_KEYWORDS: Final[str] = "keywords"
FIELD_CLASSIFIERS: Final[str] = "classifiers"
FIELD_DEPENDENCIES: Final[str] = "dependencies"
FIELD_CREATED_AT: Final[str] = "created_at"
FIELD_UPDATED_AT: Final[str] = "updated_at"
FIELD_GENERATED_AT: Final[str] = "generated_at"
FIELD_MIRI_VERSION: Final[str] = "miri_version"

# Manifest Fields
FIELD_CAPABILITIES: Final[str] = "capabilities"
FIELD_API_SURFACE: Final[str] = "api_surface"
FIELD_API_INDEX: Final[str] = "api_index"
FIELD_QUICK_REFERENCE: Final[str] = "quick_reference"
FIELD_ERROR_HANDLING: Final[str] = "error_handling"
FIELD_COMPATIBILITY: Final[str] = "compatibility"
FIELD_PACKAGE_INFO: Final[str] = "package_info"

# Pattern Fields
FIELD_PATTERNS: Final[str] = "patterns"
FIELD_CATEGORIES: Final[str] = "categories"
FIELD_EXAMPLES: Final[str] = "examples"
FIELD_USE_CASES: Final[str] = "use_cases"
FIELD_INTEGRATION: Final[str] = "integration"
FIELD_COMPLEXITY: Final[str] = "complexity"
FIELD_TAGS: Final[str] = "tags"
FIELD_ESTIMATED_TIME: Final[str] = "estimated_time"

# Migration Fields
FIELD_FROM_VERSION: Final[str] = "from_version"
FIELD_TO_VERSION: Final[str] = "to_version"
FIELD_BREAKING_CHANGES: Final[str] = "breaking_changes"
FIELD_MIGRATION_STEPS: Final[str] = "migration_steps"
FIELD_CHANGES: Final[str] = "changes"

# Schema Fields
FIELD_SCHEMA: Final[str] = "$schema"
FIELD_SCHEMA_VERSION: Final[str] = "schema_version"

# API Graph Fields
FIELD_NODES: Final[str] = "nodes"
FIELD_EDGES: Final[str] = "edges"
FIELD_MODULES: Final[str] = "modules"
FIELD_CLASSES: Final[str] = "classes"
FIELD_FUNCTIONS: Final[str] = "functions"
FIELD_METHODS: Final[str] = "methods"
FIELD_IMPORTS: Final[str] = "imports"

# Example Fields
FIELD_CODE: Final[str] = "code"
FIELD_TITLE: Final[str] = "title"
FIELD_CATEGORY: Final[str] = "category"
FIELD_DIFFICULTY: Final[str] = "difficulty"
FIELD_PREREQUISITES: Final[str] = "prerequisites"

# Complexity Levels
COMPLEXITY_SIMPLE: Final[str] = "simple"
COMPLEXITY_MODERATE: Final[str] = "moderate"
COMPLEXITY_COMPLEX: Final[str] = "complex"
COMPLEXITY_BEGINNER: Final[str] = "beginner"
COMPLEXITY_INTERMEDIATE: Final[str] = "intermediate"
COMPLEXITY_ADVANCED: Final[str] = "advanced"
COMPLEXITY_UNKNOWN: Final[str] = "unknown"
