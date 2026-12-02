"""Two result objects that described their own types in comments.

`WheelDiscoveryResult.source` was `str | None` with `# a WheelSource
value` beside it, while `WheelSource` is a `StrEnum` declared in the
same module 120 lines above. The only thing that knew the set was the
comment, so the three producers were trusted to spell its four members
by hand — and the module docstring records that they did not: the
console matched `download` against a stored `downloaded` and had no
branch for `dist-info` at all, so two of the four lines could never
print.

Both results are frozen now. `AnalysisResult` was never mutated at any
site; `WheelDiscoveryResult` was patched at two adjacent lines right
after construction, which `dataclasses.replace` says in one expression.

These are convention tests. They fail if someone reopens either record
for assignment, which is the change that would let the next producer
drift from the enum again.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest

from miri_py.linter.analyzers.base import AnalysisResult
from miri_py.linter.wheel_discovery import (
    WheelDiscoveryResult,
    WheelSource,
)


@pytest.mark.unit
class TestTheSourceNamesItsEnum:
    """`source` carries the member, not a hand-spelled string."""

    def test_every_member_round_trips_through_the_summary(self) -> None:
        """A stored source is still the value the console matches on.

        `WheelSource` is a `StrEnum`, so the reporting summary keeps
        taking a plain `str` and this change costs its readers nothing.
        The assertion is the part that matters: what lands in the
        summary is the member's wire value, which is what the console
        compares against.
        """
        for member in WheelSource:
            summary = WheelDiscoveryResult(source=member).summary()

            assert summary.source == member.value

    def test_an_absent_source_is_still_empty_rather_than_none(self) -> None:
        """The control, because the summary field is not optional."""
        assert WheelDiscoveryResult().summary().source == ""

    def test_the_field_is_typed_as_the_enum(self) -> None:
        """The comment became the annotation.

        Read off the dataclass rather than asserted about behaviour,
        because the defect was that nothing but prose named the type.
        """
        fields = {
            field.name: field for field in dataclasses.fields(WheelDiscoveryResult)
        }

        assert "WheelSource" in str(fields["source"].type)


@pytest.mark.unit
class TestNeitherResultCanBeEditedAfterTheFact:
    """Both are frozen, and a caller builds a new one instead."""

    def test_a_discovery_result_refuses_assignment(self) -> None:
        """The two lines that patched it now go through `replace`."""
        result = WheelDiscoveryResult(package_name="pkg")

        with pytest.raises(dataclasses.FrozenInstanceError):
            result.dist_info_missing = True  # type: ignore[misc]

    def test_replacing_carries_the_rest_of_the_record_over(self) -> None:
        """What the download found survives the dist-info patch.

        This is the behaviour the two assignments had, written as the
        one expression that cannot half-apply.
        """
        found = WheelDiscoveryResult(
            wheel_path=Path("/tmp/pkg-1.0-py3-none-any.whl"),
            source=WheelSource.DOWNLOADED,
            package_name="pkg",
            cleanup_needed=True,
        )

        patched = dataclasses.replace(
            found, dist_info_missing=True, dist_info_path=Path("/tmp/pkg.dist-info")
        )

        assert patched.source is WheelSource.DOWNLOADED
        assert patched.cleanup_needed is True
        assert patched.wheel_path == found.wheel_path
        assert patched.dist_info_missing is True

    def test_an_analysis_result_refuses_assignment(self) -> None:
        """Never mutated anywhere, so freezing it costs no caller."""
        result = AnalysisResult[None](tool_name="mypy", success=True)

        with pytest.raises(dataclasses.FrozenInstanceError):
            result.success = False  # type: ignore[misc]
