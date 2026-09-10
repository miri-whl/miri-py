"""Two classes of one name is two classes.

`BanditIssue` was defined in `models/layers.py` and again in
`analyzers/findings/documents.py`. Both were live on one call path, and
because pydantic compares by class identity the second was rejected as
"not a BanditIssue" by a field annotated `BanditIssue`. An empty list
validated, so it only failed where bandit was installed and reported
something — which is CI, and not a developer machine without bandit.

The duplicates below are known and, for now, accepted: protocol and
implementation pairs, and same-named concepts in genuinely separate
domains. This test is a ratchet, not an endorsement. A new name joining
the list should be a decision, because the failure mode is silent until
the two meet.
"""

import ast
import collections
import pathlib

import pytest

SRC = pathlib.Path(__file__).resolve().parents[2] / "src"

# name -> the modules defining it, relative to src/.
KNOWN_DUPLICATES: dict[str, set[str]] = {
    # Protocol beside its implementation.
    "ExampleExtractor": {
        "miri_py/core/protocols.py",
        "miri_py/parsers/example_extractor.py",
    },
    "MetadataGenerator": {
        "miri_py/core/protocols.py",
        "miri_py/core/generator.py",
    },
    "SchemaLoader": {
        "miri_py/core/protocols.py",
        "miri_py/core/schema_loader.py",
    },
    # Separate domains that happen to share a word.
    "CheckStatus": {
        "miri_py/cli/commands/doctor_cmd/models.py",
        "miri_py/linter/checks/models.py",
    },
    "ExternalTool": {
        "miri_py/cli/commands/doctor_cmd/catalog.py",
        "miri_py/linter/integrations/protocol.py",
    },
    "SkipReason": {
        "miri_py/consume/vocabulary.py",
        "miri_py/linter/checks/findings.py",
    },
    "ComplianceLevel": {
        "miri_py/constants/validation.py",
        "miri_py/linter/models/results.py",
    },
    # The legacy linter's models beside the generator's. Recorded in the
    # encapsulation audit; not merged because both are published.
    "PackageInfo": {
        "miri_py/core/models.py",
        "miri_py/linter/models/results.py",
    },
    "ValidationResult": {
        "miri_py/core/models.py",
        "miri_py/linter/models/results.py",
    },
    "ExampleMetadata": {
        "miri_py/core/models.py",
        "miri_py/core/types.py",
    },
    "CodeComplexity": {
        "miri_py/core/models.py",
        "miri_py/parsers/example_patterns.py",
    },
    # Wire slices of one document, read by two consumers.
    "ApiIndexEntry": {"miri_py/core/api_index.py", "miri_py/mcp/envelope.py"},
    "BanditReport": {
        "miri_py/cli/commands/analysis_report.py",
        "miri_py/linter/analyzers/findings/security.py",
    },
    "QuickReference": {
        "miri_py/core/types.py",
        "miri_py/builders/manifest_builder.py",
    },
    "AdvisorySource": {
        "miri_py/cli/describe.py",
        "miri_py/linter/checks/implementations/_shared.py",
    },
    "SupportBlock": {
        "miri_py/core/generation/lifecycle.py",
        "miri_py/linter/checks/implementations/_shared.py",
    },
    # The legacy discovery engine beside its replacement.
    "WheelDiscoveryEngine": {
        "miri_py/linter/wheel_discovery.py",
        "miri_py/linter/discovery/engine.py",
    },
    "WheelDiscoveryResult": {
        "miri_py/linter/wheel_discovery.py",
        "miri_py/linter/discovery/models.py",
    },
}


def defined_classes() -> dict[str, set[str]]:
    """Every class name in the package, by the modules defining it."""
    seen: dict[str, set[str]] = collections.defaultdict(set)
    for path in SRC.rglob("*.py"):
        if "__pycache__" in str(path):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                seen[node.name].add(path.relative_to(SRC).as_posix())
    return {name: paths for name, paths in seen.items() if len(paths) > 1}


@pytest.mark.unit
class TestDuplicateClassNames:
    """The set is pinned; growing it is a decision."""

    def test_no_new_duplicate_names(self):
        """A new pair is silent until the two classes meet."""
        found = defined_classes()
        added = sorted(set(found) - set(KNOWN_DUPLICATES))
        assert not added, (
            f"new duplicate class names: {added}. Two classes of one name "
            "compare unequal under pydantic and isinstance; if they meet on "
            "a call path the failure is a validation error naming the type "
            "it was given. Merge them, or add them here deliberately."
        )

    def test_the_known_list_has_not_gone_stale(self):
        """A name merged away must leave the list."""
        found = defined_classes()
        gone = sorted(set(KNOWN_DUPLICATES) - set(found))
        assert not gone, (
            f"no longer duplicated: {gone}. Remove them from "
            "KNOWN_DUPLICATES so the ratchet keeps its grip."
        )

    def test_bandit_issue_is_not_in_the_list(self):
        """It was, and it crashed CI. It is one class now."""
        assert "BanditIssue" not in defined_classes()
        assert "BanditSeverity" not in defined_classes()
