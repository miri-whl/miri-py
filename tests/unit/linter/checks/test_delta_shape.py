"""Unit tests for the third case in MIRI-PY-043's measured delta.

The check's MUST reads "added to, removed from, **or changed in**
`sdk-manifest.json` `api_index`". We implemented the first two: the
delta was a set difference over api_index KEYS, so a release could
change the type, parameters and return of every symbol it ships, say
nothing about any of them in its changelog, and pass a MUST worth 2.

The standard names this as the expensive class — 128 of 270 measured
real API updates were modifications rather than additions or removals,
and it is the class that produces generated code mixing old and new API,
because the name still resolves and the call is wrong.

The standard's own clause says `type` or "signature-bearing fields", and
the field it has in mind is `signature`, which is optional in
`sdk-manifest-v1`, absent from the standard's sample SDK and absent from
what we generate. A comparison keyed on `signature` alone would
therefore never fire, which is why these tests drive `type`,
`parameters` and `returns` — the signature-bearing fields we do
populate. Every test here fails against a key-set delta.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Final

import pytest

from miri_py.features.score.engine import CheckRegistry, OutcomeStatus, SkipReason
from miri_py.features.score.engine.runner import run_checks
from tests.unit.linter.checks.test_implementations import VALID_MANIFEST, build_wheel

DELTA_CHECK: Final[str] = "MIRI-PY-043"
MANIFEST_PATH: Final[str] = "example_pkg/agent-metadata/sdk-manifest.json"
CHANGELOG_PATH: Final[str] = "example_pkg/agent-metadata/changelog.json"

#: One symbol, one shape. Every test below changes exactly one field of
#: it, so what the check reacted to is never ambiguous.
BASE_ENTRY: Final[dict[str, Any]] = {
    "type": "function",
    "purpose": "greet a caller by name",
    "parameters": [{"name": "name", "type": "str"}],
    "returns": "str",
}


def _manifest(entries: dict[str, dict[str, Any]]) -> str:
    """A valid manifest whose api_index is exactly these entries.

    Args:
        entries: api_index, name to entry.

    Returns:
        The serialized manifest.
    """
    return json.dumps(dict(VALID_MANIFEST, api_index=entries))


def _changelog(*symbols: str) -> str:
    """A valid changelog whose newest release names these symbols.

    Args:
        symbols: What `releases[0]` announces as changed.

    Returns:
        The serialized document.
    """
    release: dict[str, Any] = {"version": "1.1.0"}
    if symbols:
        release["changed"] = [{"summary": "reshaped", "symbols": list(symbols)}]
    return json.dumps(
        {
            "$schema": "https://miri-whl.github.io/schemas/changelog-v1.json",
            "schema_version": "1",
            "generated_at": "2026-09-20T00:00:00Z",
            "releases": [release],
        }
    )


def _wheel(
    tmp_path: Path,
    label: str,
    entries: dict[str, dict[str, Any]],
    announced: tuple[str, ...] = (),
) -> Path:
    """Build a wheel with this api_index and changelog.

    Args:
        tmp_path: The test's directory.
        label: A subdirectory name, unique per wheel.
        entries: The api_index to ship.
        announced: Symbols the changelog names as changed.

    Returns:
        The built wheel.
    """
    subdir = tmp_path / label
    subdir.mkdir()
    return build_wheel(
        subdir,
        {
            MANIFEST_PATH: _manifest(entries),
            CHANGELOG_PATH: _changelog(*announced),
        },
    )


@pytest.fixture(name="registry", scope="module")
def _registry() -> CheckRegistry:
    """The vendored registry, loaded once.

    Returns:
        The registry.
    """
    return CheckRegistry.load()


def _delta_outcome(current: Path, previous: Path, registry: CheckRegistry):
    """Run the checks and return the 043 outcome.

    Args:
        current: The wheel under test.
        previous: The prior release.
        registry: The vendored registry.

    Returns:
        The MIRI-PY-043 outcome.
    """
    outcomes = run_checks(current, registry, previous_wheel_path=previous)
    return {outcome.check_id: outcome for outcome in outcomes}[DELTA_CHECK]


def _reshaped(**changes: Any) -> dict[str, dict[str, Any]]:
    """The base api_index with one symbol's shape altered.

    Args:
        changes: Fields to override on the single entry.

    Returns:
        A one-entry api_index.
    """
    return {"greet": {**BASE_ENTRY, **changes}}


@pytest.mark.unit
class TestAChangedInterfaceIsPartOfTheDelta:
    """A symbol keeping its name and changing shape must be reported."""

    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("type", "class"),
            ("parameters", [{"name": "name", "type": "bytes"}]),
            ("parameters", [{"name": "name", "type": "str"}, {"name": "loud"}]),
            ("returns", "bytes"),
            ("signature", "(name: str) -> str"),
        ],
    )
    def test_an_unannounced_shape_change_fails(
        self, tmp_path: Path, registry: CheckRegistry, field: str, value: Any
    ) -> None:
        """Each signature-bearing field, changed and unmentioned, fails.

        A key-set delta passes every one of these: the name `greet` is
        present in both releases, so the symmetric difference is empty
        and the check reports nothing to cover.
        """
        previous = _wheel(tmp_path, f"prev_{field}_{hash(str(value))}", _reshaped())
        current = _wheel(
            tmp_path, f"curr_{field}_{hash(str(value))}", _reshaped(**{field: value})
        )

        outcome = _delta_outcome(current, previous, registry)

        assert (
            outcome.status is OutcomeStatus.FAILED
        ), f"changing {field} went unreported — the delta is still keyed on names"
        assert outcome.population == 1
        message = outcome.violations[0].message
        assert "greet" in message
        assert "changed the shape of" in message

    def test_an_announced_shape_change_passes(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """Naming the symbol in `releases[0]` is what the check asks for."""
        previous = _wheel(tmp_path, "prev_ok", _reshaped())
        current = _wheel(
            tmp_path, "curr_ok", _reshaped(returns="bytes"), announced=("greet",)
        )

        outcome = _delta_outcome(current, previous, registry)

        assert outcome.status is OutcomeStatus.PASSED


@pytest.mark.unit
class TestWhatIsNotAnApiChange:
    """The check must not fire on edits a consumer cannot observe."""

    def test_rewording_the_purpose_is_not_a_delta(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """Prose is not an interface.

        `purpose` is the field most likely to be regenerated on any
        build. Counting it would make this MUST fire on documentation
        edits, which is how a check earns a reputation for noise and
        gets suppressed — the failure mode that costs more than the gap
        being closed.
        """
        previous = _wheel(tmp_path, "prev_prose", _reshaped())
        current = _wheel(
            tmp_path, "curr_prose", _reshaped(purpose="say hello to a caller")
        )

        outcome = _delta_outcome(current, previous, registry)

        assert outcome.status is OutcomeStatus.SKIPPED
        assert outcome.skip_reason is SkipReason.CONDITION_NOT_APPLICABLE

    def test_an_unchanged_surface_is_not_applicable(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """Two identical indexes measure no delta, so nothing is owed."""
        previous = _wheel(tmp_path, "prev_same", _reshaped())
        current = _wheel(tmp_path, "curr_same", _reshaped())

        outcome = _delta_outcome(current, previous, registry)

        assert outcome.status is OutcomeStatus.SKIPPED
        assert outcome.skip_reason is SkipReason.CONDITION_NOT_APPLICABLE


@pytest.mark.unit
class TestTheOtherTwoCasesStillHold:
    """Adding and removing were already covered and must stay covered."""

    def test_an_unannounced_addition_still_fails(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """A gained symbol reports as gained, not as reshaped."""
        previous = _wheel(tmp_path, "prev_add", _reshaped())
        current = _wheel(
            tmp_path, "curr_add", {**_reshaped(), "shout": dict(BASE_ENTRY)}
        )

        outcome = _delta_outcome(current, previous, registry)

        assert outcome.status is OutcomeStatus.FAILED
        assert "gained" in outcome.violations[0].message
        assert "shout" in outcome.violations[0].message

    def test_an_unannounced_removal_still_fails(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """A lost symbol reports as lost."""
        previous = _wheel(
            tmp_path, "prev_rm", {**_reshaped(), "shout": dict(BASE_ENTRY)}
        )
        current = _wheel(tmp_path, "curr_rm", _reshaped())

        outcome = _delta_outcome(current, previous, registry)

        assert outcome.status is OutcomeStatus.FAILED
        assert "lost" in outcome.violations[0].message
        assert "shout" in outcome.violations[0].message

    def test_all_three_kinds_count_toward_the_population(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """The violation unit counts every interface in the delta.

        One added, one removed and one reshaped is a population of three.
        Under a key-set delta it was two, so the density this check
        reports was measured against the wrong denominator as well.
        """
        previous = _wheel(
            tmp_path, "prev_all", {**_reshaped(), "dropped": dict(BASE_ENTRY)}
        )
        current = _wheel(
            tmp_path,
            "curr_all",
            {**_reshaped(returns="bytes"), "added": dict(BASE_ENTRY)},
        )

        outcome = _delta_outcome(current, previous, registry)

        assert outcome.status is OutcomeStatus.FAILED
        assert outcome.population == 3
        reported = {violation.message.split("'")[1] for violation in outcome.violations}
        assert reported == {"greet", "dropped", "added"}
