"""`house-rules refactor` on a small package, with the real Pyrefly."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from conftest import FixtureRepo
from house_rules.cli import main
from house_rules.jsonio import JsonObject, JsonValue, Node
from house_rules.refactor import server
from house_rules.refactor.source import (
    from_imports,
    module_name,
    position_of,
    with_edits,
)
from house_rules.refactor.wire import (
    AtPosition,
    Document,
    FileEdits,
    Position,
    RefactorError,
    Span,
    TextEdit,
)

SHAPES = """\
from .units import METRE


class Shape:
    def area(self) -> int:
        return METRE


class Square(Shape):
    pass


class Tile(Square):
    pass


class Circle(Shape):
    pass
"""
USER = """\
from unittest.mock import patch

from app.shapes import Square

with patch("app.shapes.METRE", 2):
    print(Square().area())
"""
#: Imports inside functions, which Pyrefly doesn't fix.
LATE = """\
def corner():
    from .shapes import Tile
    return Tile


def module():
    from . import shapes
    return shapes
"""


@pytest.fixture
def package(repo: FixtureRepo) -> FixtureRepo:
    """A package whose `shapes` module is imported and named in a string.

    Args:
        repo: The fixture repo.

    Returns:
        The repo.
    """
    repo.write("src/app.py", "").unlink()
    repo.write("pyproject.toml", "[project]\nname = 'app'\nversion = '0'\n")
    repo.write("src/app/__init__.py", "")
    repo.write("src/app/geometry/__init__.py", "")
    repo.write("src/app/units.py", "METRE = 1\n")
    repo.write("src/app/shapes.py", SHAPES)
    repo.write("src/app/late.py", LATE)
    repo.write("src/use.py", USER)
    return repo


def run(capsys: pytest.CaptureFixture[str], *arguments: str) -> tuple[int, str, str]:
    """Run `house-rules refactor`.

    Args:
        capsys: pytest's output capture.
        *arguments: What follows `refactor`.

    Returns:
        The exit code, stdout and stderr.
    """
    code = main(["refactor", *arguments])
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_tree_indents_each_generation(
    package: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """A grandchild sits under its parent, and only there.

    Args:
        package: The fixture package.
        capsys: pytest's output capture.
    """
    code, out, _ = run(capsys, "tree", "src/app/shapes.py", "Shape")

    assert code == 0
    assert out.splitlines() == [
        "Shape  src/app/shapes.py:4",
        "  Square  src/app/shapes.py:9",
        "    Tile  src/app/shapes.py:13",
        "  Circle  src/app/shapes.py:17",
    ]


def test_uses_finds_a_call_through_a_subclass(
    package: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """A method's use is found where the object is of a subclass.

    Args:
        package: The fixture package.
        capsys: pytest's output capture.
    """
    code, out, _ = run(capsys, "uses", "src/app/shapes.py", "Shape/area")

    assert (code, out) == (0, "src/use.py:6\n")


def test_move_previews_then_applies(
    package: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """The preview changes nothing; `--apply` fixes both sides' imports.

    The patch string sits in a file whose import is fixed, and is still listed.

    Args:
        package: The fixture package.
        capsys: pytest's output capture.
    """
    new = "src/app/geometry/forms.py"

    code, out, _ = run(capsys, "move", "src/app/shapes.py", new)

    assert code == 0
    assert "Would move src/app/shapes.py to src/app/geometry/forms.py" in out
    assert 'src/use.py:5: with patch("app.shapes.METRE", 2):' in out
    assert "src/use.py:3" not in out
    assert "src/app/late.py:7: from . import shapes" in out
    assert package.read("src/app/shapes.py") == SHAPES
    assert package.read("src/use.py") == USER

    code, out, _ = run(capsys, "move", "src/app/shapes.py", new, "--apply")

    assert code == 0
    assert not (package.root / "src/app/shapes.py").exists()
    assert "from app.geometry.forms import Square" in package.read("src/use.py")
    assert package.read("src/app/late.py") == LATE.replace(
        "from .shapes", "from app.geometry.forms"
    )
    moved = package.read(new)
    assert moved == SHAPES.replace("from .units", "from app.units")


@pytest.mark.parametrize(
    ("arguments", "reason"),
    [
        (("uses", "src/app/shapes.py", "Nope"), "defines no Nope"),
        (("move", "src/app/shapes.py", "src/app/units.py"), "exists already"),
        (("move", "src/app/shapes.py", "src/app/shapes.txt"), "not a Python file"),
        (("move", "src/app/__init__.py", "src/app/other.py"), "can't move a package"),
        (("move", "src/app/shapes.py", "src/app/new/a.py"), "add its __init__.py"),
        (("uses", "src/missing.py", "x"), "does not exist"),
    ],
)
def test_a_question_it_cannot_answer_exits_2(
    package: FixtureRepo,
    capsys: pytest.CaptureFixture[str],
    arguments: tuple[str, ...],
    reason: str,
) -> None:
    """Each refusal says why, before Pyrefly starts.

    Args:
        package: The fixture package.
        capsys: pytest's output capture.
        arguments: The command.
        reason: Part of what it says.
    """
    code, _, err = run(capsys, *arguments)

    assert code == 2
    assert reason in err


def test_without_a_project_file_it_refuses(
    package: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """Pyrefly would miss `src/use.py` here and say nothing.

    Args:
        package: The fixture package.
        capsys: pytest's output capture.
    """
    (package.root / "pyproject.toml").unlink()

    code, _, err = run(capsys, "uses", "src/app/shapes.py", "Shape/area")

    assert code == 2
    assert "has no pyproject.toml" in err


def test_without_pyrefly_it_names_the_extra(
    package: FixtureRepo,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A repo that installed only the rules learns what to install.

    Args:
        package: The fixture package.
        capsys: pytest's output capture.
        monkeypatch: pytest's patcher.
    """
    monkeypatch.setattr(server, "PYREFLY", "no-such-pyrefly")

    code, _, err = run(capsys, "uses", "src/app/shapes.py", "Shape")

    assert code == 2
    assert "house-rules[refactor]" in err


def test_without_click_it_names_the_extra(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The rest of the runner never imports click, so its absence is reported.

    Args:
        capsys: pytest's output capture.
        monkeypatch: pytest's patcher.
    """
    monkeypatch.delitem(sys.modules, "house_rules.refactor.cli", raising=False)
    monkeypatch.setitem(sys.modules, "click", None)

    code, _, err = run(capsys, "uses", "x.py", "y")

    assert code == 2
    assert "house-rules[refactor]" in err


def test_edits_count_utf16_units_and_keep_line_endings() -> None:
    """An emoji is two units wide, a form feed ends no line, and CRLF stays."""
    source = "a = '\U0001f600'; old\r\n\x0cb = old\r\n"
    edits = (
        TextEdit(Span(Position(0, 10), Position(0, 13)), "new"),
        TextEdit(Span(Position(1, 5), Position(1, 8)), "newer"),
    )

    assert with_edits(source, edits) == "a = '\U0001f600'; new\r\n\x0cb = newer\r\n"


def test_every_form_of_from_import_is_named_in_full() -> None:
    """Dots are resolved, inside a function too, and each can be renamed."""
    source = (
        "from a.z import q\nfrom .import x\nfrom .y import (\n    k,\n)\n"
        "from ..c.d import e\ndef f():\n    from .. import g\n"
    )

    found = sorted(from_imports(source, "a.b.mod"), key=lambda one: one.line)

    assert [(one.module, one.is_relative) for one in found] == [
        ("a.z", False),
        ("a.b", True),
        ("a.b.y", True),
        ("a.c.d", True),
        ("a", True),
    ]
    assert found[1].brings_in("a.b.x")
    edits = tuple(one.renamed("m") for one in found)
    assert with_edits(source, edits) == (
        "from m import q\nfrom mimport x\nfrom m import (\n    k,\n)\n"
        "from m import e\ndef f():\n    from m import g\n"
    ).replace("mimport", "m import")


def test_an_import_above_the_package_is_refused() -> None:
    """It has no full name, so the move would break it."""
    with pytest.raises(RefactorError, match="line 1"):
        from_imports("from ..x import y\n", "a.mod")


def test_position_of_a_decorated_async_method() -> None:
    """The place is the name's, not the decorator's or the keyword's."""
    source = "class A:\n    @staticmethod\n    async def go(): ...\n"

    assert position_of(source, "A/go") == Position(2, 14)


def test_module_name_stops_at_the_outermost_package(package: FixtureRepo) -> None:
    """A source folder without `__init__.py` isn't part of the name.

    Args:
        package: The fixture package.
    """
    assert module_name(package.root / "src/app/shapes.py") == "app.shapes"
    assert module_name(package.root / "src/use.py") == "use"


def test_messages_use_the_protocols_names() -> None:
    """Field names go out in camelCase, nested ones too."""
    question = AtPosition(Document("file:///a.py"), Position(1, 2))

    assert question.encode() == (
        b'{"textDocument": {"uri": "file:///a.py"}, '
        b'"position": {"line": 1, "character": 2}}'
    )


def test_an_edit_that_deletes_a_file_is_refused() -> None:
    """Dropping it without a word would leave the repo half changed."""
    answer = Node({"documentChanges": [{"kind": "delete", "uri": "file:///a.py"}]})

    with pytest.raises(RefactorError, match="delete a file"):
        FileEdits.read_all(answer)


def test_file_edits_read_either_form() -> None:
    """The older `changes` form gives the same edits as `documentChanges`."""
    spot: JsonObject = {"line": 0, "character": 0}
    edits: list[JsonValue] = [{"range": {"start": spot, "end": spot}, "newText": "x"}]
    old = Node({"changes": {"file:///a.py": edits}})
    new = Node(
        {"documentChanges": [{"textDocument": {"uri": "file:///a.py"}, "edits": edits}]}
    )

    assert FileEdits.read_all(old) == FileEdits.read_all(new)
    assert FileEdits.read_all(old)[0].path == Path("/a.py")
