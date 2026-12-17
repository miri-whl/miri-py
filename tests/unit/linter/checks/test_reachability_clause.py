"""The clause governs five checks, and each was free to re-derive it.

Standard 0.7.4 states it once, under *Reachability*:

    Every path a check requires of a wheel is relative to an installed
    import package, and is satisfied only when the installed package can
    open it.

It names the checks it governs — `MIRI-PY-006`, `014`, `015`, `037`,
`038` — and says why it needed saying: two checks said the opposite, and
the team that reported it had implemented the defect twice, three weeks
apart. A third and fourth instance turned up afterwards in `037` and
`038`, which is four times the same bug in checks that each decided for
themselves what "present" meant.

So this test does not name checks. It builds one wheel with every
required path inside the import package and one with every path routed
through the PEP 427 `.data` scheme, and asserts on the SET of checks
that change verdict. Whatever the clause governs today is covered;
whatever it governs after the next release is covered the day it lands,
without anyone remembering to extend a list.

That also keeps the CI check-id ratchet falling: a literal here would
couple this file to the committee's vocabulary by spelling, which is
exactly what the ratchet exists to drive down.
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path
from typing import Final

import pytest

from miri_py.features.score.engine import CheckRegistry, OutcomeStatus
from miri_py.features.score.engine.runner import run_checks
from tests.unit.linter.checks.test_implementations import (
    VALID_MANIFEST,
    build_wheel,
)

PACKAGE: Final[str] = "example_pkg"
DATA_SCHEME: Final[str] = "example_pkg-1.2.0.data/data"

#: Every directory the clause's checks require a path inside. Paths are
#: written once and placed two ways, so the arms differ in location and
#: in nothing else.
REQUIRED_PATHS: Final[dict[str, str]] = {
    "agent-metadata/sdk-manifest.json": json.dumps(VALID_MANIFEST),
    "examples/quickstart.py": (
        '"""Quickstart."""\n\nimport example_pkg\n\n'
        'print(example_pkg.greet("world"))\n'
    ),
    "docs/api_reference.md": "# API\n\nBody text so this is not a stub.\n",
    "docs/troubleshooting.md": "# Trouble\n\nBody text so this is not a stub.\n",
    "templates/report.py": '"""A template."""\n\nVALUE = "{placeholder}"\n',
}


def _wheel(tmp_path: Path, *, attached: bool) -> Path:
    """One wheel with every required path placed the same way.

    Args:
        tmp_path: The test's directory.
        attached: True to place paths inside the import package, False
            to route every one through the `.data` scheme.

    Returns:
        The built wheel.
    """
    tmp_path.mkdir(parents=True, exist_ok=True)
    prefix = PACKAGE if attached else DATA_SCHEME
    overrides: dict[str, str | None] = {
        f"{PACKAGE}/agent-metadata/sdk-manifest.json": None,
        f"{PACKAGE}/agent-metadata/usage-patterns.json": None,
    }
    for path, body in REQUIRED_PATHS.items():
        overrides[f"{prefix}/{path}"] = body
    return build_wheel(tmp_path, overrides)


@pytest.fixture(name="registry", scope="module")
def _registry() -> CheckRegistry:
    """The vendored registry, loaded once.

    Returns:
        The registry.
    """
    return CheckRegistry.load()


def _outcomes(wheel: Path, registry: CheckRegistry) -> dict:
    """Every outcome for one wheel, keyed by check id.

    Args:
        wheel: The wheel to score.
        registry: The vendored definitions.

    Returns:
        Check id to outcome.
    """
    return {outcome.check_id: outcome for outcome in run_checks(wheel, registry)}


def _flipped(attached: dict, orphaned: dict) -> set[str]:
    """Checks that hold when a path is reachable and fail when it is not.

    Args:
        attached: Outcomes for the wheel placing paths in the package.
        orphaned: Outcomes for the wheel routing them through `.data`.

    Returns:
        The check ids that went from not-failing to failing.
    """
    return {
        check
        for check, outcome in attached.items()
        if outcome.status is not OutcomeStatus.FAILED
        and orphaned[check].status is OutcomeStatus.FAILED
    }


@pytest.mark.unit
class TestTheClauseIsEnforcedWhereverItApplies:
    """Placement alone must change the verdict, for every governed check."""

    def test_orphaning_every_required_path_costs_real_weight(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """The regression, four times over.

        `MIRI-PY-006` and `014` were fixed first; `037` and `038` were
        found later, each walking the whole archive while their own
        prose said "in the package". A wheel satisfying checks with
        files it installs out of reach is measuring the zip listing.
        """
        attached = _outcomes(_wheel(tmp_path / "attached", attached=True), registry)
        orphaned = _outcomes(_wheel(tmp_path / "orphaned", attached=False), registry)

        flipped = _flipped(attached, orphaned)

        assert flipped, "placement changed nothing, so the clause is not enforced"
        assert sum(registry.get(check).weight for check in flipped) > 0

    def test_more_than_two_checks_enforce_it(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """Two would mean only the originally-fixed pair enforce it.

        This is the assertion that has teeth. `MIRI-PY-006` and `014`
        scope through their own context properties, so a test asserting
        merely that *something* flips passes even with the shared
        predicate neutralised — it did, which is how this version came
        to be written. Counting the distinct checks that both fail AND
        name the orphan path separates the pair that were already right
        from `037` and `038`, which were not.

        No check id appears here: the count is derived, so a sixth check
        brought under the clause raises it without an edit.
        """
        orphaned = _outcomes(_wheel(tmp_path / "b", attached=False), registry)

        naming = {
            check
            for check, outcome in orphaned.items()
            for violation in outcome.violations
            if DATA_SCHEME in violation.message
        }

        assert len(naming) > 2, (
            "only the originally-fixed checks report orphaning; the rest "
            f"still re-derive reachability for themselves: {sorted(naming)}"
        )

    def test_nothing_flips_the_other_way(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """The control. Orphaning a file may only ever cost."""
        attached = _outcomes(_wheel(tmp_path / "c", attached=True), registry)
        orphaned = _outcomes(_wheel(tmp_path / "d", attached=False), registry)

        assert not _flipped(orphaned, attached)

    def test_the_two_wheels_differ_only_in_placement(self, tmp_path: Path) -> None:
        """The premise, asserted rather than assumed.

        Every required path carries identical bytes in both arms, so a
        differing verdict can only be explained by where it installs.
        """
        attached = _wheel(tmp_path / "e", attached=True)
        orphaned = _wheel(tmp_path / "f", attached=False)

        with zipfile.ZipFile(attached) as first, zipfile.ZipFile(orphaned) as second:
            for path in REQUIRED_PATHS:
                assert first.read(f"{PACKAGE}/{path}") == second.read(
                    f"{DATA_SCHEME}/{path}"
                )


@pytest.mark.unit
class TestOrphanedReadsAsOrphaned:
    """The clause asks a reachability failure to name where the file shipped."""

    def test_a_failure_names_the_path_it_actually_shipped_at(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """Telling a producer to write what they wrote sends them hunting.

        The two causes have opposite fixes, so at least one check must
        say which it found rather than reporting absence for both.
        """
        orphaned = _outcomes(_wheel(tmp_path / "msg", attached=False), registry)

        messages = [
            violation.message
            for outcome in orphaned.values()
            for violation in outcome.violations
        ]

        assert any(
            DATA_SCHEME in message for message in messages
        ), "no failure named the .data path the files actually shipped at"
