"""What kind of thing is being linted — one vocabulary, both sides.

`PackageInfo.package_type` was a bare `str` with three `Final[str]`
constants, and call sites passed two more values nobody declared
("error", "unknown"). Five spellings, three constants.

The constants were also wrong. INSTALLED read `"installed_package"`,
while every rule's `applies_to` list says `"installed"` — and rule
dispatch was `if package_info.package_type not in rule.applies_to`. An
installed package therefore matched **zero of sixteen rules**, silently.
Nothing failed; the rules just never ran.

That is the third time this session one vocabulary spelled in two places
has diverged. An enum makes the two sides share a spelling by
construction, and `PackageInfo` owns the classification rather than
every caller comparing strings.
"""

from __future__ import annotations

import pytest

from miri_py.linter.constants.validation import PackageType


class TestTheVocabularyIsClosed:
    """Every value a call site passes is a declared member."""

    @pytest.mark.unit
    def test_the_five_kinds(self) -> None:
        assert {member.value for member in PackageType} == {
            "wheel",
            "source",
            "installed",
            "error",
            "unknown",
        }

    @pytest.mark.unit
    def test_error_and_unknown_are_not_the_same_thing(self) -> None:
        """ERROR established nothing; UNKNOWN examined something.

        Both are non-analysable, and both were undeclared strings passed
        at call sites — but a detection failure and a `.tar.gz` are
        different facts and a reader should be able to tell them apart.
        """
        assert PackageType.ERROR is not PackageType.UNKNOWN
        assert not PackageType.ERROR.is_analysable
        assert not PackageType.UNKNOWN.is_analysable

    @pytest.mark.unit
    def test_the_real_kinds_are_analysable(self) -> None:
        for kind in (PackageType.WHEEL, PackageType.SOURCE, PackageType.INSTALLED):
            assert kind.is_analysable



class TestPackageInfoOwnsTheClassification:
    """Callers ask the model; they do not compare its field."""

    @pytest.mark.unit
    def test_the_predicates_agree_with_the_kind(self) -> None:
        from pathlib import Path

        from miri_py.linter.models.results import PackageInfo

        info = PackageInfo(
            name="p",
            version="1.0",
            path=Path("/x.whl"),
            package_type=PackageType.WHEEL,
            size_bytes=1,
        )

        assert info.is_wheel and not info.is_source and not info.is_installed

    @pytest.mark.unit
    def test_matches_is_the_one_place_the_vocabularies_meet(self) -> None:
        """Rule dispatch goes through here, not through a comparison."""
        from pathlib import Path

        from miri_py.linter.models.results import PackageInfo

        info = PackageInfo(
            name="p",
            version="1.0",
            path=Path("/x"),
            package_type=PackageType.INSTALLED,
            size_bytes=1,
        )

        assert info.matches(["wheel", "installed", "source"]) is True
        assert info.matches(["wheel", "source"]) is False
