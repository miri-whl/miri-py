"""An index narrower than its package has to say so.

MIRI-PY-036 ran one way until 0.8.0: every `api_index` entry had to
resolve against the installed package. The other direction was
unchecked, so an index describing half its package passed cleanly and
the first signal was a consumer failing to find a symbol that exists.

The clause has a release valve, and the valve is the point. A producer
MAY describe a narrower surface and MUST declare it — `surface_coverage:
declared` with the patterns in `surface_scope.exclude`. The pair of
tests here is the pair the standard's own golden uses: the same package,
the same omission, declared on one side and silent on the other. A
linter that reports both has made `surface_coverage` useless, and one
that reports neither has not implemented the clause.

Everything here runs with no execution capability, because the clause
needs none: "the wheel carries its own sources and the comparison is a
pure static one".
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Final

import pytest

from miri_py.features.score.engine import CheckRegistry, OutcomeStatus, SkipReason
from miri_py.features.score.engine.context import WheelContext
from miri_py.features.score.engine.implementations.execution import check_discovery_apis
from tests.unit.linter.checks.test_implementations import VALID_MANIFEST, build_wheel

CHECK: Final[str] = "MIRI-PY-036"

MANIFEST_MEMBER: Final[str] = "example_pkg/agent-metadata/sdk-manifest.json"

#: A second module whose public `render` no index below describes.
SECOND_MODULE: Final[dict[str, str]] = {
    "example_pkg/formatting.py": (
        '"""Text helpers."""\n\n__all__ = ["render"]\n\n\n'
        "def render(text, upper=False):\n"
        '    """Render text."""\n'
        "    return text.upper() if upper else text\n"
    )
}


def _manifest(**extra: object) -> str:
    """The base manifest with fields added.

    Args:
        **extra: Keys to set on top of VALID_MANIFEST.

    Returns:
        The serialized document.
    """
    return json.dumps({**VALID_MANIFEST, **extra})


@pytest.fixture(name="registry", scope="module")
def _registry() -> CheckRegistry:
    """The vendored registry, loaded once.

    Returns:
        The registry.
    """
    return CheckRegistry.load()


def _outcome(wheel: Path, registry: CheckRegistry):
    """Run MIRI-PY-036 against a wheel with no execution capability.

    Args:
        wheel: The wheel to check.
        registry: The vendored definitions.

    Returns:
        The outcome.
    """
    return check_discovery_apis(WheelContext(wheel), registry.get(CHECK))


@pytest.mark.unit
class TestAnUndeclaredGapIsReported:
    """The defective side of the pair."""

    def test_a_definition_with_no_entry_fails(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """`render` exists, the index does not mention it."""
        wheel = build_wheel(tmp_path, SECOND_MODULE)

        outcome = _outcome(wheel, registry)

        assert outcome.status is OutcomeStatus.FAILED
        assert any(
            "render" in v.message for v in outcome.violations
        ), outcome.violations

    def test_the_finding_names_the_index(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """The module is not the defect; its absence from the index is.

        Naming `formatting.py` would send a reader to a file that is
        exactly as it should be.
        """
        outcome = _outcome(build_wheel(tmp_path, SECOND_MODULE), registry)

        assert outcome.violations[0].location == "sdk-manifest.json:api_index"

    def test_it_fires_without_the_execution_capability(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """The check declares `execution`; this clause does not need it.

        Taking the blanket requirement skip would withdraw a verdict
        the linter had the evidence to reach.
        """
        context = WheelContext(build_wheel(tmp_path, SECOND_MODULE))

        assert context.execution_allowed is False
        assert (
            check_discovery_apis(context, registry.get(CHECK)).status
            is OutcomeStatus.FAILED
        )


@pytest.mark.unit
class TestADeclaredScopeIsNotAGap:
    """The control, and the half that makes the field worth having."""

    def test_a_declared_exclusion_stays_silent(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """Same source, same omission, declared."""
        wheel = build_wheel(
            tmp_path,
            {
                **SECOND_MODULE,
                MANIFEST_MEMBER: _manifest(
                    surface_coverage="declared",
                    surface_scope={"exclude": ["formatting.py"]},
                ),
            },
        )

        outcome = _outcome(wheel, registry)

        assert outcome.status is OutcomeStatus.SKIPPED
        assert outcome.skip_reason is SkipReason.EXECUTION_DISABLED

    def test_declaring_a_scope_that_misses_the_file_still_fails(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """A declaration is not a blanket exemption.

        `surface_coverage: declared` with patterns matching nothing
        would otherwise be the cheapest way to silence the check.
        """
        wheel = build_wheel(
            tmp_path,
            {
                **SECOND_MODULE,
                MANIFEST_MEMBER: _manifest(
                    surface_coverage="declared",
                    surface_scope={"exclude": ["somewhere_else/*"]},
                ),
            },
        )

        assert _outcome(wheel, registry).status is OutcomeStatus.FAILED

    def test_the_pattern_dialect_is_fnmatch(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """A `*` crosses directory separators, per the schema.

        Stated in `surface_scope.exclude`'s own description because
        two implementations diverge here silently otherwise, and
        because `PurePath.full_match` — the obvious alternative —
        arrived in 3.13 and is unavailable to a producer supporting
        3.11.
        """
        nested = {
            "example_pkg/api/endpoints.py": (
                '"""Generated."""\n\n\ndef sync(x):\n    """Call."""\n    return x\n'
            )
        }
        wheel = build_wheel(
            tmp_path,
            {
                **nested,
                MANIFEST_MEMBER: _manifest(
                    surface_coverage="declared",
                    surface_scope={"exclude": ["api/*"]},
                ),
            },
        )

        assert _outcome(wheel, registry).status is OutcomeStatus.SKIPPED


@pytest.mark.unit
class TestWhatIsNotTheSurface:
    """Three populations the clause must leave alone."""

    def test_shipped_examples_are_not_api(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """MIRI-PY-036's own remediation says to ship `examples/`.

        Counting a demonstration script's `main` as undescribed surface
        would make every conforming package fail for carrying the
        examples the standard obliges it to carry.
        """
        wheel = build_wheel(
            tmp_path,
            {
                "example_pkg/examples/demo.py": (
                    '"""Demo."""\n\n\ndef main():\n    """Run."""\n    return 1\n'
                )
            },
        )

        assert _outcome(wheel, registry).status is not OutcomeStatus.FAILED

    def test_a_private_name_is_not_surface(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """Public means not beginning with an underscore (§5.4)."""
        wheel = build_wheel(
            tmp_path,
            {
                "example_pkg/internals.py": (
                    '"""Internals."""\n\n\ndef _helper():\n    """Help."""\n'
                    "    return 1\n"
                )
            },
        )

        assert _outcome(wheel, registry).status is not OutcomeStatus.FAILED

    def test_dunder_all_governs(self, tmp_path: Path, registry: CheckRegistry) -> None:
        """ "Where a module declares `__all__`, that declaration governs".

        It is the author stating the module's public surface in the
        language's own terms, and an index that ignores it describes
        something the author did not claim.
        """
        wheel = build_wheel(
            tmp_path,
            {
                "example_pkg/formatting.py": (
                    '"""Text helpers."""\n\n__all__ = []\n\n\n'
                    "def render(text):\n"
                    '    """Render."""\n'
                    "    return text\n"
                )
            },
        )

        assert _outcome(wheel, registry).status is not OutcomeStatus.FAILED
