"""`house-rules refactor unused` on a small package, with the real Pyrefly."""

from __future__ import annotations

from pathlib import Path, PurePath
from typing import Final

import pytest

from conftest import FixtureRepo
from house_rules.cli import main
from house_rules.jsonio import Node, decode
from house_rules.refactor.mentions import CodeFile, Form
from house_rules.refactor.names import Excuse, definitions, is_test
from house_rules.refactor.wire import Position

#: One name for each conclusion, and one for each reason not to judge.
CORE: Final[str] = """\
import importlib.abc
import json
import sys
from dataclasses import dataclass
from typing import Protocol

from missing_library import Plugin

LIMIT = 3
_SPARE = 4
ONLY_FOR_SPARE = 5


def spare():
    \"\"\"Uses a constant nothing else needs.\"\"\"
    return ONLY_FOR_SPARE + spare()


def used():
    return LIMIT


def renamed():
    return 1


def bound():
    return 1


def described():
    return 1


def exported():
    return 1


def tested():
    return 1


def windows_only():
    return 1


if sys.platform == "win32":
    windows_only()


class Reader(Protocol):
    def read_row(self) -> int: ...


class FileReader:
    def read_row(self) -> int:
        return self._helper()

    def _helper(self) -> int:
        return 1

    def shared(self) -> int:
        return 1

    def __len__(self) -> int:
        return 0

    @property
    def width(self) -> int:
        return 1

    @width.setter
    def width(self, value: int) -> None: ...


class Other:
    def shared(self) -> int:
        return 2


class Encoder(json.JSONEncoder):
    def default(self, o): ...

    def extra(self): ...


class Loader(importlib.abc.Loader):
    def get_code(self, fullname): ...


class Hooked(Plugin):
    def on_start(self): ...


class Base:
    def run(self): ...


class Child(Base):
    def run(self): ...


class Gone:
    def inner(self): ...


@dataclass
class Plain:
    size: int = 0


@Plugin.register
def registered(): ...


class Walker:
    def visit_Name(self, node): ...
"""
USER: Final[str] = """\
from app.core import renamed as other
from app.core import (
    Base,
    Child,
    Encoder,
    FileReader,
    Hooked,
    Loader,
    Other,
    Plain,
    Reader,
    Walker,
    used,
)


def start(reader: Reader, unknown):
    other()
    used()
    reader.read_row()
    unknown.shared
    return Other().shared(), FileReader(), Encoder, Hooked, Base, Child, Plain, Loader


start(Walker, 1)
"""
SETTINGS_FILE: Final[str] = "check: app.core:bound\n"
TESTS: Final[str] = """\
from app.core import tested


def test_it():
    assert tested() == 1
"""


@pytest.fixture
def package(repo: FixtureRepo) -> FixtureRepo:
    """A package with a name for each thing the scan can conclude.

    Args:
        repo: The fixture repo.

    Returns:
        The repo.
    """
    repo.write("src/app.py", "").unlink()
    repo.write("pyproject.toml", "[project]\nname = 'app'\nversion = '0'\n")
    repo.write(
        "src/app/__init__.py",
        'from app.core import exported\n\n__all__ = ["exported"]\n',
    )
    repo.write("src/app/core.py", CORE)
    repo.write("src/app/user.py", USER)
    repo.write("settings.yaml", SETTINGS_FILE)
    repo.write("docs/guide.md", "`described` is for people.\n")
    repo.write("tests/test_core.py", TESTS)
    return repo


def run(capsys: pytest.CaptureFixture[str], *arguments: str) -> tuple[int, str, str]:
    """Run `house-rules refactor unused`.

    Args:
        capsys: pytest's output capture.
        *arguments: What follows `unused`.

    Returns:
        The exit code, stdout and stderr.
    """
    code = main(["refactor", "unused", *arguments])
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def standings(report: Node) -> dict[str, str]:
    """What the JSON concludes about each name.

    Args:
        report: The document.

    Returns:
        Each listed name's standing.
    """
    return {
        one.at("name").text(): one.at("standing").text()
        for one in report.at("names").each()
    }


def test_each_name_gets_the_conclusion_its_evidence_supports(
    package: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """Only names nothing uses are listed, each under the right heading.

    `renamed` is used through `import ... as`, and `windows_only` only on a
    platform Pyrefly skips. `FileReader/shared` may be what `unknown.shared`
    means, so it is not called unused.

    Args:
        package: The fixture package.
        capsys: pytest's output capture.
    """
    code, out, _ = run(capsys, "--json")
    report = decode(out)

    assert code == 0
    assert standings(report) == {
        "_SPARE": "unused",
        "spare": "unused",
        "FileReader/width": "unused",
        "Encoder/extra": "unused",
        "Gone": "unused",
        "ONLY_FOR_SPARE": "used-by-unused",
        "tested": "tests-only",
        "exported": "exported-only",
        "described": "named-in-passing",
        "bound": "named-as-text",
        "FileReader/shared": "named-as-text",
    }
    excused = {
        name: count.number() for name, count in report.at("excused").named().items()
    }
    assert excused == {
        "dunder": 1,
        "decorated": 1,
        "visitor": 1,
        "protocol": 2,
        "override": 2,
        "library": 1,
        "unknown-base": 1,
    }
    places = {
        one.at("name").text(): [
            f"{place.at('file').text()}:{place.at('line').number()}"
            for place in one.at("places").each()
        ]
        for one in report.at("names").each()
    }
    assert places["bound"] == ["settings.yaml:1"]
    assert places["FileReader/shared"] == ["src/app/user.py:21"]
    assert places["tested"] == ["tests/test_core.py:1", "tests/test_core.py:5"]


def test_the_text_separates_private_names_and_deletes_nothing(
    package: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """A person reads private names first, and is told what to check.

    Args:
        package: The fixture package.
        capsys: pytest's output capture.
    """
    code, out, _ = run(capsys, "src/app/core.py")

    assert code == 0
    assert (
        "Nothing else writes the name (5):\n"
        "  private (1)\n"
        "    src/app/core.py:10: constant _SPARE\n"
        "  public (4)\n"
        "    src/app/core.py:14: function spare\n"
    ) in out
    assert "function bound (1 place settings.yaml:1)" in out
    assert "Not judged:\n  1 dunder names\n" in out
    assert "Nothing was deleted." in out
    assert package.read("src/app/core.py") == CORE


def test_the_same_name_in_other_code_is_said_apart(
    package: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """Pyrefly tells which of two names a use means.

    Args:
        package: The fixture package.
        capsys: pytest's output capture.
    """
    package.write("src/app/user.py", USER.replace("    unknown.shared\n", ""))

    _, out, _ = run(capsys, "--json")

    assert standings(decode(out))["FileReader/shared"] == "same-name"


def test_a_method_definition_is_not_a_call_to_a_function(
    package: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """`def spare(` in a class says nothing about a function named `spare`.

    Args:
        package: The fixture package.
        capsys: pytest's output capture.
    """
    package.write(
        "src/app/core.py", f"{CORE}\n\nclass Tool:\n    def spare(self): ...\n"
    )

    _, out, _ = run(capsys, "--json")

    assert standings(decode(out))["spare"] == "same-name"


def test_paths_narrow_what_is_judged_but_not_where_it_looks(
    package: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """A file with nothing to judge gives an empty answer.

    Args:
        package: The fixture package.
        capsys: pytest's output capture.
    """
    package.write("src/app/empty.py", "")

    code, out, _ = run(capsys, "src/app/empty.py")

    assert (code, out) == (0, "0 names defined, 0 worth a look\n")


def test_a_path_outside_the_repo_is_refused(
    package: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """It would be judged against files that aren't there.

    Args:
        package: The fixture package.
        capsys: pytest's output capture.
    """
    code, _, err = run(capsys, "src", str(package.root.parent))

    assert code == 2
    assert "is outside" in err


def test_a_file_that_does_not_parse_is_named(
    package: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """The rest of the scan goes on.

    Args:
        package: The fixture package.
        capsys: pytest's output capture.
    """
    package.write("src/app/broken.py", "def (:\n")

    code, out, _ = run(capsys)

    assert code == 0
    assert "can't parse them:\n  src/app/broken.py\n" in out


def test_a_module_about_tests_is_not_a_test() -> None:
    """The name alone decides only inside a tests folder."""
    test = "def test_it(): ...\n"

    assert is_test(PurePath("src/app/test_it.py"), test)
    assert not is_test(PurePath("src/app/test_coverage.py"), "def measure(): ...\n")
    assert is_test(PurePath("tests/helpers.py"), "")
    assert is_test(PurePath("conftest.py"), "")


def test_a_property_is_one_definition_and_blocks_are_read() -> None:
    """A getter and a setter share a name, and a guarded `def` still counts."""
    source = (
        "try:\n    import x\nexcept ImportError:\n    def x(): ...\n"
        "if True:\n    CAP: int = 1\nlower = 2\n"
        "class A:\n    @property\n    def b(self): ...\n"
        "    @b.setter\n    def b(self, v): ...\n"
    )

    found = {one.name: one for one in definitions(Path("a.py"), source, False)}

    assert list(found) == ["x", "CAP", "A", "A/b"]
    assert found["A/b"].extents == (range(9, 11), range(11, 13))
    assert found["A/b"].excuse is None


def test_pytest_calls_its_own_names() -> None:
    """Tests, fixtures and hooks are called by pytest; a helper isn't."""
    source = (
        "import pytest\n@pytest.fixture\ndef repo(): ...\n"
        "def pytest_configure(): ...\ndef test_a(): ...\ndef helper(): ...\n"
    )

    found = {one.name: one.excuse for one in definitions(Path("a.py"), source, True)}

    assert found == {
        "repo": Excuse.DECORATED,
        "pytest_configure": Excuse.TEST,
        "test_a": Excuse.TEST,
        "helper": None,
    }


def test_each_place_in_a_python_file_has_a_form() -> None:
    """Code, `__all__`, a patch path and a comment are told apart."""
    source = (
        "from a import name\n"
        '__all__ = ["name"]\n'
        'patch("a.name")\n'
        "name  # name\n"
        '"""Says name."""\n'
    )

    code = CodeFile.read(source)

    assert code.form_of(Position(0, 14)) is Form.CODE
    assert code.form_of(Position(1, 12)) is Form.EXPORT
    assert code.form_of(Position(2, 9)) is Form.BINDING
    assert code.form_of(Position(3, 0)) is Form.CODE
    assert code.form_of(Position(3, 8)) is Form.PROSE
    assert code.form_of(Position(4, 8)) is Form.PROSE
    imported = code.imported(Position(0, 14), "name")
    assert imported is not None
    assert imported.used
