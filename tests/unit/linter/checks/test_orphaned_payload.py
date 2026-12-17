"""Orphaned package data, which the layout card used not to mention.

The teaching lens filters on extension first and a docs/examples hint
second. A wheel shipping its lookup table through `.data/data/` had the
one file whose loss breaks the library absent from the misplaced count
and from the first-page summary — while `docs/` and `examples/`, whose
loss costs only legibility, were both named.

A review panel found it by reading two reports of one library side by
side: the bad wheel's `t_critical()` raises `FileNotFoundError` after a
clean install, and the report counted two misplaced files, neither of
them the one that breaks.

`data/` has a real use and this must not cry wolf over it. A man page, a
shell completion, a systemd unit are files whose consumer is the
environment, which is exactly what the key is for.
"""

from __future__ import annotations

from typing import Final

import pytest

from miri_py.features.score.engine.substance_scan import _is_orphaned_payload

ROOTS: Final[set[str]] = {"tinystat"}


@pytest.mark.unit
class TestWhatCountsAsOrphanedPayload:
    """A file the package opens, routed where it cannot reach it."""

    def test_a_data_file_under_the_data_key_is_orphaned(self) -> None:
        """The case that started this: a lookup table the code reads."""
        assert _is_orphaned_payload("tinystat-1.0.0.data/data/data/t-table.json", ROOTS)

    def test_an_arbitrary_extension_still_counts(self) -> None:
        """The teaching lens keys on extension; this must not.

        A package's payload is whatever it is — .json, .csv, .pickle, a
        trained model, a font. Enumerating extensions is how the table
        went missing in the first place.
        """
        for member in (
            "tinystat-1.0.0.data/data/tables/values.csv",
            "tinystat-1.0.0.data/data/models/weights.bin",
            "tinystat-1.0.0.data/data/fonts/face.ttf",
        ):
            assert _is_orphaned_payload(member, ROOTS), member


@pytest.mark.unit
class TestWhatTheDataKeyIsLegitimatelyFor:
    """Files whose consumer is the environment, not the package."""

    @pytest.mark.parametrize(
        "member",
        [
            "tinystat-1.0.0.data/data/share/man/man1/tool.1",
            "tinystat-1.0.0.data/data/etc/tool.conf",
            "tinystat-1.0.0.data/data/completions/tool.bash",
            "tinystat-1.0.0.data/data/var/lib/thing.db",
        ],
    )
    def test_environment_files_are_not_flagged(self, member: str) -> None:
        """The honest use of the scheme, which must stay quiet.

        A check that fires on a man page teaches producers to ignore it,
        which costs more than the gap being closed.
        """
        assert not _is_orphaned_payload(member, ROOTS)

    @pytest.mark.parametrize(
        "member",
        [
            "tinystat-1.0.0.data/data/docs/api.md",
            "tinystat-1.0.0.data/data/examples/quickstart.py",
        ],
    )
    def test_teaching_content_is_left_to_the_teaching_lens(self, member: str) -> None:
        """Reported once, by the lens that measures its value.

        Double-reporting would put the same file in two sections with
        two different remedies, which is the contradiction these reports
        are repeatedly criticised for.
        """
        assert not _is_orphaned_payload(member, ROOTS)

    def test_a_correctly_placed_data_file_is_silent(self) -> None:
        """Inside the package is the whole point; nothing is owed."""
        assert not _is_orphaned_payload("tinystat/data/t-table.json", ROOTS)

    def test_other_scheme_keys_are_not_this_finding(self) -> None:
        """scripts/ and headers/ have their own legitimate uses."""
        assert not _is_orphaned_payload("tinystat-1.0.0.data/scripts/tool", ROOTS)
        assert not _is_orphaned_payload("tinystat-1.0.0.data/headers/tool.h", ROOTS)

    def test_a_wheel_with_no_import_package_is_not_accused(self) -> None:
        """Nothing to be detached FROM.

        A data-only wheel routing everything through the scheme is doing
        the one thing the scheme is for.
        """
        assert not _is_orphaned_payload(
            "tinystat-1.0.0.data/data/data/t-table.json", set()
        )
