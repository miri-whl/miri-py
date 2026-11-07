"""Grouping examples by topic must not hide them.

A producer with 74 examples under `examples/<topic>/` got an empty list
from `list_examples()` and nothing from `show_quickstart()`, because
both read one directory deep while their quickstart sat at
`examples/getting_started/quickstart.py` (miri-py #58).

The surface we GENERATE for other packages
(`templates/examples_init.py.tmpl`) had recursed since it was written,
and `core/validator.py` was taught to recurse when a related defect was
fixed for #52. The two places that were not are the ones nobody tested
against a nested layout: miri-py's own `_miri.py`, and
`show_quickstart` in every template.

`show_quickstart` had a second defect found while fixing the first: it
returned an invented `print("Welcome to ...")` snippet carrying a TODO
when it found no file. An agent asking a package to show its quickstart
would read that as the package's own code.
"""

from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture
def nested_package(tmp_path: Path, monkeypatch):
    """A package whose examples are grouped by topic.

    Args:
        tmp_path: pytest's temporary directory.
        monkeypatch: used to point the discovery API at it.

    Returns:
        The imported discovery module, bound to this layout.
    """
    import miri_py._miri as discovery

    examples = tmp_path / "examples"
    (examples / "getting_started").mkdir(parents=True)
    (examples / "packets").mkdir()
    (examples / "getting_started" / "quickstart.py").write_text(
        '"""Nested quickstart."""\nprint("nested")\n'
    )
    (examples / "packets" / "metadata.py").write_text('"""Grouped."""\n')
    (examples / "__init__.py").write_text("")
    monkeypatch.setattr(discovery, "get_examples_dir", lambda: examples)
    return discovery


@pytest.mark.unit
class TestNestedExamplesAreFound:
    """The layout a real SDK uses, not the one our fixtures use."""

    def test_list_examples_reaches_into_subdirectories(self, nested_package):
        """An empty list told an agent the package had no examples."""
        found = nested_package.list_examples()
        assert "getting_started/quickstart" in found
        assert "packets/metadata" in found

    def test_list_examples_still_omits_dunder_init(self, nested_package):
        """Recursing must not start reporting package plumbing."""
        assert not any(
            name.endswith("__init__") for name in nested_package.list_examples()
        )

    def test_show_quickstart_finds_a_nested_one(self, nested_package):
        """The file exists; the reader was looking in one place."""
        assert "nested" in nested_package.show_quickstart()

    def test_show_quickstart_is_empty_when_there_is_none(
        self, tmp_path: Path, monkeypatch
    ):
        """Absent is honest. A fabricated snippet is not."""
        import miri_py._miri as discovery

        empty = tmp_path / "no-examples"
        empty.mkdir()
        monkeypatch.setattr(discovery, "get_examples_dir", lambda: empty)
        assert discovery.show_quickstart() == ""


@pytest.mark.unit
class TestTheGeneratedSurfaceAgrees:
    """What we write into other packages must do the same.

    Three templates carry a discovery surface. Divergence between them
    and `_miri.py` is how one recursed and the other did not for as
    long as both existed.
    """

    #: Enumerated from disk, not listed. The first version of this test
    #: named three templates by hand, taken from a grep, and missed
    #: `discovery_module.py.tmpl` - which is the one that actually
    #: becomes `_miri.py` in this package and in every package
    #: `miri generate` touches. So the test passed while the shipping
    #: copy still read one directory deep. A hand-written list of the
    #: places a defect can hide is the defect.
    @property
    def templates(self) -> list[Path]:
        """Every template carrying a discovery surface.

        Returns:
            Template paths that mention an examples directory.
        """
        root = Path(__file__).resolve().parents[2] / "src/miri_py/templates"
        return sorted(
            path
            for path in root.glob("*.tmpl")
            if "examples_dir" in path.read_text() or "EXAMPLES_DIR" in path.read_text()
        )

    def test_the_set_of_templates_is_not_empty(self):
        """A guard that matches nothing guards nothing."""
        assert len(self.templates) >= 4, [p.name for p in self.templates]

    def test_no_template_reads_only_one_level(self):
        """`glob("*.py")` on an examples directory is the defect."""
        offenders = [
            path.name
            for path in self.templates
            if 'glob("*.py")' in path.read_text().replace("rglob", "")
        ]
        assert not offenders, f"these read one level deep: {offenders}"

    def test_no_template_looks_for_the_quickstart_in_one_place(self):
        """An exact path misses `examples/<topic>/quickstart.py`."""
        offenders = [
            path.name
            for path in self.templates
            if 'rglob("quickstart.py")' not in path.read_text()
            and "quickstart.py" in path.read_text()
        ]
        assert not offenders, f"these look in one place only: {offenders}"

    def test_no_template_fabricates_a_quickstart(self):
        """An invented example reads as the package's own code."""
        offenders = [
            path.name
            for path in self.templates
            if "TODO: Add actual quickstart" in path.read_text()
        ]
        assert not offenders, f"these return a placeholder: {offenders}"


@pytest.mark.unit
class TestExampleNamesAreNotPlatformDependent:
    """A name is an identifier, so it cannot carry the OS separator.

    `list_examples()` returns names a consumer passes back to
    `get_example_content`, and the recursion fix built them with
    `str()` on a relative path. On Windows that yields
    `getting_started\\quickstart`, so the names a Windows producer
    shipped would not match the names any other platform produced from
    the same tree (reported against 0.8.5).

    The fix is `as_posix()`. It cannot be tested by running on Windows
    here, so the templates are read instead: no discovery surface may
    spell a name with `str()` on a path.
    """

    def test_no_template_builds_a_name_with_str_on_a_path(self):
        """`as_posix()` is the only separator-independent spelling."""
        root = Path(__file__).resolve().parents[2] / "src/miri_py/templates"
        offenders = [
            path.name
            for path in sorted(root.glob("*.tmpl"))
            if "str(rel_path" in path.read_text()
            or "str(path.relative_to" in path.read_text()
        ]
        assert not offenders, f"these name examples by OS separator: {offenders}"

    def test_the_shipped_surface_uses_posix_names(self):
        """What `_miri.py` actually does, not what a template says."""
        import miri_py._miri as discovery

        source = Path(discovery.__file__).read_text(encoding="utf-8")
        assert "as_posix()" in source
        assert "str(path.relative_to" not in source

    def test_a_windows_relative_path_would_still_name_with_slashes(self):
        """The construct, exercised directly on a Windows path."""
        from pathlib import PureWindowsPath

        nested = PureWindowsPath("getting_started/quickstart.py")
        assert nested.with_suffix("").as_posix() == "getting_started/quickstart"
        assert "\\" in str(nested.with_suffix(""))
