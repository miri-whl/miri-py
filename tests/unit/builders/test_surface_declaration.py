"""A scoped index must declare itself in the document it scopes.

Agent Metadata §5.4: "A producer MAY declare a narrower surface, and
MUST say so when it does ... A scoped index that does not declare itself
is non-conforming."

We shipped `[tool.miri] exclude` one release before the field existed to
declare it with, so every project that set it got a manifest describing
less than its package and saying nothing. That is the defect
MIRI-PY-036's reverse direction now reports, and we created it.

The control matters as much as the case: emitting `surface_coverage` on
a manifest that scoped nothing would put the weaker claim on every
document in the field. Absence means `complete`, which is how every
manifest written before 0.8.0 keeps its meaning.
"""

from __future__ import annotations

from typing import Final

import pytest

from miri_py.features.generate.engine.builders.manifest_builder import ManifestBuilder

#: One entry, because `api_index` carries `minProperties: 1`.
INDEX: Final[dict] = {
    "greet": {"type": "function", "purpose": "Greet.", "file": "pkg.py"}
}
PACKAGE: Final[dict] = {"version": "1.0.0"}


def _manifest(exclude: tuple[str, ...]) -> dict:
    """Build a manifest scoped by the given patterns.

    Args:
        exclude: The narrowing patterns, possibly none.

    Returns:
        The manifest document.
    """
    return ManifestBuilder().build_manifest(
        package_info=PACKAGE,
        api_index=INDEX,
        import_name="pkg",
        exclude=exclude,
    )


@pytest.mark.unit
class TestAScopedIndexDeclaresItself:
    """What `[tool.miri] exclude` now writes into the document."""

    def test_coverage_is_declared(self) -> None:
        """The field the consumer and the linter both read."""
        assert _manifest(("api/*",))["surface_coverage"] == "declared"

    def test_the_patterns_travel_with_it(self) -> None:
        """`declared` REQUIRES `surface_scope`.

        Without the patterns a consumer reading an absent symbol still
        cannot tell "not in this package" from "not in the declared
        scope", which is the whole reason the field exists.
        """
        scope = _manifest(("api/*", "generated/*"))["surface_scope"]

        assert scope == {"exclude": ["api/*", "generated/*"]}

    def test_the_order_is_the_producer_s(self) -> None:
        """Not sorted here.

        `surface_scope.exclude` carries no precedence — negation is not
        supported, so a pattern never re-includes what an earlier one
        excluded — but reordering a producer's declaration would be a
        diff in their document that nothing in their project explains.
        """
        scope = _manifest(("zeta/*", "alpha/*"))["surface_scope"]

        assert scope["exclude"] == ["zeta/*", "alpha/*"]


@pytest.mark.unit
class TestAnUnscopedIndexStaysSilent:
    """The control. Absence is the strong claim and the old meaning."""

    def test_neither_field_is_emitted(self) -> None:
        """A complete surface excluded nothing, so it declares nothing."""
        manifest = _manifest(())

        assert "surface_coverage" not in manifest
        assert "surface_scope" not in manifest
