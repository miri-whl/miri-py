"""The four discovery surfaces must answer the same question alike.

Every defect this project shipped in three consecutive rounds was one
fact stored twice, where the copies drifted. This is the worst instance:
`list_examples` and `show_quickstart` exist in FOUR templates, one of
which becomes `_miri.py` in every package `miri generate` touches, and
the other three are injected by `miri init`.

What that cost, in order:

- recursion was fixed in two of the four, and the one that ships was
  missed, so a producer with examples grouped by topic got an empty list
- the name was built with `str()` on a relative path in all four, so
  Windows produced `getting_started\\quickstart` where every other
  platform produced a slash
- three of the four walked `rglob` unsorted, so the same package built
  twice listed its examples in different orders

The previous guard checked the four for two KNOWN defects. It could not
catch the third, because nobody had thought of it yet. This one renders
each template, runs it against one tree, and requires the answers to
match - so the next divergence fails here whatever it is.

Collapsing the four into one shared source is the real fix and is its
own change. Until then, this is what holds them together.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

import pytest

from miri_py.features.generate.engine.generation.templates import ArtifactTemplate

#: Every template carrying a discovery surface.
SURFACES: Final[tuple[ArtifactTemplate, ...]] = (
    ArtifactTemplate.DISCOVERY_MODULE,
    ArtifactTemplate.DISCOVERY_APIS,
    ArtifactTemplate.PACKAGE_INIT,
    ArtifactTemplate.EXAMPLES_INIT,
)

#: Placeholder values. Any template needing one not listed here fails
#: loudly rather than being skipped, because a surface this test cannot
#: render is a surface it cannot compare.
VALUES: Final[dict[str, str]] = {
    "package_name": "nestedsdk",
    "package_import_name": "nestedsdk",
    "import_name": "nestedsdk",
    "module_name": "nestedsdk",
    "class_name": "NestedSdk",
    "package_title": "NestedSdk",
    "description": "A package whose examples are grouped by topic.",
    "version": "1.0.0",
}


@pytest.fixture(scope="module")
def grouped_examples(tmp_path_factory) -> Path:
    """An examples tree with files at two depths.

    Args:
        tmp_path_factory: pytest's session-scoped temp factory.

    Returns:
        The examples directory.
    """
    root = tmp_path_factory.mktemp("surface")
    examples = root / "examples"
    (examples / "getting_started").mkdir(parents=True)
    (examples / "packets").mkdir()
    (examples / "getting_started" / "quickstart.py").write_text(
        '"""Quickstart."""\nprint("nested")\n', encoding="utf-8"
    )
    (examples / "packets" / "meta.py").write_text('"""Meta."""\n', encoding="utf-8")
    (examples / "alpha.py").write_text('"""Alpha."""\n', encoding="utf-8")
    (examples / "__init__.py").write_text("", encoding="utf-8")
    return examples


def _surface(template: ArtifactTemplate, examples: Path) -> dict[str, object]:
    """Render and run one template against a given examples tree.

    Args:
        template: The template to exercise.
        examples: The examples directory it should read.

    Returns:
        The module namespace, with its examples directory bound.
    """
    source = template.render(**VALUES)
    namespace: dict[str, object] = {
        "__name__": "surface_probe",
        "__file__": str(examples.parent / "module.py"),
    }
    exec(compile(source, template.value, "exec"), namespace)  # noqa: S102
    # Each surface finds its examples differently: two through a module
    # constant, two through a function. Bind both so the comparison is
    # of the walk, not of the lookup.
    namespace["_PACKAGE_ROOT"] = examples.parent
    namespace["EXAMPLES_DIR"] = examples
    namespace["get_examples_dir"] = lambda: examples
    return namespace


@pytest.mark.unit
class TestTheFourSurfacesAgree:
    """One tree, four implementations, one answer."""

    def test_every_surface_renders_and_runs(self, grouped_examples: Path):
        """A surface this test cannot run is one it cannot compare."""
        for template in SURFACES:
            assert "list_examples" in _surface(template, grouped_examples), template

    def test_they_list_the_same_examples_in_the_same_order(
        self, grouped_examples: Path
    ):
        """Recursion, separator and ordering, in one assertion."""
        answers = {
            template.value: _surface(template, grouped_examples)["list_examples"]()
            for template in SURFACES
        }
        distinct = {tuple(answer) for answer in answers.values()}
        assert len(distinct) == 1, f"the surfaces disagree: {answers}"

    def test_the_shared_answer_is_recursive_sorted_and_posix(
        self, grouped_examples: Path
    ):
        """Agreeing on a wrong answer would pass the test above."""
        listed = _surface(SURFACES[0], grouped_examples)["list_examples"]()
        assert listed == ["alpha", "getting_started/quickstart", "packets/meta"]

    def test_they_all_find_a_grouped_quickstart(self, grouped_examples: Path):
        """`show_quickstart` is the other duplicated function."""
        for template in SURFACES:
            namespace = _surface(template, grouped_examples)
            shown = namespace.get("show_quickstart")
            if shown is None:
                continue
            assert "nested" in shown(), template.value
