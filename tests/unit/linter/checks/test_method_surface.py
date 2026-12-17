"""A removed method is a removed interface.

`api_index` nests methods under their class, and both previous-release
checks read only its top-level keys. So a release could delete
`Client.from_env`, ship no deprecation and no changelog entry, and have
`MIRI-PY-030` and `MIRI-PY-043` both report `condition_not_applicable` —
the surface looked unchanged because the class was still there.

The standard's own example for `043` is a method removal
(`Client.legacy_fetch`), so the top-level reading cannot have been what
it meant. Both checks now read qualified names, and `043` compares the
shape of a method as well as its presence, since a method that keeps its
name and changes its parameters is the third case its MUST names.

No check id is spelled below. The property is that placement of a name
inside the index — top level or nested — does not change whether its
removal is seen, and that is asserted by comparing two runs.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Final

import pytest

from miri_py.features.score.engine import CheckRegistry, OutcomeStatus
from miri_py.features.score.engine.runner import run_checks
from tests.unit.linter.checks.test_implementations import (
    VALID_MANIFEST,
    build_wheel,
)

MANIFEST_PATH: Final[str] = "example_pkg/agent-metadata/sdk-manifest.json"

#: The method the release deletes. Named so an assertion can prove the
#: report points at the thing that actually went.
VANISHED: Final[str] = "Client.from_env"


def _manifest(*, keep_method: bool, nested: bool) -> str:
    """A manifest whose surface carries one removable interface.

    Args:
        keep_method: False to delete the interface this release drops.
        nested: True to hang it under a class as a method, False to put
            it at the top level where the old reading could see it.

    Returns:
        The manifest as JSON.
    """
    document = dict(VALID_MANIFEST)
    if nested:
        methods: dict[str, dict] = {"fetch": {"type": "method"}}
        if keep_method:
            methods["from_env"] = {"type": "method"}
        document["api_index"] = {"Client": {"type": "class", "methods": methods}}
    else:
        index: dict[str, dict] = {"fetch": {"type": "function"}}
        if keep_method:
            index["from_env"] = {"type": "function"}
        document["api_index"] = index
    return json.dumps(document)


def _pair(tmp_path: Path, *, nested: bool, drop: bool = True) -> tuple[Path, Path]:
    """Two wheels, the second optionally missing one interface.

    Args:
        tmp_path: The test's directory.
        nested: Whether the interface is a method or top level.
        drop: False to keep the interface in both, which is the control
            a removal's failures are measured against.

    Returns:
        The previous and current wheels.
    """
    built = []
    for name, keep in (("prev", True), ("curr", not drop)):
        directory = tmp_path / name
        directory.mkdir(parents=True, exist_ok=True)
        built.append(
            build_wheel(
                directory,
                {MANIFEST_PATH: _manifest(keep_method=keep, nested=nested)},
            )
        )
    return built[0], built[1]


@pytest.fixture(name="registry", scope="module")
def _registry() -> CheckRegistry:
    """The vendored registry, loaded once.

    Returns:
        The registry.
    """
    return CheckRegistry.load()


def _failures(
    tmp_path: Path, registry: CheckRegistry, *, nested: bool, drop: bool = True
) -> dict:
    """Checks that fail on the release dropping the interface.

    Args:
        tmp_path: The test's directory.
        registry: The vendored definitions.
        nested: Whether the dropped interface is a method.
        drop: False to leave the surface intact.

    Returns:
        Check id to its first violation message.
    """
    previous, current = _pair(tmp_path, nested=nested, drop=drop)
    outcomes = run_checks(current, registry, previous_wheel_path=previous)
    return {
        outcome.check_id: outcome.violations[0].message
        for outcome in outcomes
        if outcome.status is OutcomeStatus.FAILED and outcome.violations
    }


@pytest.mark.unit
class TestNestingDoesNotHideARemoval:
    """Where a name sits in the index must not decide whether it counts."""

    def test_a_removed_method_fails_the_gate(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """The regression. Both checks passed this before.

        A release deleting a public method, announcing nothing, is what
        `build --verify` exists to stop.

        Asserted against a control rather than as `assert failures`: the
        fixture wheel fails checks that have nothing to do with the
        surface, so a bare truthiness test held even when the removal
        was invisible. The property is the *difference* two otherwise
        identical releases make.
        """
        removed = set(_failures(tmp_path / "removed", registry, nested=True))
        intact = set(_failures(tmp_path / "intact", registry, nested=True, drop=False))

        assert removed - intact, (
            "deleting a public method changed nothing: both releases fail "
            f"the same checks ({sorted(removed)})"
        )

    def test_the_report_names_the_method(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """`Client` is still there; only `from_env` went.

        Naming the class alone would send a producer to an interface
        that did not change.
        """
        failures = _failures(tmp_path / "named", registry, nested=True)

        assert any(
            VANISHED in message for message in failures.values()
        ), f"no failure named {VANISHED}: {list(failures.values())}"

    def test_a_method_removal_fails_the_same_checks_as_a_function_removal(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """The property, stated without naming a check.

        A top-level removal was always caught. If nesting the same name
        under a class changes which checks fire, the index's shape is
        deciding conformance, which is the defect.
        """
        nested = set(_failures(tmp_path / "a", registry, nested=True))
        top_level = set(_failures(tmp_path / "b", registry, nested=False))

        assert nested == top_level, (
            "nesting changed which checks saw the removal: "
            f"method={sorted(nested)} function={sorted(top_level)}"
        )


@pytest.mark.unit
class TestAnUntouchedSurfacePasses:
    """The control, so the assertions above are not trivially true."""

    def test_keeping_every_interface_fails_neither_check(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """Two identical surfaces have no delta to report."""
        unchanged = _manifest(keep_method=True, nested=True)
        built = []
        for name in ("p", "c"):
            directory = tmp_path / "same" / name
            directory.mkdir(parents=True, exist_ok=True)
            built.append(build_wheel(directory, {MANIFEST_PATH: unchanged}))
        previous, current = built

        outcomes = run_checks(current, registry, previous_wheel_path=previous)

        assert not [
            o
            for o in outcomes
            if o.status is OutcomeStatus.FAILED
            and o.violations
            and VANISHED in o.violations[0].message
        ]
