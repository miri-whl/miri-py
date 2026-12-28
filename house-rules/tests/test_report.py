"""`house-rules refactor report`, and the complexity it counts."""

from __future__ import annotations

import ast
from typing import Final

import pytest

from conftest import FixtureRepo
from house_rules.cli import main
from house_rules.complexity import functions
from house_rules.jsonio import decode

BRANCHING: Final[str] = """\
def branchy(a):
    if a == 1:
        return 1
    elif a == 2:
        return 2
    for one in a:
        print(one)
    return 0


def plain():
    return 1
"""
#: Each construct Ruff's C901 counts, with the complexity Ruff 0.6.9 gives.
COUNTED: Final[tuple[tuple[str, int], ...]] = (
    ("pass", 1),
    ("if a: pass\n    else: pass", 2),
    ("if a: pass\n    elif b: pass\n    else: pass", 3),
    ("while a: pass\n    else: pass", 2),
    ("for x in a:\n        if x: pass", 3),
    ("try: pass\n    except A: pass\n    except B: pass", 3),
    ("try: pass\n    except A: pass\n    else: pass\n    finally: pass", 3),
    ("with a:\n        if b: pass", 2),
    ("return a and b or [c for c in d if c]", 1),
    ("return 1 if a else 2", 1),
    ("match a:\n        case 1: pass\n        case _: pass", 2),
    ("match a:\n        case 1: pass\n        case _ if b: pass", 3),
    ("match a:\n        case 1: pass\n        case b as c: pass", 3),
    ("def g():\n        if a: pass", 3),
    ("class C:\n        def g(self): pass", 2),
)


def run(capsys: pytest.CaptureFixture[str], *arguments: str) -> tuple[int, str, str]:
    """Run `house-rules refactor report`.

    Args:
        capsys: pytest's output capture.
        *arguments: What follows `report`.

    Returns:
        The exit code, stdout and stderr.
    """
    code = main(["refactor", "report", *arguments])
    captured = capsys.readouterr()
    return code, captured.out, captured.err


@pytest.mark.parametrize(("body", "expected"), COUNTED)
def test_complexity_counts_what_ruff_counts(body: str, expected: int) -> None:
    """A repo that has Ruff's limit on sees the same numbers.

    Args:
        body: A function's body.
        expected: Its complexity by Ruff.
    """
    first = functions(ast.parse(f"def f(a):\n    {body}\n"))[0]

    assert first.complexity == expected


def test_functions_are_named_by_what_holds_them() -> None:
    """A method and a nested function carry the names around them."""
    source = "class A:\n    async def b(self):\n        def c(): ...\n"

    found = functions(ast.parse(source))

    assert [(one.name, one.line, one.length) for one in found] == [
        ("A/b", 2, 2),
        ("A/b/c", 3, 1),
    ]


def test_the_ranking_puts_the_most_points_first_and_says_why(
    repo: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """Findings, complexity and length each give points under their file.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
    """
    repo.write("src/branchy.py", BRANCHING)
    repo.write("src/long.py", "x = 1\n" * 19)
    repo.write("src/loud.py", "print(1)\n")

    code, out, _ = run(capsys, "--max-complexity", "1", "--max-lines", "20")

    assert code == 0
    assert out.startswith(
        "Where to refactor first: 3 of 4 files have points, "
        "and these are the first 3.\n"
        "  1. src/long.py  (5 points)\n"
        "      +5 for length: 19 of 20 lines\n"
        "  2. src/branchy.py  (4 points)\n"
        "      +1 for findings: no-print 1\n"
        "      +3 for complexity above 1: branchy 4\n"
        "  3. src/loud.py  (1 point)\n"
        "      +1 for findings: no-print 1\n"
    )
    assert "    4  src/branchy.py:1 branchy, 8 lines" in out
    assert "     19  src/long.py" in out
    assert "no-print (ceiling none): most in src/branchy.py 1, src/loud.py 1" in out
    assert "Names nothing uses are left out." in out


def test_the_json_holds_every_file_and_its_reasons(
    repo: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """`--top` shortens only the text.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
    """
    repo.write("src/branchy.py", BRANCHING)
    repo.write("src/loud.py", "print(1)\nprint(2)\n")

    code, out, _ = run(capsys, "--json", "--top", "1", "--max-complexity", "3")
    report = decode(out)

    assert code == 0
    assert [
        (
            one.at("rank").number(),
            one.at("file").text(),
            one.at("finding_points").number(),
            one.at("complexity_points").number(),
        )
        for one in report.at("files").each()
    ] == [(1, "src/branchy.py", 1, 1), (2, "src/loud.py", 2, 0)]
    assert report.at("looked_for_unused").value is False


def test_a_clean_repo_and_a_file_that_does_not_parse(
    repo: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """Neither stops the report.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
    """
    repo.write("src/broken.py", "def (:\n")

    code, out, _ = run(capsys)

    assert code == 0
    assert out.startswith("No file of the 2 read has points.\n")
    assert "can't parse them:\n  src/broken.py\n" in out


def test_unused_names_give_points_when_asked(
    repo: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """`--unused` runs the scan and names what it found.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
    """
    repo.write("pyproject.toml", "[project]\nname = 'app'\nversion = '0'\n")
    repo.write("src/spare.py", "def spare(): ...\n")

    code, out, _ = run(capsys, "--unused")

    assert code == 0
    assert "+1 for names nothing uses: spare" in out
    assert "Names nothing uses are left out." not in out


def test_settings_that_do_not_read_exit_2(
    repo: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """The reason goes to stderr.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
    """
    repo.write("house-rules.toml", 'local-rules = ["nowhere"]\n')

    code, _, err = run(capsys)

    assert code == 2
    assert "nowhere" in err
