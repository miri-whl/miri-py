"""Names, whitelists and grammars the §3 operations are defined against.

Separated from the operations because these are the *standard's* values,
not this implementation's: the servable-document whitelist and its
membership criterion, the package/symbol grammars §3.0 fixes, and the
schema map §3.2 validates against. A reader checking us against the
contract reads this file; a reader following control flow does not.
"""

from __future__ import annotations

import re
from typing import Final

from .....constants.metadata import AGENT_METADATA_DIR as _AGENT_METADATA_DIR

# Re-exported from the canonical declaration: one vocabulary, one home.
AGENT_METADATA_DIR: Final[str] = _AGENT_METADATA_DIR

DOC_LIFECYCLE: Final[str] = "lifecycle.json"
DOC_MIGRATION_GUIDE: Final[str] = "migration-guide.json"
DOC_SDK_MANIFEST: Final[str] = "sdk-manifest.json"
DOC_USAGE_PATTERNS: Final[str] = "usage-patterns.json"
DOC_API_GRAPH: Final[str] = "api-graph.json"
DOC_TEST_PATTERNS: Final[str] = "test-patterns.json"
DOC_CHANGELOG: Final[str] = "changelog.json"

# The served-document whitelist (§3.2). The membership criterion is that
# the standard defines a JSON Schema for the document AND a linter check
# gates it — so only schema-governed documents are servable, and no
# free-form natural-language document ever is. That excludes
# prompt-templates.md (the highest-risk injection surface, §9) and
# agent-metadata/README.md, whose exclusion is easy to misread as an
# oversight: a publisher-authored prose inventory served as step one of
# the highest-traffic task is precisely the shape the criterion exists to
# keep out. AGENT_EXAMPLES.json is excluded on different grounds — it
# lives in .dist-info/, outside the agent-metadata/ directory this
# operation is confined to.
#
# Anything not listed here returns DOCUMENT_NOT_SERVABLE — never a
# filesystem error, and never the file.
SERVABLE_DOCUMENTS: Final[frozenset[str]] = frozenset(
    {
        DOC_LIFECYCLE,
        DOC_MIGRATION_GUIDE,
        DOC_SDK_MANIFEST,
        DOC_USAGE_PATTERNS,
        DOC_API_GRAPH,
        DOC_TEST_PATTERNS,
        # `changelog.json` meets the criterion above exactly: the
        # standard schemas it (`changelog-v1.json`) and `MIRI-PY-041`
        # gates it as a MUST. It was absent from this set anyway, so a
        # package shipping 57 releases of structured history had them
        # answered with DOCUMENT_NOT_SERVABLE, `list` did not mention
        # the file, and task 3.3 called it `absent` — three surfaces
        # reporting a document missing while it sat in the wheel
        # (reported against 0.8.6).
        DOC_CHANGELOG,
    }
)

# §3.2: `test-patterns.json` is on the whitelist but PROVISIONAL — it has
# a schema and no producer-specification section or gating check, so it
# does not yet meet the second half of the criterion. A surface MAY serve
# it; a consumer MUST NOT read its presence as evidence the producer
# standard requires it.
PROVISIONAL_DOCUMENTS: Final[frozenset[str]] = frozenset({DOC_TEST_PATTERNS})

VERSION_UNKNOWN: Final[str] = "unknown"
JSON_SUFFIX: Final[str] = ".json"

# §3.0: `package` is a SINGLE import segment, rejected before resolution.
# A dotted value is the dangerous case — resolving `hostile.sub` imports
# the parent and runs its __init__, which §5 forbids. Restricting the
# grammar closes that path by construction rather than by care.
_PACKAGE_PATTERN: Final[re.Pattern[str]] = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

# §3.0: `symbol` is a dotted qualified name, at most 8 segments.
_SYMBOL_PATTERN: Final[re.Pattern[str]] = re.compile(
    r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$"
)
MAX_SYMBOL_SEGMENTS: Final[int] = 8

# Documents whose shape the standard publishes. A served document that
# parses but violates its schema is UNREADABLE, never served as valid
# (MIRI-SURFACE-012): well-formed and valid are different properties.
DOCUMENT_SCHEMAS: Final[dict[str, str]] = {
    DOC_LIFECYCLE: "lifecycle-v1.json",
    DOC_MIGRATION_GUIDE: "migration-guide-v1.json",
    DOC_SDK_MANIFEST: "sdk-manifest-v1.json",
    DOC_USAGE_PATTERNS: "usage-patterns-v1.json",
    DOC_API_GRAPH: "api-graph-v1.json",
    DOC_CHANGELOG: "changelog-v1.json",
}


def _purl_coordinates(purl: str) -> str:
    """The identity half of a purl, with version and qualifiers dropped.

    Identity is `pkg:type/namespace/name`. The version is a separate
    claim: a document naming a version other than the installed one is a
    staleness or packaging problem, while one naming a different *name*
    is asserting it belongs to another project — the case §4.1.1 exists
    to expose, since a per-namespace trust policy keyed on a claimable
    identity grades every package on its own testimony.

    Args:
        purl: A package URL, or any string.

    Returns:
        The lowercased coordinates, or the input lowercased when it is
        not a purl.
    """
    return purl.split("@", 1)[0].split("?", 1)[0].split("#", 1)[0].lower()
