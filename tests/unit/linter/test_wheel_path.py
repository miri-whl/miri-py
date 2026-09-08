"""Asking whether a path is a wheel — two questions, named apart.

Thirteen sites asked this, and they had already split into two answers:
`path.is_file() and path.suffix == ".whl"` at seven, and
`path.suffix == ".whl"` at six. They disagree for a path that does not
exist and for a *directory* named `something.whl`. `linter/main.py` used
both forms.

`BaseValidator._is_wheel_file` was the original owner, but the analyzers
are a different hierarchy and could not reach it — so each wrote its own,
which is how one question became two answers nobody chose.

They are kept apart rather than collapsed: picking one would change
behaviour at whichever half of the call sites lost.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from miri_py.linter.wheel_path import is_readable_wheel, names_a_wheel

SOURCE_ROOT = Path(__file__).resolve().parents[3] / "src" / "miri_py"


class TestTheTwoQuestions:
    """Where they agree, and the two cases where they do not."""

    @pytest.mark.unit
    def test_a_real_wheel_satisfies_both(self, tmp_path: Path) -> None:
        wheel = tmp_path / "p-1.0-py3-none-any.whl"
        wheel.write_bytes(b"PK\x03\x04")

        assert names_a_wheel(wheel)
        assert is_readable_wheel(wheel)

    @pytest.mark.unit
    def test_a_path_that_does_not_exist_splits_them(self, tmp_path: Path) -> None:
        """Dispatch says yes; the step before opening says no."""
        ghost = tmp_path / "ghost-1.0-py3-none-any.whl"

        assert names_a_wheel(ghost) is True
        assert is_readable_wheel(ghost) is False

    @pytest.mark.unit
    def test_a_directory_named_whl_splits_them(self, tmp_path: Path) -> None:
        """The case a name-only check cannot see."""
        directory = tmp_path / "adir-1.0-py3-none-any.whl"
        directory.mkdir()

        assert names_a_wheel(directory) is True
        assert is_readable_wheel(directory) is False

    @pytest.mark.unit
    def test_a_non_wheel_satisfies_neither(self, tmp_path: Path) -> None:
        other = tmp_path / "notes.txt"
        other.write_text("x")

        assert names_a_wheel(other) is False
        assert is_readable_wheel(other) is False


class TestNoHandWrittenCopies:
    """The guardrail. Thirteen existed; the owner was unreachable."""

    @pytest.mark.unit
    def test_nothing_spells_the_predicate_by_hand(self) -> None:
        """A `.whl` suffix comparison outside the owner is a third answer.

        Scoped to comparisons against the literal, which is the shape
        that spread. The constant itself lives in `wheel_path`.
        """
        offenders: list[str] = []
        for source in SOURCE_ROOT.rglob("*.py"):
            if source.name == "wheel_path.py" or "agent-metadata" in source.parts:
                continue
            try:
                tree = ast.parse(source.read_text(encoding="utf-8"))
            except (OSError, SyntaxError, ValueError):
                continue
            for node in ast.walk(tree):
                if not isinstance(node, ast.Compare):
                    continue
                if not (
                    isinstance(node.left, ast.Attribute) and node.left.attr == "suffix"
                ):
                    continue
                for comparator in node.comparators:
                    if (
                        isinstance(comparator, ast.Constant)
                        and comparator.value == ".whl"
                    ):
                        offenders.append(
                            f"{source.relative_to(SOURCE_ROOT)}:{node.lineno}"
                        )

        assert offenders == [], (
            "a wheel-file predicate was spelled by hand instead of calling "
            f"names_a_wheel / is_readable_wheel: {offenders}"
        )
