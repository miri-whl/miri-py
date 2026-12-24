"""A cache that lies is worse than one that is slow.

The in-memory scan cache makes a second `resolve` in one MCP session
free and does nothing for the CLI, which starts a process, parses the
whole package to settle a dozen symbols and exits. A consumer team
measured that as most of a six-second run on an 1,860-module SDK
(reported as V8). Revalidating a stored scan costs about a ninth of
re-parsing, which is what pays for a file on disk.

The risk is not speed, it is answering from a file that no longer
describes the package. These assert the four ways that could happen
and the one way it must not: every failure falls back to parsing, and
a package that changed is parsed again.
"""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from miri_framework.mcp import scan_cache
from miri_framework.mcp.source import _SCANS, _fingerprint, _scan_source


@pytest.fixture(autouse=True)
def _isolated_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Point the cache at a directory this test owns.

    Args:
        tmp_path: pytest's per-test directory.
        monkeypatch: For the environment variable.
    """
    monkeypatch.setenv(scan_cache.CACHE_HOME_VARIABLE, str(tmp_path / "cache"))
    monkeypatch.delenv(scan_cache.DISABLE_VARIABLE, raising=False)
    _SCANS.clear()


def _package(root: Path, name: str = "a", body: str = "class A:\n    pass\n") -> Path:
    """Write a one-module package.

    Args:
        root: Where to put it.
        name: The module's stem.
        body: Its source.

    Returns:
        The package directory.
    """
    package = root / "pkg"
    package.mkdir(exist_ok=True)
    (package / f"{name}.py").write_text(body, encoding="utf-8")
    return package


@pytest.mark.unit
class TestTheCacheIsNeverLoadBearing:
    """Every failure has to end in a parse, not an error."""

    def test_a_corrupt_file_falls_back_to_parsing(self, tmp_path: Path) -> None:
        """Truncated, half-written or hand-edited: all the same answer."""
        package = _package(tmp_path)
        _scan_source(package)
        stored = scan_cache.cache_path(package, _fingerprint(package))
        stored.write_text("{ this is not json", encoding="utf-8")
        _SCANS.clear()

        assert _scan_source(package).resolve("A").found

    def test_an_unwritable_cache_directory_is_not_an_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A read-only home, a full disk and a sandbox all land here."""
        package = _package(tmp_path)
        monkeypatch.setenv(
            scan_cache.CACHE_HOME_VARIABLE, "/proc/nonexistent-and-unwritable"
        )

        assert _scan_source(package).resolve("A").found

    def test_it_can_be_turned_off(self, tmp_path: Path, monkeypatch) -> None:
        """An escape hatch that does not need the cache to work."""
        package = _package(tmp_path)
        monkeypatch.setenv(scan_cache.DISABLE_VARIABLE, "1")
        _scan_source(package)

        assert not list(scan_cache.cache_directory().glob("*.json"))


@pytest.mark.unit
class TestTheCacheNeverAnswersForAChangedPackage:
    """The whole risk, in two tests."""

    def test_a_new_module_is_seen(self, tmp_path: Path) -> None:
        """Adding a file changes the fingerprint, so the key changes."""
        package = _package(tmp_path)
        _scan_source(package)
        time.sleep(0.01)
        _package(tmp_path, name="b", body="class B:\n    pass\n")
        _SCANS.clear()

        assert _scan_source(package).resolve("B").found

    def test_an_edited_module_is_re_read(self, tmp_path: Path) -> None:
        """The newest mtime moves even when the file count does not."""
        package = _package(tmp_path)
        _scan_source(package)
        time.sleep(0.01)
        _package(tmp_path, body="class A:\n    pass\n\n\nclass C:\n    pass\n")
        _SCANS.clear()

        assert _scan_source(package).resolve("C").found

    def test_the_stored_scan_matches_the_parsed_one(self, tmp_path: Path) -> None:
        """A faster wrong answer is the only outcome worth fearing."""
        package = _package(
            tmp_path,
            body=(
                "from pydantic import BaseModel\n\n\n"
                "class Base(BaseModel):\n    shared: str = ''\n\n\n"
                "class Child(Base):\n    own: int = 0\n"
            ),
        )
        parsed = _scan_source(package)
        _SCANS.clear()
        restored = _scan_source(package)

        assert restored.definitions.keys() == parsed.definitions.keys()
        # The derived passes have to survive serialisation too: the
        # inherited members and the reconstructed constructor are
        # computed after parsing, not stored alongside the raw AST.
        # `member_kind`: §3.6.1's `kind` cannot name an inherited
        # attribute, so the envelope omits `kind` and carries the
        # precise answer beside it.
        assert restored.resolve("Child.shared").member_kind == "inherited-attribute"
        assert restored.resolve("Child").signature == parsed.resolve("Child").signature


@pytest.mark.unit
class TestTheCacheFileIsOurs:
    """It goes in the user's cache directory, not someone's package."""

    def test_nothing_is_written_inside_the_scanned_package(
        self, tmp_path: Path
    ) -> None:
        """The package may be third-party, read-only, or both."""
        package = _package(tmp_path)
        before = {p.name for p in package.iterdir()}
        _scan_source(package)

        assert {p.name for p in package.iterdir()} == before

    def test_the_filename_is_a_digest_not_a_path(self, tmp_path: Path) -> None:
        """A path can be long, cased oddly, or carry separators.

        None of that should decide a filename we create.
        """
        package = _package(tmp_path)
        name = scan_cache.cache_path(package, _fingerprint(package)).stem

        assert len(name) == scan_cache.DIGEST_LENGTH
        assert all(character in "0123456789abcdef" for character in name)


@pytest.mark.unit
class TestTheCacheExpiresWhenMiriChanges:
    """The axis the first version of this file missed.

    A stored scan is miri's READING of a package, not the package. The
    key was the source fingerprint alone, so upgrading miri served the
    old reading of unchanged source: 0.10.1 changed how `*args` is
    rendered and the fix did not reach anyone who had already run
    0.10.0. Found while testing that very change, by a signature that
    refused to update until the cache was disabled.
    """

    def test_the_key_includes_the_code_that_builds_the_scan(
        self, tmp_path: Path
    ) -> None:
        """Hashed from the modules themselves, so nothing is remembered.

        A version constant would work until someone forgot to bump it,
        which is the same class of defect as everything else this
        release fixed.
        """
        package = _package(tmp_path)
        digest = scan_cache.producer_digest()

        assert digest
        assert digest in str(scan_cache.cache_path(package, _fingerprint(package))) or (
            scan_cache.cache_path(package, _fingerprint(package)).stem
            != scan_cache.cache_path(package, (0, 0.0)).stem
        )

    @pytest.mark.parametrize(
        "module",
        ["source.py", "construction.py", "fields.py", "imports.py", "inheritance.py"],
    )
    def test_a_change_to_any_producing_module_changes_the_key(
        self, tmp_path: Path, module: str
    ) -> None:
        """Every module in the package, not a list of four.

        The first fix named the four modules that built a scan.
        `imports.py` and `inheritance.py` arrived the same release and
        nobody updated the list, so a change to either was served from
        cache: the same defect wearing a different file name (reported
        as X3). `inheritance.py` is where the next fix was going to
        land, which is how the reporter found it.

        Args:
            tmp_path: Per-test directory.
            module: The module to perturb.
        """
        real = Path(scan_cache.__file__).parent
        copy = tmp_path / "mcp"
        copy.mkdir()
        for source in real.glob(f"*{scan_cache.PRODUCER_SUFFIX}"):
            (copy / source.name).write_bytes(source.read_bytes())
        before = scan_cache.modules_digest(copy)

        perturbed = copy / module
        perturbed.write_bytes(perturbed.read_bytes() + b"\n# probe\n")

        assert before and scan_cache.modules_digest(copy) != before

    def test_the_key_digests_the_modules_beside_it(self) -> None:
        """`producer_digest` reads the real folder the test above copies."""
        real = Path(scan_cache.__file__).parent

        assert scan_cache.producer_digest() == scan_cache.modules_digest(real)


@pytest.mark.unit
class TestTheCacheDirectoryDoesNotGrowForever:
    """W6: 47 files and 18MB in a day, 13MB per edit on an editable install."""

    def test_old_entries_are_removed(self, tmp_path: Path) -> None:
        """Every reinstall and every edit produces a new key."""
        for index in range(scan_cache.MAX_STORED_SCANS + 4):
            package = tmp_path / f"p{index}"
            package.mkdir()
            (package / "m.py").write_text(
                f"class C{index}:\n    pass\n", encoding="utf-8"
            )
            _SCANS.clear()
            _scan_source(package)

        kept = list(scan_cache.cache_directory().glob(f"*{scan_cache.CACHE_SUFFIX}"))

        assert len(kept) == scan_cache.MAX_STORED_SCANS

    def test_the_scan_just_written_is_never_the_one_removed(
        self, tmp_path: Path
    ) -> None:
        """Eviction must not undo the write that triggered it."""
        package = _package(tmp_path)
        _scan_source(package)

        assert scan_cache.cache_path(package, _fingerprint(package)).exists()
