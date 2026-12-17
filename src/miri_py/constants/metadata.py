"""MIRI metadata field names and structures."""

from enum import Enum, StrEnum
from typing import Final

from .files import EGG_INFO_SUFFIX

# MIRI Standard Files
# The directory the standard requires metadata to live in. Declared here
# rather than beside its consumers: it was already spelled in
# `features/consume/engine/provider/constants.py` and hand-written in `core/generator.py`,
# which is a vocabulary with two homes and no link between them.
AGENT_METADATA_DIR: Final[str] = "agent-metadata"

#: Directories a conforming package SHIPS rather than EXPOSES.
#: MIRI-PY-036's remediation names all four as package data, and
#: `api_index` is the importable surface a consumer resolves names
#: against. `examples/` is the only one holding `.py`, and a shipped
#: `quickstart.py` is demonstration code: our own index carried `main`
#: as a top-level key routing to an example script. The generator skips
#: them and the linter leaves them out of MIRI-PY-036's population, so
#: the two halves answer "what is the surface" the same way.
RESERVED_DATA_DIRS: Final[tuple[str, ...]] = (
    "examples",
    "docs",
    "templates",
    AGENT_METADATA_DIR,
)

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

# Pattern Fields
FIELD_PATTERNS: Final[str] = "patterns"
FIELD_EXAMPLES: Final[str] = "examples"


FIELD_CLASSES: Final[str] = "classes"
FIELD_FUNCTIONS: Final[str] = "functions"

# Example Fields
FIELD_CODE: Final[str] = "code"


class CodeComplexityLevel(StrEnum):
    """How much a piece of code costs a reader to follow.

    A property of the code. `parsers/analysis/complexity.py` and
    `docstring_parser.py` produce these from an AST walk.
    """

    SIMPLE = "simple"
    MODERATE = "moderate"
    COMPLEX = "complex"
    UNKNOWN = "unknown"


#: `agent-examples-v1` field names. Schema-governed from 0.8.0, which
#: is also when `dependencies` arrived — four active checks read this
#: document and it had none, so two producers diverged without anything
#: catching it. The generator writes these keys and MIRI-PY-015's third
#: clause reads them, so they are named once.
#: `examples` is already declared above, for `usage-patterns-v1`,
#: where it means the same word about the same files. One name.
FIELD_FILE: Final[str] = "file"
FIELD_PATH: Final[str] = "path"
FIELD_DEPENDENCIES: Final[str] = "dependencies"

#: `parameter_info` field names in `sdk-manifest-v1`. `type` is
#: REQUIRED there, which is why an unannotated parameter is written as
#: `Any` rather than omitted.
FIELD_TYPE: Final[str] = "type"
FIELD_REQUIRED: Final[str] = "required"
FIELD_DEFAULT: Final[str] = "default"

#: What `sdk-manifest-v1` lets a `key_methods` entry be called.
#: NARROWER THAN PYTHON: `ast.NodeVisitor` subclasses define
#: `visit_AsyncFor`, a legal method name this pattern rejects, and
#: `key_methods` sets `additionalProperties: false`, so such a method
#: cannot be written into a conforming document at all. `members` keys
#: use `^[A-Za-z_][A-Za-z0-9_]*$` and api_index keys the dotted form of
#: the same, so the three key spaces disagree. Reported upstream; until
#: it is settled the generator omits what it cannot key and
#: MIRI-PY-036's reverse clause does not ask for it, because a check
#: must not require a document the schema refuses.
KEY_METHOD_PATTERN: Final[str] = r"^[a-z_][a-z0-9_]*$"


class SurfaceCoverage(StrEnum):
    """Whether `api_index` describes the whole importable surface.

    `sdk-manifest-v1` constrains `surface_coverage` to these two and
    defaults it to COMPLETE when the key is absent, so every manifest
    written before 0.8.0 keeps its meaning. DECLARED says the producer
    scoped the walk and REQUIRES `surface_scope`, which is what lets a
    consumer tell "not in this package" from "not in the declared
    scope", and a linter tell an empty delta from one it could not
    measure (MIRI-PY-043).
    """

    COMPLETE = "complete"
    DECLARED = "declared"


class LearnerLevel(StrEnum):
    """How much a reader needs to know before an example helps.

    A property of the audience, not of the code.
    `parsers/example_annotations.py` produces these, and
    `usage-patterns.json` publishes them on each pattern.
    """

    BEGINNER = "beginner"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"

    @classmethod
    def parse(cls, text: str) -> "LearnerLevel | None":
        """The level this text names, or None when it names none.

        The three schemas that publish a `complexity` —
        `usage-patterns-v1` and both `api_component` and `method_info`
        in `sdk-manifest-v1` — constrain it to exactly these members. A
        docstring is a foreign document, so what it declares has to be
        checked rather than passed along: `Complexity: banana` used to
        reach `usage-patterns.json` unexamined and make the document
        schema-invalid, which MIRI-PY-008 then failed.

        Args:
            text: A declared level, in any casing.

        Returns:
            The member, or None when the text is not one of them.
        """
        try:
            return cls(text.strip().lower())
        except ValueError:
            return None


# The seven were one flat run of `COMPLEXITY_*` constants, which is how
# two different scales came to share a regex: `CodeComplexity.level`
# admits `^(simple|moderate|complex|beginner|intermediate|advanced|
# unknown)$`, so a code-complexity field accepts `beginner` — a reader
# level — and a pattern's audience level accepts `complex`.
#
# Splitting them here names the two scales without changing what any
# field accepts. Narrowing the models to one scale each is a separate,
# behaviour-affecting decision; see `test_complexity_vocabulary.py`,
# which records the overlap rather than asserting it is fine.
COMPLEXITY_SIMPLE: Final[str] = CodeComplexityLevel.SIMPLE.value
COMPLEXITY_MODERATE: Final[str] = CodeComplexityLevel.MODERATE.value
COMPLEXITY_COMPLEX: Final[str] = CodeComplexityLevel.COMPLEX.value
COMPLEXITY_UNKNOWN: Final[str] = CodeComplexityLevel.UNKNOWN.value
COMPLEXITY_BEGINNER: Final[str] = LearnerLevel.BEGINNER.value
COMPLEXITY_INTERMEDIATE: Final[str] = LearnerLevel.INTERMEDIATE.value
COMPLEXITY_ADVANCED: Final[str] = LearnerLevel.ADVANCED.value
