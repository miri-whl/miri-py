"""The `.data/` layout, parsed once instead of ten times.

Every `.data` check re-derived this from the archive's flat member list:
six tested `".data/" in name`, five split on `"/"`, three rebuilt the set
of `.data` directories, three rebuilt the list of files inside them. Ten
methods spelling one parse, each free to spell it differently.

They did. `_check_data_directory_structure` iterated members and reported
about directories, so a single invalid subdirectory holding three files
produced three identical findings — reproduced, then fixed by asking the
tree for subdirectories instead of walking members.
"""

from __future__ import annotations

import pytest

from miri_py.linter.rules.validators.wheel.data_tree import (
    VALID_SUBDIRECTORIES,
    DataTree,
)

LAYOUT: tuple[str, ...] = (
    "pkg/__init__.py",
    "d-1.0.data/",
    "d-1.0.data/scripts/run.sh",
    "d-1.0.data/nonsense/a.txt",
    "d-1.0.data/nonsense/b.txt",
    "d-1.0.data/nonsense/c.txt",
    "e-2.0.data/",
)


class TestGrouping:
    """One parse, several questions."""

    @pytest.mark.unit
    def test_subdirectories_are_distinct(self) -> None:
        """The defect, as a property.

        Three files under one bad subdirectory is one bad subdirectory.
        A check reporting on directories must not report per member.
        """
        tree = DataTree.of(LAYOUT)

        assert tree.subdirectories() == ("scripts", "nonsense")
        assert tree.invalid_subdirectories() == ("nonsense",)

    @pytest.mark.unit
    def test_directories_include_ones_holding_nothing(self) -> None:
        """An empty `.data/` is a finding, so it must survive the parse."""
        tree = DataTree.of(LAYOUT)

        assert tree.directories() == ("d-1.0.data/", "e-2.0.data/")
        assert tree.empty_directories() == ("e-2.0.data/",)

    @pytest.mark.unit
    def test_directory_entries_are_not_files(self) -> None:
        """`d-1.0.data/` is a member but not content."""
        tree = DataTree.of(LAYOUT)

        assert all(not entry.is_directory for entry in tree.files())
        assert len(tree.files()) == 4

    @pytest.mark.unit
    def test_files_are_grouped_by_scheme_directory(self) -> None:
        tree = DataTree.of(LAYOUT)

        assert len(tree.files_under("nonsense")) == 3
        assert len(tree.files_under("scripts")) == 1
        assert tree.files_under("headers") == ()

    @pytest.mark.unit
    def test_a_wheel_with_no_data_directory_parses_to_nothing(self) -> None:
        """Most wheels have none; that is not a defect."""
        tree = DataTree.of(("pkg/__init__.py", "p-1.dist-info/METADATA"))

        assert tree.is_empty
        assert tree.directories() == ()


class TestTheVocabulary:
    """PEP 427 §4 fixes the five names."""

    @pytest.mark.unit
    def test_the_valid_set_is_the_five(self) -> None:
        """Declared once. It was a per-check config default, so two
        checks could disagree about what a valid subdirectory is."""
        assert set(VALID_SUBDIRECTORIES) == {
            "scripts",
            "headers",
            "data",
            "purelib",
            "platlib",
        }

    @pytest.mark.unit
    def test_the_data_entry_itself_names_no_subdirectory(self) -> None:
        """`d-1.0.data/` is in no scheme directory and is not invalid."""
        entry = next(e for e in DataTree.of(LAYOUT).entries if e.name == "d-1.0.data/")

        assert entry.subdirectory == ""
        assert entry.is_in_a_valid_subdirectory is True
