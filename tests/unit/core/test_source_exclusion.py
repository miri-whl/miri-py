"""A producer can say which source the metadata does not describe.

A generated client layer is source, is not test material and is not the
CLI, so every built-in rule admitted it. One reporter ships 439 endpoint
modules from `openapi-python-client` beside a small hand-written layer:
the generated half floods `api_index`, and renaming a field in the
OpenAPI schema then reads as a removed public interface and fails
`MIRI-PY-030`, a MUST, on a surface they never supported.

`[tool.miri] exclude` is a list of globs, relative to the package
directory, naming what the metadata leaves out.

`fnmatch` does the matching, not `PurePath.full_match`, which arrived in
Python 3.13. This package supports 3.11 and CI runs 3.11, so
`full_match` would have passed on a developer machine and crashed in CI.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

import pytest

from miri_py.features.generate.engine.generation.source_selection import SourceSelection

PACKAGE: Final[Path] = Path("/pkg")


def _selection(*patterns: str) -> SourceSelection:
    """A selector over `/pkg` with the given exclusions.

    Args:
        *patterns: Glob patterns to exclude.

    Returns:
        The selector.
    """
    return SourceSelection(package_dir=PACKAGE, exclude=tuple(patterns))


@pytest.mark.unit
class TestDeclaredPathsAreExcluded:
    """What the producer names is left out."""

    @pytest.mark.parametrize(
        "path",
        ["api/tenants.py", "api/tenants/list.py", "api/a/b/c.py"],
        ids=["direct", "nested", "deep"],
    )
    def test_a_subtree_pattern_matches_at_every_depth(self, path: str) -> None:
        """`api/**` must cover the whole subtree, not one level.

        A generated layer is nested, so a pattern that stopped at the
        first level would exclude almost none of it.
        """
        assert _selection("api/**").is_excluded(PACKAGE / path)

    def test_several_patterns_all_apply(self) -> None:
        """A client layer is usually more than one directory."""
        selection = _selection("api/**", "models/**")

        assert selection.is_excluded(PACKAGE / "api/x.py")
        assert selection.is_excluded(PACKAGE / "models/y.py")


@pytest.mark.unit
class TestEverythingElseSurvives:
    """The control. Over-matching would hide the real surface."""

    def test_the_hand_written_surface_is_kept(self) -> None:
        """The whole point is to keep this and drop the rest."""
        assert not _selection("api/**").is_excluded(PACKAGE / "client.py")

    def test_a_similar_prefix_does_not_match(self) -> None:
        """`api/**` must not swallow `apiary.py`.

        Prefix matching on the raw string rather than the path would,
        and it is the kind of thing nobody notices until a module goes
        missing from the index.
        """
        assert not _selection("api/**").is_excluded(PACKAGE / "apiary.py")

    def test_declaring_nothing_excludes_nothing(self) -> None:
        """The default must keep today's behaviour exactly."""
        selection = SourceSelection(package_dir=PACKAGE)

        assert not selection.is_excluded(PACKAGE / "api/x.py")

    def test_a_path_outside_the_package_is_not_excluded(self) -> None:
        """`relative_to` raises on an unrelated path.

        Answering True there would silently drop files whenever the
        caller passed something from elsewhere.
        """
        assert not _selection("api/**").is_excluded(Path("/elsewhere/api/x.py"))


@pytest.mark.unit
class TestTheWalkHonoursIt:
    """`describes` is what the generators actually call."""

    def test_an_excluded_file_is_not_describable(self) -> None:
        """Exclusion has to reach the predicate, not just exist."""
        selection = _selection("api/**")

        assert not selection.describes(PACKAGE / "api/tenants.py")
        assert selection.describes(PACKAGE / "client.py")


@pytest.mark.unit
class TestTheGeneratorReadsTheConfig:
    """`[tool.miri] exclude` has to reach the selector.

    Written after a mutation test: making `_declared_exclusions` return
    `()` failed none of the tests above, because they all construct a
    `SourceSelection` by hand. The same gap appeared in the discovery
    block work, which is twice, so the end-to-end case comes first now.
    """

    def test_a_declared_exclusion_keeps_the_layer_out_of_api_index(
        self, tmp_path: Path
    ) -> None:
        """Through the real generator, from pyproject.toml."""
        import json

        from miri_py.features.generate.engine.generator import MetadataGenerator

        package = tmp_path / "sc"
        (package / "api").mkdir(parents=True)
        (package / "__init__.py").write_text(
            '"""SDK."""\n\n\ndef supported(x: int) -> int:\n'
            '    """The hand-written surface.\n\n    Args:\n        x: In.\n\n'
            '    Returns:\n        Out.\n    """\n    return x\n'
        )
        (package / "api" / "__init__.py").write_text(
            '"""Generated."""\n\n\ndef sync(x: int) -> int:\n'
            '    """Generated endpoint.\n\n    Args:\n        x: In.\n\n'
            '    Returns:\n        Out.\n    """\n    return x\n'
        )
        (tmp_path / "pyproject.toml").write_text(
            '[project]\nname = "sc"\nversion = "0.1.0"\n'
            'requires-python = ">=3.11"\n\n'
            '[tool.miri]\nexclude = ["api/**"]\n'
        )

        MetadataGenerator(tmp_path).generate_sdk_manifest()

        written = package / "agent-metadata" / "sdk-manifest.json"
        index = json.loads(written.read_text())["api_index"]

        assert "supported" in index, "the hand-written surface was dropped"
        assert "sync" not in index, (
            "the excluded layer is still indexed: the generator is not "
            f"reading [tool.miri] exclude. index={sorted(index)}"
        )
