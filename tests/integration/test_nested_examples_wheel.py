"""A wheel whose examples are grouped by topic must still be assessed.

`tests/fixtures/nested_examples/` is the layout a real SDK uses and the
one this suite never had: the only example fixture was two flat files in
a tree vendored from the standard, which carries a content hash and so
cannot be edited to add a shape.

Nesting broke four separate readers at one time or another, and each was
fixed where someone happened to be looking rather than across the
family: `core/validator.py` (miri-py #52), `_miri.py`'s `list_examples`,
`show_quickstart` in every template, and the Poetry `include` globs the
guide recommends (#35, #58).

So this scores a wheel built from that layout and asserts the things
nesting broke, end to end rather than per function.
"""

from __future__ import annotations

import hashlib
import zipfile
from pathlib import Path
from typing import Final

import pytest

PROJECT_ROOT: Final[Path] = Path(__file__).resolve().parents[2]
FIXTURE: Final[Path] = PROJECT_ROOT / "tests" / "fixtures" / "nested_examples"
PACKAGE: Final[str] = "nestedsdk"
DIST_INFO: Final[str] = "nestedsdk-1.0.0.dist-info"


@pytest.fixture(scope="module")
def nested_wheel(tmp_path_factory) -> Path:
    """Zip the fixture tree into a wheel.

    No build backend runs. The layout is what is under test, and a zip
    of it is the artifact every check reads, so invoking a backend would
    add a dependency and a minute without changing what is measured.

    Args:
        tmp_path_factory: pytest's session-scoped temp factory.

    Returns:
        The wheel's path.
    """
    members: dict[str, str] = {}
    for path in sorted(FIXTURE.rglob("*")):
        if path.is_file() and path.name != "README.md":
            members[str(path.relative_to(FIXTURE))] = path.read_text(encoding="utf-8")

    members[f"{DIST_INFO}/METADATA"] = (
        "Metadata-Version: 2.1\nName: nestedsdk\nVersion: 1.0.0\n"
    )
    members[f"{DIST_INFO}/WHEEL"] = (
        "Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\n"
    )
    record = [
        f"{name},sha256={hashlib.sha256(body.encode()).hexdigest()},{len(body)}"
        for name, body in members.items()
    ]
    record.append(f"{DIST_INFO}/RECORD,,")
    members[f"{DIST_INFO}/RECORD"] = "\n".join(record) + "\n"

    wheel = tmp_path_factory.mktemp("nested") / "nestedsdk-1.0.0-py3-none-any.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        for name, body in members.items():
            archive.writestr(name, body)
    return wheel


def _outcomes(wheel: Path) -> dict:
    """Score the wheel offline, keyed by check id.

    Args:
        wheel: The wheel to score.

    Returns:
        Outcomes by check id.
    """
    from miri_py.features.score.engine import get_registry
    from miri_py.features.score.engine.runner import LinterCapabilities, run_checks

    outcomes = run_checks(
        wheel,
        get_registry(),
        LinterCapabilities(execution=False, network=False),
    )
    return {outcome.check_id: outcome for outcome in outcomes}


@pytest.mark.integration
class TestNestingDoesNotHideExamples:
    """What the four readers each got wrong at some point."""

    def test_the_context_sees_the_nested_examples(self, nested_wheel: Path):
        """`discoverable_example_files` is what every check reads."""
        from miri_py.features.score.engine.context import WheelContext

        found = WheelContext(nested_wheel).discoverable_example_files
        assert f"{PACKAGE}/examples/getting_started/quickstart.py" in found
        assert f"{PACKAGE}/examples/packets/packet_metadata.py" in found

    def test_the_quickstart_check_accepts_a_grouped_quickstart(
        self, nested_wheel: Path
    ):
        """It matches any member ending `/quickstart.py`, not a path."""
        from miri_framework.engine.findings import OutcomeStatus
        from miri_py.features.score.engine import get_registry

        # Found by what it checks, not spelled. `src` carries a zero
        # ceiling for check-id literals and tests only fall, because a
        # literal couples the suite to the committee's numbering.
        quickstart_check = next(
            check
            for check in get_registry().active()
            if "quickstart" in check.name.lower()
        )
        outcome = _outcomes(nested_wheel)[quickstart_check.id]
        assert outcome.status is not OutcomeStatus.FAILED, (
            f"{quickstart_check.id} rejected a grouped quickstart: "
            f"{[v.message for v in outcome.violations]}"
        )

    def test_every_active_check_still_answers(self, nested_wheel: Path):
        """A shape nobody tested is where a check quietly declines."""
        from miri_py.features.score.engine import get_registry

        answered = set(_outcomes(nested_wheel))
        active = {check.id for check in get_registry().active()}
        assert answered == active, f"unanswered: {sorted(active - answered)}"

    def test_the_discovery_api_reports_them_with_their_topic(self):
        """What an agent asks the installed package directly."""
        import miri_py._miri as discovery

        examples = FIXTURE / PACKAGE / "examples"
        original = discovery.get_examples_dir
        try:
            discovery.get_examples_dir = lambda: examples
            listed = discovery.list_examples()
            assert "getting_started/quickstart" in listed
            assert "packets/packet_metadata" in listed
            assert "def main" in discovery.show_quickstart()
        finally:
            discovery.get_examples_dir = original


@pytest.mark.integration
class TestTheReadmeNamesThePackage:
    """The shipped README must name the distribution, not a directory.

    A build generating into `.generated/client-sdk-miri` titled the
    README `# client-sdk-miri agent metadata`, naming a build directory
    the reader has never seen rather than the package they installed
    (reported against 0.8.5, true of 0.8.4 too).
    """

    def test_a_directory_name_does_not_become_the_title(self, tmp_path: Path):
        """Generated in one name, declared as another."""
        from miri_py.features.generate.engine.generator import MetadataGenerator

        build_dir = tmp_path / "client-sdk-miri"
        build_dir.mkdir()
        for path in sorted((FIXTURE / PACKAGE).rglob("*")):
            if path.is_file():
                target = build_dir / PACKAGE / path.relative_to(FIXTURE / PACKAGE)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
        (build_dir / "pyproject.toml").write_text(
            "[build-system]\n"
            'requires = ["setuptools>=68"]\n'
            'build-backend = "setuptools.build_meta"\n\n'
            "[project]\n"
            'name = "patitur-sdk-api-client"\n'
            'version = "0.11.8"\n'
            'requires-python = ">=3.10"\n',
            encoding="utf-8",
        )

        MetadataGenerator(project_path=build_dir).generate_all_metadata()
        title = (
            (build_dir / PACKAGE / "agent-metadata" / "README.md")
            .read_text(encoding="utf-8")
            .splitlines()[0]
        )
        assert "patitur-sdk-api-client" in title
        assert "client-sdk-miri" not in title
