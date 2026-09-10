"""Vocabularies that were written down in more than one place.

Each of these was two or three copies of one closed set, in files that
had no reason to agree and no way to notice when they stopped.
"""

from __future__ import annotations

from enum import Enum

import pytest

from miri_py.constants.validation import (
    PIP_CACHE_DIR_COMMAND,
    README_EXTENSIONS,
    ComplianceLevel,
    LintProfile,
    ValidationLevel,
)


class TestStrEnumShim:
    """The compatibility shim that shadowed the real class."""

    @pytest.mark.parametrize(
        "member",
        [ComplianceLevel.NONE, ValidationLevel.BASIC, LintProfile.MIRI_FULL],
    )
    def test_members_format_as_their_values(self, member: Enum) -> None:
        """A `class StrEnum(str, Enum)` shim stood in this module,
        labelled "Python < 3.11 compatibility", and shadowed the
        `enum.StrEnum` imported on the line above it. The project
        requires 3.11, where StrEnum landed, so it could never fire —
        it only changed behaviour: `str()` and interpolation give
        "ClassName.MEMBER" under the mixin and the value under the real
        class.
        """
        assert str(member) == member.value
        assert f"{member}" == member.value

    def test_the_real_stren_um_is_in_use(self) -> None:
        """Not a locally-defined subclass."""
        import enum

        assert issubclass(LintProfile, enum.StrEnum)


class TestLintProfiles:
    """One list of profiles, not two."""

    def test_every_cli_choice_is_a_member(self) -> None:
        """The CLI offered four while a config validator listed three.

        `miri-full` was selectable and absent from the list meant to
        check it — and that validator was dead, its decorator commented
        out, so nothing caught the disagreement.
        """
        from miri_py.cli.commands import lint_cmd

        choices = next(
            param.type.choices
            for param in lint_cmd.lint.params
            if param.name == "profile"
        )

        assert set(choices) == {profile.value for profile in LintProfile}

    def test_miri_full_is_declared(self) -> None:
        """The member the shorter list was missing."""
        assert LintProfile.MIRI_FULL.value == "miri-full"

    def test_the_default_is_a_member(self) -> None:
        """The CLI default must be selectable."""
        from miri_py.cli.commands import lint_cmd

        default = next(
            param.default for param in lint_cmd.lint.params if param.name == "profile"
        )

        assert default in {profile.value for profile in LintProfile}


class TestSharedFileVocabularies:
    """Sets that two modules each spelled out."""

    def test_readme_extensions(self) -> None:
        """Listed in the rule validator and in the example extractor."""
        assert set(README_EXTENSIONS) == {".md", ".rst", ".txt", ""}

    def test_readme_and_licence_share_them(self) -> None:
        """The LICENSE check listed the same four in a different order."""
        from miri_py.linter.rules.validators.file_existence import (
            FileExistenceValidator,
        )

        validator = FileExistenceValidator()

        assert validator._has_readme_file(["README.md"])
        assert validator._has_readme_file(["readme.rst"])
        assert validator._has_license_file(["LICENSE"])
        assert validator._has_license_file(["LICENSE.txt"])

    def test_a_missing_readme_is_still_missing(self) -> None:
        """The check still says no when there is none."""
        from miri_py.linter.rules.validators.file_existence import (
            FileExistenceValidator,
        )

        assert not FileExistenceValidator()._has_readme_file(["setup.py"])

    def test_pip_cache_command(self) -> None:
        """Spelled twice, with different error handling at each site."""
        assert PIP_CACHE_DIR_COMMAND == ("pip", "cache", "dir")


class TestComplianceLevelIsTwoVocabularies:
    """A divergence recorded rather than merged.

    Two enums named `ComplianceLevel` exist, with different member sets.
    Merging them changes what one of them publishes, so this asserts the
    split is known rather than silently drifting further.
    """

    def test_they_are_different_sets(self) -> None:
        """`full`/`minimal`/`partial` against `exemplary`/`standard`."""
        from miri_py.linter.models.results import (
            ComplianceLevel as ReportLevel,
        )

        constants_members = {member.value for member in ComplianceLevel}
        report_members = {member.value for member in ReportLevel}

        assert constants_members != report_members
        assert constants_members & report_members == {"basic", "enhanced", "none"}
