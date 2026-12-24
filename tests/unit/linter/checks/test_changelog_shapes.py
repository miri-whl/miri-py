"""A `changelog.json` the schema rejects still gets a sentence, not a crash.

MIRI-PY-041 fails such a document on its schema. The other three checks
that read it (042 to 044) run beside it, and until the changelog moved
onto a `Foreign` reader two shapes raised out of the whole run: a first
release written as a string (`AttributeError`) and `releases` written as
an object (`KeyError`). Every check in the wheel went unreported. These
tests pin that the run finishes, and that a value of the wrong type is
quoted as written instead of disappearing.

They match on the message, which only one check writes, rather than
naming the check: a check id in a test couples it to the standard's
vocabulary, and `scripts/check_id_audit.py` holds that count down.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Final

import pytest

from miri_framework.json_types import JsonValue
from miri_py.features.score.engine import CheckRegistry
from miri_py.features.score.engine.runner import run_checks
from tests.unit.linter.checks.test_implementations import build_wheel

CHANGELOG_PATH: Final[str] = "example_pkg/agent-metadata/changelog.json"
#: The version `build_wheel` gives every wheel.
WHEEL_VERSION: Final[str] = "1.2.0"
#: How MIRI-PY-042 reports a changelog with no newest release.
NO_NEWEST: Final[str] = (
    "releases[0] is missing or not an object, so no release describes this one"
)
#: How MIRI-PY-044 ends a report of a value where a name belongs.
NOT_A_NAME: Final[str] = "where a symbol name belongs"


@pytest.fixture(name="registry", scope="module")
def _registry() -> CheckRegistry:
    """The vendored registry, loaded once.

    Returns:
        The registry.
    """
    return CheckRegistry.load()


def _messages(
    tmp_path: Path, releases: JsonValue, registry: CheckRegistry
) -> list[str]:
    """Run every check on a wheel shipping a changelog with these releases.

    Args:
        tmp_path: The test's directory.
        releases: The `releases` value, as written.
        registry: The vendored registry.

    Returns:
        Every violation message of the run, check by check.
    """
    document = {"schema_version": "1", "releases": releases}
    wheel = build_wheel(tmp_path, {CHANGELOG_PATH: json.dumps(document)})
    return [
        violation.message
        for outcome in run_checks(wheel, registry)
        for violation in outcome.violations
    ]


@pytest.mark.unit
class TestTheRunFinishes:
    """Shapes that used to raise out of every check."""

    @pytest.mark.parametrize(
        "releases",
        [
            pytest.param([WHEEL_VERSION, {"version": WHEEL_VERSION}], id="string"),
            pytest.param({"0": {"version": WHEEL_VERSION}}, id="object"),
        ],
    )
    def test_a_first_release_that_does_not_read_has_no_newest(
        self, tmp_path: Path, registry: CheckRegistry, releases: JsonValue
    ) -> None:
        """MIRI-PY-042 says no release describes this one.

        Args:
            tmp_path: The test's directory.
            registry: The vendored registry.
            releases: A `releases` whose first item isn't a release.
        """
        assert NO_NEWEST in _messages(tmp_path, releases, registry)


@pytest.mark.unit
class TestTheWrongTypeIsQuoted:
    """A value of the wrong type is reported as the document wrote it."""

    def test_a_version_that_is_not_a_string(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """MIRI-PY-042 quotes it, where it once read 12 as version 12.

        Args:
            tmp_path: The test's directory.
            registry: The vendored registry.
        """
        messages = _messages(tmp_path, [{"version": 12}], registry)

        assert "releases[0].version 12 is not a string" in messages

    def test_a_symbol_that_is_not_a_string(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """MIRI-PY-044 reports it, where it once passed in silence.

        Args:
            tmp_path: The test's directory.
            registry: The vendored registry.
        """
        releases: JsonValue = [
            {
                "version": WHEEL_VERSION,
                "added": [{"symbols": [7, "greet"]}],
                "removed": [{"symbol": {"name": "old"}}],
            }
        ]

        messages = _messages(tmp_path, releases, registry)

        assert [message for message in messages if message.endswith(NOT_A_NAME)] == [
            f"added gives 7 {NOT_A_NAME}",
            f"removed gives {{'name': 'old'}} {NOT_A_NAME}",
        ]
