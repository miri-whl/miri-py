"""Where a project's package directory is — asked once, answered once.

Four copies of this question existed, and they had already diverged.
`MetadataGenerator._find_package_directory` carries a docstring recording
a bug it fixed: a `src/<pkg>.egg-info/` directory defeats a
single-candidate shortcut, and metadata then lands in `src/agent-metadata`
— "a location that never enters the wheel". That fix landed on one twin.

`MiriValidator._find_package_directory` still had the bug, and worse than
the docstring describes: with both `src/mypkg/` and `src/mypkg.egg-info/`
present it returned **`src` itself**, because two candidates defeat its
`len == 1` shortcut and `src` is then the only top-level directory left
after the exclusion list. Every caller downstream — structure validation,
auto-fix suggestions — was pointed at a directory that is not a package.

This is the playbook's Archetype B: the fix lands on one copy, the other
keeps the bug and keeps passing tests, because the regression test was
anchored to the copy that was fixed.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from miri_py.core.package_layout import (
    find_package_directory,
    locate_named_package,
)


@pytest.fixture()
def built_src_layout(tmp_path: Path) -> Path:
    """A src-layout project that has been built at least once.

    Args:
        tmp_path: pytest's temp directory.

    Returns:
        The project root. `src/` holds the package and the egg-info
        directory a build leaves behind.
    """
    (tmp_path / "src" / "mypkg").mkdir(parents=True)
    (tmp_path / "src" / "mypkg" / "__init__.py").write_text("")
    (tmp_path / "src" / "mypkg.egg-info").mkdir()
    (tmp_path / "src" / "mypkg.egg-info" / "PKG-INFO").write_text(
        "Metadata-Version: 2.1\n"
    )
    return tmp_path


class TestBuildArtifactsDoNotConfuseTheSearch:
    """The defect, pinned."""

    @pytest.mark.unit
    def test_egg_info_does_not_defeat_the_search(self, built_src_layout: Path) -> None:
        """A built project must still resolve to its package."""
        assert find_package_directory(built_src_layout) == (
            built_src_layout / "src" / "mypkg"
        )

    @pytest.mark.unit
    def test_the_src_directory_is_never_the_answer(
        self, built_src_layout: Path
    ) -> None:
        """`src` is a layout convention, not a package.

        Returning it sent auto-fix suggestions to `src/agent-metadata`,
        which no wheel ever contains.
        """
        found = find_package_directory(built_src_layout)

        assert found is not None
        assert found.name != "src"
        assert (found / "__init__.py").is_file(), "answered with a non-package"


class TestPolicy:
    """What makes a directory a candidate at all."""

    @pytest.mark.unit
    def test_a_candidate_must_be_importable(self, tmp_path: Path) -> None:
        """No `__init__.py` means it is not a package, whatever its name."""
        (tmp_path / "src" / "notapkg").mkdir(parents=True)

        assert find_package_directory(tmp_path) is None

    @pytest.mark.unit
    def test_src_is_authoritative_when_present(self, tmp_path: Path) -> None:
        """There is no flat-layout fallback past an existing `src/`.

        `src` is never itself a package, so falling through to the flat
        scan is what produced the `src`-as-package answer.
        """
        (tmp_path / "src" / "real").mkdir(parents=True)
        (tmp_path / "src" / "real" / "__init__.py").write_text("")
        (tmp_path / "decoy").mkdir()
        (tmp_path / "decoy" / "__init__.py").write_text("")

        assert find_package_directory(tmp_path) == tmp_path / "src" / "real"

    @pytest.mark.unit
    def test_a_flat_layout_skips_the_usual_non_packages(self, tmp_path: Path) -> None:
        for name in ("tests", "docs", "examples", "scripts", "build", "dist"):
            (tmp_path / name).mkdir()
            (tmp_path / name / "__init__.py").write_text("")
        (tmp_path / "actual").mkdir()
        (tmp_path / "actual" / "__init__.py").write_text("")

        assert find_package_directory(tmp_path) == tmp_path / "actual"

    @pytest.mark.unit
    def test_ambiguity_prefers_the_project_s_own_name(self, tmp_path: Path) -> None:
        """Two packages under src/ is legal; guessing needs a rule."""
        project = tmp_path / "my-project"
        for name in ("my_project", "helper"):
            (project / "src" / name).mkdir(parents=True)
            (project / "src" / name / "__init__.py").write_text("")

        assert find_package_directory(project) == project / "src" / "my_project"

    def test_a_relative_dot_path_still_prefers_the_project_name(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """`--project-path .` must behave like the absolute path.

        `Path(".").name` is the empty string, so the preference never
        matched and the pick fell to iteration order — the CI dogfood
        failure: on a fresh two-package checkout (`miri_framework`
        alphabetically first), `miri build --project-path .` generated
        agent-metadata into the framework package and the wheel scored
        without any.
        """
        project = tmp_path / "my-project"
        # A name sorting BEFORE the project's own package, so an
        # iteration-order pick is caught rather than lucky.
        for name in ("aaa_helper", "my_project"):
            (project / "src" / name).mkdir(parents=True)
            (project / "src" / name / "__init__.py").write_text("")
        monkeypatch.chdir(project)

        assert find_package_directory(Path(".")) == Path(".") / "src" / "my_project"


class TestLocatingByName:
    """The other question: where is the package called N?

    Distinct from the search above — the caller already knows the name and
    wants that package or nothing. Kept as a separate function rather than
    a flag, because "find whatever is here" and "find this one" fail
    differently and callers care which.
    """

    @pytest.mark.unit
    def test_src_layout(self, tmp_path: Path) -> None:
        (tmp_path / "src" / "thing").mkdir(parents=True)
        assert locate_named_package(tmp_path, "thing") == tmp_path / "src" / "thing"

    @pytest.mark.unit
    def test_flat_layout(self, tmp_path: Path) -> None:
        (tmp_path / "thing").mkdir()
        assert locate_named_package(tmp_path, "thing") == tmp_path / "thing"

    @pytest.mark.unit
    def test_a_different_name_is_not_a_match(self, tmp_path: Path) -> None:
        (tmp_path / "src" / "other").mkdir(parents=True)
        assert locate_named_package(tmp_path, "thing") is None


class TestNoSurvivingTwins:
    """The consolidation itself, asserted.

    Four copies existed. The playbook's guardrail for any pair kept on
    purpose is an agreement test; the guardrail for pairs NOT kept is
    this — nothing may reintroduce a private copy.
    """

    @pytest.mark.unit
    def test_no_caller_holds_a_second_implementation(self) -> None:
        """A method of this name may delegate; it may not search.

        The rule is "one implementation", not "one name" — the two
        surviving methods are thin wrappers that preserve a class
        interface, and their bodies are a single delegating return. A
        body that walks the filesystem itself is the thing that diverged
        before and must not come back.
        """
        import ast

        from miri_py.core import package_layout

        home = Path(package_layout.__file__).resolve()
        offenders: list[str] = []
        for source in (Path(__file__).resolve().parents[3] / "src").rglob("*.py"):
            if source.resolve() == home:
                continue
            tree = ast.parse(source.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if not (
                    isinstance(node, ast.FunctionDef)
                    and "find_package_directory" in node.name
                ):
                    continue
                # An `@abstractmethod` stub declares the contract a
                # mixin needs from its other half. It has no body to
                # diverge, so it is not a second implementation —
                # `ValidationReporting` states what it asks of
                # `MiriValidator` this way.
                declares_only = any(
                    isinstance(d, ast.Name) and d.id == "abstractmethod"
                    for d in node.decorator_list
                )
                statements = [
                    s
                    for s in node.body
                    if not (
                        isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant)
                    )
                ]
                delegates = (
                    len(statements) == 1
                    and isinstance(statements[0], ast.Return)
                    and isinstance(statements[0].value, ast.Call)
                )
                if not (delegates or declares_only):
                    offenders.append(f"{source.name}:{node.lineno}")

        assert offenders == [], (
            f"a second implementation of the package-directory search "
            f"reappeared: {offenders}"
        )
