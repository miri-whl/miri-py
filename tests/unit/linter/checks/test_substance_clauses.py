"""Files must have content, not just names.

Three checks tested that a file was present and stopped there, while
their own definitions declare a clause about what is in it. A wheel
could ship a zero-byte `agent-metadata/api-graph.json`, a
`quickstart.py` holding nothing but a comment, and a
`docs/api_reference.md` reading `# API`, and pass all three.
"""

from pathlib import Path

import pytest

from miri_py.features.score.engine import CheckRegistry, OutcomeStatus
from miri_py.features.score.engine.runner import run_checks
from tests.unit.linter.checks.test_deprecation_coherence import COHERENT_OVERRIDES
from tests.unit.linter.checks.test_examples_discovery import RICH_OVERRIDES
from tests.unit.linter.checks.test_implementations import build_wheel

BASE = {**RICH_OVERRIDES, **COHERENT_OVERRIDES}


@pytest.fixture(scope="module")
def registry() -> CheckRegistry:
    """Load the vendored registry once per module."""
    return CheckRegistry.load()


def outcome(tmp_path: Path, registry: CheckRegistry, check_id: str, overrides: dict):
    """One check's outcome for the rich fixture plus overrides."""
    wheel = build_wheel(tmp_path, {**BASE, **overrides})
    return next(o for o in run_checks(wheel, registry) if o.check_id == check_id)


@pytest.mark.unit
class TestAgentMetadataSubstance:
    """MIRI-PY-006: present but unreadable is not present."""

    def test_the_rich_fixture_passes(self, tmp_path: Path, registry: CheckRegistry):
        """A real agent-metadata directory still passes."""
        assert (
            outcome(tmp_path, registry, "MIRI-PY-006", {}).status
            is OutcomeStatus.PASSED
        )

    def test_a_zero_byte_file_fails(self, tmp_path: Path, registry: CheckRegistry):
        """Clause 3: files present but unreadable (zero-byte)."""
        result = outcome(
            tmp_path,
            registry,
            "MIRI-PY-006",
            {"example_pkg/agent-metadata/api-graph.json": ""},
        )
        assert result.status is OutcomeStatus.FAILED
        assert "zero-byte" in result.violations[0].message

    def test_a_directory_of_unspecified_files_fails(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """Clause 2: none of the files the specification defines."""
        result = outcome(
            tmp_path,
            registry,
            "MIRI-PY-006",
            {
                "example_pkg/agent-metadata/sdk-manifest.json": None,
                "example_pkg/agent-metadata/usage-patterns.json": None,
                "example_pkg/agent-metadata/lifecycle.json": None,
                "example_pkg/agent-metadata/migration-guide.json": None,
                "example_pkg/agent-metadata/notes.txt": "unrelated\n",
            },
        )
        assert result.status is OutcomeStatus.FAILED
        assert "none of the files" in result.violations[0].message


@pytest.mark.unit
class TestQuickstartSubstance:
    """MIRI-PY-014: a quickstart shows the package being used."""

    def test_the_rich_fixture_passes(self, tmp_path: Path, registry: CheckRegistry):
        """A quickstart that imports its package passes."""
        assert (
            outcome(tmp_path, registry, "MIRI-PY-014", {}).status
            is OutcomeStatus.PASSED
        )

    @pytest.mark.parametrize(
        "body",
        ["", "pass\n", "# TODO\n", '"""Later."""\n'],
        ids=["empty", "pass", "comment", "docstring"],
    )
    def test_an_empty_stub_fails(
        self, tmp_path: Path, registry: CheckRegistry, body: str
    ):
        """Clause 3: contains no executable statements."""
        result = outcome(
            tmp_path,
            registry,
            "MIRI-PY-014",
            {"example_pkg/examples/quickstart.py": body},
        )
        assert result.status is OutcomeStatus.FAILED
        assert "no executable statements" in result.violations[0].message

    def test_not_importing_its_own_package_fails(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """Clause 3: never imports the package it ships in."""
        result = outcome(
            tmp_path,
            registry,
            "MIRI-PY-014",
            {"example_pkg/examples/quickstart.py": "import json\nprint(json)\n"},
        )
        assert result.status is OutcomeStatus.FAILED
        assert "never imports" in result.violations[0].message

    def test_a_relative_import_counts(self, tmp_path: Path, registry: CheckRegistry):
        """An example inside the package may import it relatively."""
        result = outcome(
            tmp_path,
            registry,
            "MIRI-PY-014",
            {
                "example_pkg/examples/quickstart.py": "from .. import __version__\nprint(__version__)\n"
            },
        )
        assert result.status is OutcomeStatus.PASSED

    def test_an_unparsable_quickstart_fails(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """A file that does not parse demonstrates nothing."""
        result = outcome(
            tmp_path,
            registry,
            "MIRI-PY-014",
            {"example_pkg/examples/quickstart.py": "def broken(\n"},
        )
        assert result.status is OutcomeStatus.FAILED
        assert "does not parse" in result.violations[0].message


@pytest.mark.unit
class TestEmbeddedDocsSubstance:
    """MIRI-PY-037: a heading is not documentation."""

    def test_the_rich_fixture_passes(self, tmp_path: Path, registry: CheckRegistry):
        """Docs with body content pass."""
        assert (
            outcome(tmp_path, registry, "MIRI-PY-037", {}).status
            is OutcomeStatus.PASSED
        )

    def test_zero_length_docs_fail(self, tmp_path: Path, registry: CheckRegistry):
        """Clause 3: zero-length."""
        result = outcome(
            tmp_path,
            registry,
            "MIRI-PY-037",
            {
                "example_pkg/docs/api_reference.md": "",
                "example_pkg/docs/troubleshooting.md": "",
            },
        )
        assert result.status is OutcomeStatus.FAILED
        assert "zero-length" in result.violations[0].message

    def test_headings_with_no_body_fail(self, tmp_path: Path, registry: CheckRegistry):
        """Clause 3: headings with no body content.

        This was the project's own fixture, which is how the clause went
        unimplemented for so long.
        """
        result = outcome(
            tmp_path,
            registry,
            "MIRI-PY-037",
            {
                "example_pkg/docs/api_reference.md": "# API\n",
                "example_pkg/docs/troubleshooting.md": "# Help\n",
            },
        )
        assert result.status is OutcomeStatus.FAILED
        assert "no body content" in result.violations[0].message
