"""Localising a template must not invent API for the wheel it describes.

Fix cards are the standard's own compliant examples, rendered with the
target wheel's identity so the advice reads about that package rather
than about `example_sdk`. That substitution is right for a package name
and a path, and wrong for a symbol: `example_sdk.AuthenticationError` is
honest generic boilerplate a reader takes as "your SDK's auth error",
and renaming the prefix asserts that THIS package defines that class.

A review panel reading a report for `tinystat` — four functions, means
and standard deviations — found it prescribing
`tinystat.AuthenticationError`. Four findings across two checks.

Nothing here can verify a symbol: this layer has the artifact's identity
and not its api_index. So where the token is followed by a dotted
access, the placeholder stays visible. A card that says `tinystat` where
we know and `example_sdk` where we are quoting a template is not
inconsistent; it is the difference being shown.
"""

from __future__ import annotations

from typing import Final

import pytest

from miri_framework.reporting.lint_report import ReportArtifact
from miri_framework.reporting.pdf_report import _localize

ARTIFACT: Final[ReportArtifact] = ReportArtifact(
    name="tinystat", import_name="tinystat", version="1.0.0"
)


@pytest.mark.unit
class TestASymbolIsNeverInvented:
    """A dotted access keeps the generic prefix."""

    @pytest.mark.parametrize(
        "template",
        [
            "except example_sdk.AuthenticationError:",
            "except example_sdk.ConnectionError as e:",
            "raise example_sdk.Error('boom')",
            "from example_sdk.resources import Thing",
        ],
    )
    def test_the_placeholder_survives(self, template: str) -> None:
        """Renaming the prefix would assert a class that may not exist."""
        assert _localize(template, ARTIFACT) == template

    def test_the_wheel_is_never_credited_with_the_symbol(self) -> None:
        """The specific false claim the panel found."""
        out = _localize("except example_sdk.AuthenticationError:", ARTIFACT)

        assert "tinystat.AuthenticationError" not in out


@pytest.mark.unit
class TestEverythingElseStillLocalises:
    """The substitution earns its place everywhere it is safe."""

    def test_a_path_is_replaced(self) -> None:
        """A slash is a location, not an API claim."""
        out = _localize("example_sdk/examples/quickstart.py", ARTIFACT)

        assert out == "tinystat/examples/quickstart.py"

    def test_placeholders_are_replaced(self) -> None:
        """Explicit tokens are ours, not the template's prose."""
        assert _localize("{{package}} {{version}}", ARTIFACT) == "tinystat 1.0.0"

    def test_a_trailing_dot_is_prose_not_access(self) -> None:
        """A sentence ending in the package name still localises.

        The guard keys on a dot FOLLOWED BY an identifier, so ordinary
        punctuation does not suppress a substitution that is safe.
        """
        out = _localize("the fix belongs in example_sdk.", ARTIFACT)

        assert out == "the fix belongs in tinystat."
