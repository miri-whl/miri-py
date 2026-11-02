"""A wheel that is not on PyPI must not say it is.

`lifecycle.json` was written entirely from open-source defaults: a PyPI
purl, `distribution: "open-source"`, the public index as the registry,
public OSV as an authoritative advisory source, and the PyPI JSON API as
the update check. Nothing in the project said any of that. For a wheel
never published to PyPI every claim is false, and `MIRI-PY-018` to `023`
then passed on them, taking one reporter's package from 19% to 74%.

That is the worst direction for a conformance tool to be wrong in: it
rewarded statements nobody made. miri-py's own wheel claimed
`pkg:pypi/miri-py` with a PyPI update check while not being on PyPI, so
this was never a defect only other projects could hit.

`LifecycleBuilder.build` already took every one of these as a parameter.
The generator passed four of nine, so the rest fell to defaults.
`[tool.miri.lifecycle]` is the missing half.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Final

import pytest

from miri_py.core.generator import MetadataGenerator

PACKAGE: Final[str] = "privpkg"

#: An internal index, and the two vocabularies the schema pins:
#: `update_check.type` is one of pypi-json / pep700-index, and
#: `advisory_sources[].type` one of osv / osv-internal / osv-local.
PRIVATE_CONFIG: Final[str] = """
[tool.miri.lifecycle]
distribution = "private"
registry = "https://packages.internal.example/simple/"
update_check = { type = "pep700-index", url = "https://packages.internal.example/simple/privpkg/" }

[[tool.miri.lifecycle.advisory_sources]]
type = "osv-internal"
url = "https://security.internal.example/advisories"
authoritative = true
"""

PUBLIC_INDEX: Final[str] = "https://pypi.org/simple/"
PUBLIC_OSV: Final[str] = "https://api.osv.dev/v1/query"


def _project(root: Path, *, config: str = "") -> Path:
    """A package with an optional `[tool.miri.lifecycle]` table.

    Args:
        root: Where to build it.
        config: TOML appended to pyproject.toml.

    Returns:
        The project root.
    """
    package = root / PACKAGE
    package.mkdir(parents=True, exist_ok=True)
    (package / "__init__.py").write_text(
        '"""A package."""\n\n\ndef greet(name: str) -> str:\n'
        '    """Greet.\n\n    Args:\n        name: Who.\n\n'
        '    Returns:\n        The greeting.\n    """\n    return name\n'
    )
    (root / "pyproject.toml").write_text(
        f'[project]\nname = "{PACKAGE}"\nversion = "0.1.0"\n'
        f'requires-python = ">=3.11"\n{config}'
    )
    return root


def _lifecycle(root: Path) -> dict:
    """Generate and read the lifecycle document.

    Args:
        root: The project root.

    Returns:
        The parsed document.
    """
    MetadataGenerator(root).generate_lifecycle()
    written = root / PACKAGE / "agent-metadata" / "lifecycle.json"
    return json.loads(written.read_text())


@pytest.mark.unit
class TestAPrivateDistributionCanSaySo:
    """The table a producer had no way to write."""

    def test_the_declared_distribution_reaches_the_document(
        self, tmp_path: Path
    ) -> None:
        """`distribution` was hardcoded to open-source."""
        document = _lifecycle(_project(tmp_path / "p", config=PRIVATE_CONFIG))

        assert document["identity"]["distribution"] == "private"

    def test_the_internal_registry_replaces_pypi(self, tmp_path: Path) -> None:
        """Claiming the public index for a wheel never published there
        is a dependency-confusion signal, which is why the schema
        describes `registry` that way."""
        document = _lifecycle(_project(tmp_path / "r", config=PRIVATE_CONFIG))

        assert document["identity"]["registry"] != PUBLIC_INDEX
        assert "internal.example" in document["identity"]["registry"]

    def test_public_osv_is_not_claimed_as_authoritative(self, tmp_path: Path) -> None:
        """A private package's vulnerabilities are not in public OSV."""
        document = _lifecycle(_project(tmp_path / "a", config=PRIVATE_CONFIG))

        urls = [source["url"] for source in document["advisory_sources"]]
        assert PUBLIC_OSV not in urls

    def test_the_update_check_points_at_the_internal_index(
        self, tmp_path: Path
    ) -> None:
        """A consumer following the PyPI JSON URL learns nothing."""
        document = _lifecycle(_project(tmp_path / "u", config=PRIVATE_CONFIG))

        assert document["update_check"]["type"] == "pep700-index"
        assert "pypi.org" not in document["update_check"]["url"]


@pytest.mark.unit
class TestDeclaringNothingIsUnchanged:
    """The control. The fix is additive, so silence behaves as before.

    Without this, making the table work could have changed the document
    for every project that does not use it, and the first sign would
    have been a score moving for no stated reason.
    """

    def test_a_project_with_no_table_still_gets_the_defaults(
        self, tmp_path: Path
    ) -> None:
        """Open-source defaults remain the behaviour when unsaid."""
        document = _lifecycle(_project(tmp_path / "d"))

        assert document["identity"]["distribution"] == "open-source"
        assert document["identity"]["registry"] == PUBLIC_INDEX
