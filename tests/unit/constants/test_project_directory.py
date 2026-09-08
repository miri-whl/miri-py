"""The project-directory vocabulary, and the rule that it be used.

These names lived as `Final[str]` constants, and **eight of the eleven
had zero uses** anywhere in the package while the literals they name were
hand-written across `generator.py`, `validator.py`, `type_analyzer.py`
and `package_layout.py`. That is the failure mode of a constant: nothing
links the literal to the declaration, so bypassing one is invisible.

The groupings had drifted too. "Directories that are never the package"
was spelled in `package_layout.py`; `type_analyzer.py` spelled a
different set for "directories holding no source" — overlapping, neither
naming the other, and no way to tell whether the difference was intended.

The last test is the guardrail: a literal reappearing in a path join is
how this started.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from miri_py.constants.files import ProjectDirectory

SOURCE_ROOT = Path(__file__).resolve().parents[3] / "src" / "miri_py"


class TestTheVocabulary:
    """What the enum knows."""

    @pytest.mark.unit
    def test_members_are_usable_as_path_segments(self, tmp_path: Path) -> None:
        """`StrEnum` members are strings; no `.value` at the call site."""
        assert (tmp_path / ProjectDirectory.BUILD).name == "build"

    @pytest.mark.unit
    def test_build_output_is_exactly_build_and_dist(self) -> None:
        outputs = {d for d in ProjectDirectory if d.is_build_output}

        assert outputs == {ProjectDirectory.BUILD, ProjectDirectory.DIST}

    @pytest.mark.unit
    def test_src_is_not_in_the_non_package_set(self) -> None:
        """Deliberate, and load-bearing.

        `src/` is authoritative and handled before the set is consulted.
        Treating it as merely "not a package" is what let a search fall
        through and answer with `src` itself.
        """
        assert not ProjectDirectory.SRC.is_never_a_package
        assert "src" not in ProjectDirectory.names_never_a_package()

    @pytest.mark.unit
    def test_the_two_groupings_are_different_questions(self) -> None:
        """Not a subset either way — which is why both are named.

        `docs/` is never a package but does hold source a scanner may
        want; `__pycache__` holds no source and is also not a package.
        Two set literals at two call sites could not express that they
        were answering different questions.
        """
        never_package = ProjectDirectory.names_never_a_package()
        no_source = ProjectDirectory.names_holding_no_source()

        assert "docs" in never_package
        assert "docs" not in no_source
        assert "__pycache__" in no_source
        assert never_package & no_source == {"build", "dist"}


class TestNoBypasses:
    """The guardrail. The constants existed and were bypassed anyway."""

    @pytest.mark.unit
    def test_no_module_joins_a_path_with_a_bare_directory_literal(self) -> None:
        """`path / "build"` is the shape that spread despite DIR_BUILD.

        Restricted to path joins: these names appear legitimately in
        docstrings, glob patterns and generated template text, and
        flagging those would make the guardrail noise that gets disabled.
        """
        names = {d.value for d in ProjectDirectory}
        offenders: list[str] = []

        for source in SOURCE_ROOT.rglob("*.py"):
            if "agent-metadata" in source.parts:
                continue
            try:
                tree = ast.parse(source.read_text(encoding="utf-8"))
            except (OSError, SyntaxError, ValueError):
                continue
            for node in ast.walk(tree):
                if not (isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div)):
                    continue
                right = node.right
                if (
                    isinstance(right, ast.Constant)
                    and isinstance(right.value, str)
                    and right.value in names
                ):
                    offenders.append(
                        f"{source.relative_to(SOURCE_ROOT)}:{node.lineno} "
                        f'/ "{right.value}"'
                    )

        assert offenders == [], (
            "a directory name was joined into a path as a literal instead of "
            f"a ProjectDirectory member: {offenders}"
        )
