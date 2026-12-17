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

from miri_py.core.pyproject import LifecycleTable, MiriTable
from miri_py.features.generate.engine.generator import MetadataGenerator
from miri_py.features.validate.engine.validator import MiriValidator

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


@pytest.mark.unit
class TestAKeyTheTableCouldNotHear:
    """A declaration that was made, misspelled, and silently dropped.

    The table accepts unknown keys and nothing read them, so a producer
    who wrote `Purl` got no complaint and a `pkg:pypi/...` purl in their
    `lifecycle.json`. That is this file's own thesis arriving one
    keystroke over: the wheel says it is on PyPI, and this time the
    producer tried to say otherwise and was not heard.

    Warned rather than refused, because a key the standard adds before
    we support it is unknown here too, and failing that build would
    punish the same honesty the table exists to reward.
    """

    def test_a_misspelled_key_is_named_with_its_correction(self) -> None:
        """The near miss is reported, and says what was meant."""
        table = LifecycleTable.model_validate({"Purl": "pkg:generic/x@1.0"})

        unknown = table.unknown_keys()

        assert [key.name for key in unknown] == ["Purl"]
        assert unknown[0].did_you_mean == "purl"
        assert "did you mean purl?" in unknown[0].message()

    @pytest.mark.parametrize(
        ("written", "meant"),
        [
            ("prul", "purl"),
            ("purls", "purl"),
            ("registy", "registry"),
            ("advisory_source", "advisory_sources"),
            ("update-check", "update_check"),
        ],
    )
    def test_the_shapes_a_typo_actually_takes(self, written: str, meant: str) -> None:
        """A transposition, a plural, a dropped character, a hyphen.

        Args:
            written: What the file said.
            meant: The key it should have been.
        """
        table = LifecycleTable.model_validate({written: "x"})

        assert table.unknown_keys()[0].did_you_mean == meant

    def test_an_unrelated_key_is_not_guessed_at(self) -> None:
        """`sbom` is reported, without being paired with a real key.

        The guess is the part that can mislead. A key the standard may
        add later is not a misspelling of anything here, and answering
        "did you mean vex?" would send a producer to change a line that
        was never wrong.
        """
        unknown = LifecycleTable.model_validate({"sbom": "x"}).unknown_keys()

        assert unknown[0].did_you_mean == ""
        assert "did you mean" not in unknown[0].message()

    def test_a_correctly_spelled_table_reports_nothing(self) -> None:
        """The control: every defined key is recognised."""
        table = LifecycleTable.model_validate(
            {
                "distribution": "private",
                "purl": "pkg:generic/x@1.0",
                "registry": "https://packages.internal.example/simple/",
                "vex": "https://vex.internal.example/x.json",
            }
        )

        assert table.unknown_keys() == ()

    def test_generation_says_so_on_stderr(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """The warning reaches the person running the build.

        Said at generation and not only at validation because this is
        the moment the false claim is written, and `miri build` need not
        have validated first.

        Args:
            tmp_path: Where to build the project.
            capsys: Captures the generator's stderr.
        """
        root = _project(
            tmp_path / "d",
            config='\n[tool.miri.lifecycle]\nPurl = "pkg:generic/privpkg@0.1.0"\n',
        )

        _lifecycle(root)

        assert "did you mean purl?" in capsys.readouterr().err

    def test_the_consequence_the_warning_is_about(self, tmp_path: Path) -> None:
        """The misspelled purl still yields the PyPI default.

        The point of the warning, stated as the behaviour it explains:
        the document claims PyPI, which is the one thing the producer
        was trying to stop it saying. Pinning it here means a later
        change to refuse the key outright has to come past this test
        and say so.
        """
        root = _project(
            tmp_path / "d",
            config='\n[tool.miri.lifecycle]\nPurl = "pkg:generic/privpkg@0.1.0"\n',
        )

        document = _lifecycle(root)

        assert document["identity"]["purl"] == f"pkg:pypi/{PACKAGE}@0.1.0"

    def test_validation_reports_it_as_a_warning(self, tmp_path: Path) -> None:
        """`miri validate` surfaces it, and does not fail the project.

        Args:
            tmp_path: Where to build the project.
        """
        root = _project(
            tmp_path / "d",
            config=(
                '\n[tool.miri]\nenabled = true\nversion = "1.0"\n'
                '\n[tool.miri.lifecycle]\nPurl = "pkg:generic/privpkg@0.1.0"\n'
            ),
        )

        result = MiriValidator().validate_project(root)

        assert any("did you mean purl?" in warning for warning in result.warnings)
        assert not any("lifecycle" in error for error in result.errors)


@pytest.mark.unit
class TestTheTableNameItselfCanBeMisspelled:
    """`[tool.miri.lifecyle]` drops every field at once.

    The same defect one level up, and strictly worse: a misspelled key
    costs one claim, a misspelled table costs all of them, and the
    document reverts to the full set of PyPI defaults the producer wrote
    the table to replace.

    Narrower rule here than inside the table. `[tool.miri]` allows extra
    keys on purpose — its docstring says a key we do not read must not
    cost a producer their file — so only a key that looks like one of
    ours is evidence of a mistake.
    """

    @pytest.mark.parametrize("written", ["lifecyle", "Lifecycle", "lifecycl"])
    def test_a_near_miss_of_the_table_name_is_reported(self, written: str) -> None:
        """Three ways to not quite write `lifecycle`.

        Args:
            written: The misspelling under test.
        """
        table = MiriTable.model_validate({written: {"purl": "pkg:generic/x@1.0"}})

        unknown = table.unknown_keys()

        assert [key.did_you_mean for key in unknown] == ["lifecycle"]
        assert "[tool.miri]" in unknown[0].message()

    @pytest.mark.parametrize("written", ["my_own_setting", "ruff", "coverage"])
    def test_a_foreign_key_stays_silent(self, written: str) -> None:
        """Someone else's config in `[tool.miri]` is not our business.

        The asymmetry is the point. Reporting every unknown key here
        would turn a deliberate allowance into a stream of warnings
        about keys that were never ours.

        Args:
            written: A key that is not a misspelling of ours.
        """
        assert MiriTable.model_validate({written: "x"}).unknown_keys() == ()

    def test_the_whole_table_going_missing_is_the_consequence(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Every PyPI default returns, and the warning says why.

        Args:
            tmp_path: Where to build the project.
            capsys: Captures the generator's stderr.
        """
        root = _project(
            tmp_path / "d",
            config=(
                '\n[tool.miri.lifecyle]\ndistribution = "private"\n'
                'registry = "https://packages.internal.example/simple/"\n'
            ),
        )

        document = _lifecycle(root)

        assert "did you mean lifecycle?" in capsys.readouterr().err
        assert document["identity"]["distribution"] == "open-source"
        assert document["identity"]["registry"] == PUBLIC_INDEX
