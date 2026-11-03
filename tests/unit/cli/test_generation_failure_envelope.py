"""A failed generation says what it left on disk.

Reported as miri-py #29. `miri generate --json` failed on a package
whose `usage-patterns.json` could not be generated, and the envelope
carried no record of the four documents the run HAD written, plus the
`_miri.py` it created and the discovery block it appended to
`__init__.py`. A caller acting on that JSON believes the tree is
untouched.

The suggestion text was wrong in a way worth keeping a test on.
Generation does not stop at a failure: every planned document is
attempted, the failure is recorded, and the rest are still written. So
"documents written before the failure" misdescribes it twice — the tree
is partial throughout rather than complete up to a point, and the
earlier wording "stopped before writing anything" was flatly false.

`written` and `failed` are read from the filesystem rather than from
the generator, because the command holds its own instance and the one
that ran is out of reach. That is also the more useful answer: what is
on disk is what the caller has to deal with.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Final

import pytest
from click.testing import CliRunner

from miri_py.cli.main import miri

#: No `examples/`, so usage-patterns generation refuses rather than
#: writing a document the usage-patterns check would fail.
PYPROJECT: Final[str] = """[build-system]
requires = ["setuptools>=69"]
build-backend = "setuptools.build_meta"

[project]
name = "partial"
version = "1.0.0"
description = "One document cannot be generated."
requires-python = ">=3.11"

[tool.setuptools]
package-dir = {"" = "src"}
packages = ["partial"]
"""

SOURCE: Final[str] = '''"""Pkg."""

__all__ = ["sync"]


def sync(x: int) -> int:
    """Echo.

    Args:
        x: In.

    Returns:
        Out.
    """
    return x
'''


@pytest.fixture(name="envelope")
def _envelope(tmp_path: Path) -> dict:
    """The failure envelope of a partially-successful generation.

    Args:
        tmp_path: The test's directory.

    Returns:
        The parsed `error` object.
    """
    (tmp_path / "src" / "partial").mkdir(parents=True)
    (tmp_path / "pyproject.toml").write_text(PYPROJECT)
    (tmp_path / "src" / "partial" / "__init__.py").write_text(SOURCE)

    result = CliRunner(mix_stderr=False).invoke(
        miri, ["--json", "generate", str(tmp_path)]
    )

    assert result.exit_code == 1, result.stdout
    return json.loads(result.stdout)["error"]


@pytest.mark.unit
@pytest.mark.slow
class TestTheEnvelopeNamesWhatChanged:
    """#29: the caller has to be able to tell what is on disk."""

    def test_the_failed_document_is_listed(self, envelope: dict) -> None:
        """One name, and it is the one that could not be written."""
        assert envelope["details"]["failed"] == ["usage-patterns.json"]

    def test_the_written_documents_are_listed(self, envelope: dict) -> None:
        """The four the reporter found on disk after a failed run."""
        written = envelope["details"]["written"]

        assert "sdk-manifest.json" in written
        assert "lifecycle.json" in written

    def test_the_discovery_module_is_listed(self, envelope: dict) -> None:
        """`_miri.py` is the one a caller would not think to look for.

        It is not an `agent-metadata/` document, and the run also
        appends an import block to `__init__.py`. A caller told the
        tree was untouched leaves both behind.
        """
        assert "_miri.py" in envelope["details"]["written"]

    def test_nothing_is_in_both_lists(self, envelope: dict) -> None:
        """A document is written or it is not."""
        details = envelope["details"]

        assert not set(details["written"]) & set(details["failed"])


@pytest.mark.unit
@pytest.mark.slow
class TestTheSuggestionsDoNotMislead:
    """The half that was wrong rather than missing."""

    def test_no_suggestion_claims_nothing_was_written(self, envelope: dict) -> None:
        """The original text said generation "stopped before writing"."""
        joined = " ".join(envelope["suggestions"]).lower()

        assert "before writing anything" not in joined

    def test_no_suggestion_claims_a_stopping_point(self, envelope: dict) -> None:
        """ "written before the failure" implies one, and there is none.

        Every planned document is attempted, so what survives is
        partial throughout.
        """
        joined = " ".join(envelope["suggestions"]).lower()

        assert "before the failure" not in joined

    def test_a_suggestion_points_at_the_lists(self, envelope: dict) -> None:
        """A caller has to be told where the answer is."""
        joined = " ".join(envelope["suggestions"])

        assert "written" in joined and "failed" in joined
