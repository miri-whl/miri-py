"""Unit tests for the execution-required checks (015, 035, 036, 040)."""

import json
from pathlib import Path

import pytest

from miri_framework.engine.findings import SkipReason
from miri_py.features.score.engine import CheckRegistry, OutcomeStatus
from miri_py.features.score.engine.context import WheelContext
from miri_py.features.score.engine.runner import LinterCapabilities, run_checks
from tests.unit.linter.checks.test_implementations import VALID_MANIFEST, build_wheel

DISCOVERY_INIT = '''"""Executable fixture package with discovery APIs."""
from pathlib import Path

_ROOT = Path(__file__).parent


def greet(name):
    """Greet someone by name.

    This package shares VALID_MANIFEST with the base fixture, and
    MIRI-PY-036 resolves every api_index entry against the installed
    surface — so both packages must define what the one manifest
    indexes.
    """
    return f"hello {name}"


def get_examples_dir():
    """Examples directory."""
    return _ROOT / "examples"


def get_docs_dir():
    """Docs directory."""
    return _ROOT / "docs"


def get_templates_dir():
    """Templates directory."""
    return _ROOT / "templates"


def get_agent_metadata():
    """Agent metadata mapping."""
    return {"sdk_version": "1.2.0"}


def list_examples():
    """Example names."""
    return ["quickstart"]


def show_quickstart():
    """Quickstart source."""
    return "print('hi')"


def get_usage_guide():
    """Usage guide text."""
    return "use it"
'''

RUNNABLE_EXAMPLE = '''"""Runs clean in the sandbox."""
try:
    value = 21 * 2
except ValueError:
    raise
print(value)
'''

#: The surface DISCOVERY_INIT adds beyond the base fixture's `greet`.
#: MIRI-PY-036 reads api_index in BOTH directions since 0.8.0, so a
#: fixture standing in for a conforming wheel has to describe what it
#: exposes — and a §6.1 implementation is exposed: the functions are
#: defined in the package's own `__init__.py` and importable from it,
#: which is what Agent Metadata §5.4 makes public. Leaving them out
#: made this fixture fail the reverse direction, correctly.
DISCOVERY_SURFACE = {
    name: {"type": "function", "purpose": f"{name}() from the §6.1 contract."}
    for name in (
        "get_examples_dir",
        "get_docs_dir",
        "get_templates_dir",
        "get_agent_metadata",
        "list_examples",
        "show_quickstart",
        "get_usage_guide",
    )
}

DISCOVERY_MANIFEST = json.dumps(
    {
        **VALID_MANIFEST,
        "api_index": {**VALID_MANIFEST["api_index"], **DISCOVERY_SURFACE},
    }
)

EXECUTION_OVERRIDES = {
    "example_pkg/__init__.py": DISCOVERY_INIT,
    "example_pkg/examples/quickstart.py": RUNNABLE_EXAMPLE,
    "example_pkg/agent-metadata/sdk-manifest.json": DISCOVERY_MANIFEST,
}

EXECUTE = LinterCapabilities(execution=True)


def outcome_map_exec(wheel_path: Path, registry: CheckRegistry) -> dict:
    """Run all checks with the execution capability enabled."""
    return {
        outcome.check_id: outcome
        for outcome in run_checks(wheel_path, registry, EXECUTE)
    }


@pytest.fixture(scope="module")
def registry() -> CheckRegistry:
    """Load the vendored registry once per module."""
    return CheckRegistry.load()


@pytest.mark.unit
@pytest.mark.slow
class TestExecutableWheel:
    """A wheel built for execution passes all four sandbox checks."""

    def test_execution_checks_pass(self, tmp_path: Path, registry: CheckRegistry):
        """015/036/040 pass; 035 is not applicable with no markers.

        035 used to report a vacuous pass here — the docstring said so —
        for a wheel that marks nothing deprecated and so can raise no
        deprecation warning.
        """
        wheel = build_wheel(tmp_path, EXECUTION_OVERRIDES)
        outcomes = outcome_map_exec(wheel, registry)
        for check_id in ["MIRI-PY-015", "MIRI-PY-036", "MIRI-PY-040"]:
            assert outcomes[check_id].status is OutcomeStatus.PASSED, (
                check_id,
                outcomes[check_id].violations,
            )
        assert outcomes["MIRI-PY-035"].status is OutcomeStatus.SKIPPED
        assert (
            outcomes["MIRI-PY-035"].skip_reason is SkipReason.CONDITION_NOT_APPLICABLE
        )
        assert outcomes["MIRI-PY-035"].counts_full_weight


@pytest.mark.unit
@pytest.mark.slow
class TestExamplesRunnable:
    """MIRI-PY-015 failure and exemption paths."""

    def test_broken_example_counted_with_population(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """A failing example is one violation; population is the total."""
        overrides = dict(EXECUTION_OVERRIDES)
        overrides["example_pkg/examples/broken.py"] = "import does_not_exist_xyz\n"
        wheel = build_wheel(tmp_path, overrides)
        outcome = outcome_map_exec(wheel, registry)["MIRI-PY-015"]
        assert outcome.status is OutcomeStatus.FAILED
        assert len(outcome.violations) == 1
        assert outcome.population == 2
        assert "does_not_exist_xyz" in outcome.violations[0].message

    def test_socket_subclassing_imports_survive(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """ssl subclasses socket.socket at import — the block must not break it."""
        overrides = dict(EXECUTION_OVERRIDES)
        overrides["example_pkg/examples/uses_ssl.py"] = (
            "import ssl\nprint(ssl.PROTOCOL_TLS_CLIENT)\n"
        )
        wheel = build_wheel(tmp_path, overrides)
        outcome = outcome_map_exec(wheel, registry)["MIRI-PY-015"]
        assert outcome.status is OutcomeStatus.PASSED, outcome.violations

    def test_credential_examples_compile_only(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """Credential-requiring examples are exempt from execution."""
        overrides = dict(EXECUTION_OVERRIDES)
        overrides["example_pkg/examples/api_call.py"] = (
            'import os\nkey = os.environ["SERVICE_API_KEY"]\n'
        )
        wheel = build_wheel(tmp_path, overrides)
        outcome = outcome_map_exec(wheel, registry)["MIRI-PY-015"]
        assert outcome.status is OutcomeStatus.PASSED

    def test_network_is_blocked(self, tmp_path: Path, registry: CheckRegistry):
        """An example dialing out fails inside the sandbox."""
        overrides = dict(EXECUTION_OVERRIDES)
        overrides["example_pkg/examples/phones_home.py"] = (
            "import socket\n"
            "socket.create_connection(('example.com', 443), timeout=2)\n"
        )
        wheel = build_wheel(tmp_path, overrides)
        outcome = outcome_map_exec(wheel, registry)["MIRI-PY-015"]
        assert outcome.status is OutcomeStatus.FAILED
        assert "network disabled" in outcome.violations[0].message


@pytest.mark.unit
@pytest.mark.slow
class TestRuntimeWarnings:
    """MIRI-PY-035: silent deprecations are caught at runtime."""

    def test_real_marker_warns(self, tmp_path: Path, registry: CheckRegistry):
        """typing_extensions.deprecated fires; 035 passes."""
        overrides = dict(EXECUTION_OVERRIDES)
        overrides["example_pkg/api.py"] = (
            "from typing_extensions import deprecated\n\n\n"
            '@deprecated("Use new_api instead; removed in 2.0")\n'
            "def old_api():\n"
            '    """Old."""\n'
        )
        wheel = build_wheel(tmp_path, overrides)
        assert (
            outcome_map_exec(wheel, registry)["MIRI-PY-035"].status
            is OutcomeStatus.PASSED
        )

    def test_silent_marker_fails(self, tmp_path: Path, registry: CheckRegistry):
        """A decorator named deprecated that never warns is a violation."""
        overrides = dict(EXECUTION_OVERRIDES)
        overrides["example_pkg/api.py"] = (
            "def deprecated(message):\n"
            '    """Fake marker that stays silent."""\n'
            "    def wrap(func):\n"
            "        return func\n"
            "    return wrap\n\n\n"
            '@deprecated("Use new_api instead; removed in 2.0")\n'
            "def old_api():\n"
            '    """Old."""\n'
        )
        wheel = build_wheel(tmp_path, overrides)
        outcome = outcome_map_exec(wheel, registry)["MIRI-PY-035"]
        assert outcome.status is OutcomeStatus.FAILED
        assert outcome.population == 1
        assert "no DeprecationWarning" in outcome.violations[0].message


@pytest.mark.unit
@pytest.mark.slow
class TestDiscoveryAndDegradation:
    """MIRI-PY-036/040 failure paths."""

    def test_missing_discovery_functions_fail(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """The bare fixture __init__ lacks the seven spec functions."""
        wheel = build_wheel(tmp_path)
        outcome = outcome_map_exec(wheel, registry)["MIRI-PY-036"]
        assert outcome.status is OutcomeStatus.FAILED
        assert "get_examples_dir" in outcome.violations[0].message

    def test_metadata_dependent_import_fails_degradation(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """An __init__ that reads agent-metadata at import time fails 040."""
        overrides = dict(EXECUTION_OVERRIDES)
        overrides["example_pkg/__init__.py"] = (
            '"""Reads its own metadata at import time — degrades badly."""\n'
            "from pathlib import Path\n\n"
            "_MANIFEST = (\n"
            '    Path(__file__).parent / "agent-metadata" / "sdk-manifest.json"\n'
            ").read_text()\n"
        )
        wheel = build_wheel(tmp_path, overrides)
        outcomes = outcome_map_exec(wheel, registry)
        outcome = outcomes["MIRI-PY-040"]
        assert outcome.status is OutcomeStatus.FAILED
        assert "stripped" in outcome.violations[0].message


@pytest.mark.unit
@pytest.mark.slow
class TestMethodMarkerResolution:
    """MIRI-PY-035 must resolve module.Class.method names via prefix import."""

    def test_deprecated_method_resolves_and_warns(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """A @deprecated method must not be reported 'unresolvable'."""
        overrides = dict(EXECUTION_OVERRIDES)
        overrides["example_pkg/api.py"] = (
            "from typing_extensions import deprecated\n\n\n"
            "class Client:\n"
            '    """Client."""\n\n'
            '    @deprecated("Use query instead; removed in 2.0")\n'
            "    def old_method(self):\n"
            '        """Old."""\n'
        )
        wheel = build_wheel(tmp_path, overrides)
        outcome = outcome_map_exec(wheel, registry)["MIRI-PY-035"]
        assert outcome.status is OutcomeStatus.PASSED, outcome.violations


@pytest.mark.unit
@pytest.mark.slow
class TestManifestSurfaceVerification:
    """MIRI-PY-036 v0.2 clause: api_index must match the installed surface."""

    def _manifest(self, api_index: dict) -> str:
        """A manifest indexing `api_index` on top of the §6.1 surface.

        The discovery entries are folded in rather than named per test,
        because every one of these wheels ships DISCOVERY_INIT and the
        0.8.0 reverse-direction clause would otherwise report the same
        seven undescribed functions in each — a finding about the
        fixture, drowning the one the test is about. `greet` comes in
        for the same reason: it is defined in the fixture's
        `__init__.py` whatever this index says about it.

        Args:
            api_index: The entries under test.

        Returns:
            The serialized document.
        """
        return json.dumps(
            {
                "sdk_version": "1.2.0",
                "generated_at": "2026-08-18T12:00:00Z",
                "miri_version": "1.0",
                "quick_reference": {
                    "primary_classes": [],
                    "key_methods": [],
                    "common_imports": [],
                },
                "api_index": {
                    **VALID_MANIFEST["api_index"],
                    **DISCOVERY_SURFACE,
                    **api_index,
                },
            }
        )

    def test_phantom_entry_fails(self, tmp_path: Path, registry: CheckRegistry):
        """A manifest naming an API the wheel does not ship fails 036."""
        overrides = dict(EXECUTION_OVERRIDES)
        overrides["example_pkg/agent-metadata/sdk-manifest.json"] = self._manifest(
            {"GhostClient": {"type": "class", "purpose": "", "methods": {}}}
        )
        wheel = build_wheel(tmp_path, overrides)
        outcome = outcome_map_exec(wheel, registry)["MIRI-PY-036"]
        assert outcome.status is OutcomeStatus.FAILED
        assert any("GhostClient" in v.message for v in outcome.violations)

    def test_real_entry_with_matching_signature_passes(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """Entries resolving with agreeing signatures pass."""
        overrides = dict(EXECUTION_OVERRIDES)
        overrides["example_pkg/api.py"] = (
            "def fetch(url, timeout=10):\n"
            '    """Fetch."""\n'
            "    return url, timeout\n"
        )
        overrides["example_pkg/agent-metadata/sdk-manifest.json"] = self._manifest(
            {
                "fetch": {
                    "type": "function",
                    "purpose": "Fetch.",
                    "file": "api.py",
                    "parameters": [{"name": "url"}, {"name": "timeout"}],
                    "returns": "tuple",
                }
            }
        )
        wheel = build_wheel(tmp_path, overrides)
        outcome = outcome_map_exec(wheel, registry)["MIRI-PY-036"]
        assert outcome.status is OutcomeStatus.PASSED, outcome.violations

    def test_signature_disagreement_fails(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """A declared parameter absent from the real signature fails."""
        overrides = dict(EXECUTION_OVERRIDES)
        overrides["example_pkg/api.py"] = (
            "def fetch(url):\n" '    """Fetch."""\n' "    return url\n"
        )
        overrides["example_pkg/agent-metadata/sdk-manifest.json"] = self._manifest(
            {
                "fetch": {
                    "type": "function",
                    "purpose": "Fetch.",
                    "file": "api.py",
                    "parameters": [{"name": "url"}, {"name": "retries"}],
                    "returns": "str",
                }
            }
        )
        wheel = build_wheel(tmp_path, overrides)
        outcome = outcome_map_exec(wheel, registry)["MIRI-PY-036"]
        assert outcome.status is OutcomeStatus.FAILED
        assert any("retries" in v.message for v in outcome.violations)


class TestMultiPackageWheel:
    """A wheel may ship several top-level packages; the MAIN one wins.

    Caught live by the Stage B2 split: miri-py began shipping
    `miri_framework` beside `miri_py`, `top_level.txt` sorts
    alphabetically, and both `package_import_name` and
    `_top_level_package` took the first entry — so MIRI-PY-014 demanded
    the quickstart import the engine library, and the execution probes
    would have probed a package with no discovery functions. The main
    package is the candidate matching the wheel's own declared
    distribution name.
    """

    def _wheel(self, tmp_path: Path) -> Path:
        """The base fixture plus an extra library package sorting first."""
        return build_wheel(
            tmp_path,
            {
                "aaa_engine/__init__.py": "",
                "example_pkg-1.2.0.dist-info/top_level.txt": (
                    "aaa_engine\nexample_pkg\n"
                ),
            },
        )

    def test_the_declared_name_beats_file_order(self, tmp_path: Path) -> None:
        """example-pkg's main package is example_pkg, not aaa_engine."""
        context = WheelContext(self._wheel(tmp_path))
        assert context.import_name_candidates == ("aaa_engine", "example_pkg")
        assert context.package_import_name == "example_pkg"

    def test_the_probes_target_the_main_package(self, tmp_path: Path) -> None:
        """036/040 must probe the product, not the library beside it."""
        from miri_py.features.score.engine.implementations.execution import (
            _top_level_package,
        )

        assert _top_level_package(WheelContext(self._wheel(tmp_path))) == (
            "example_pkg"
        )

    def test_no_match_falls_back_to_first(self, tmp_path: Path) -> None:
        """A wheel whose packages all differ from its name keeps order."""
        wheel = build_wheel(
            tmp_path,
            {
                "example_pkg/__init__.py": None,
                "zzz_other/__init__.py": "",
                "example_pkg-1.2.0.dist-info/top_level.txt": "zzz_other\n",
            },
        )
        assert WheelContext(wheel).package_import_name == "zzz_other"
