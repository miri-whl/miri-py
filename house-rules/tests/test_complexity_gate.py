"""The rule `complex-function`, which a repo turns on with `[complexity]`."""

from __future__ import annotations

import json
from typing import Final

import pytest

from conftest import SETTINGS, SOURCE, FixtureRepo
from house_rules.catalog import load_rule_set
from house_rules.cli import main
from house_rules.config import ConfigError, load_settings
from house_rules.constants import COMPLEX_FUNCTION, HookMode
from house_rules.hooks import run_hook
from house_rules.jsonio import decode

GATED: Final[str] = """\
paths = ["src"]

[complexity]
threshold = 2

[ceilings]
complex-function = { count = 1, revision = 1 }
"""
#: A function of complexity 4, the most complex in the fixture.
WORST: Final[str] = """\
def worst(a):
    if a: return 1
    if a: return 2
    if a: return 3
"""
#: One of complexity 3: above the threshold, and below the worst.
SECOND: Final[str] = """\


class Row:
    @property
    def second(self):
        if self.a: return 1
        if self.a: return 2
"""
#: One at the threshold, which doesn't count.
ALLOWED: Final[str] = """\


def allowed(a):
    if a: return 1
"""


@pytest.fixture
def gated(repo: FixtureRepo) -> FixtureRepo:
    """A repo that holds one complex function, at a ceiling of 1.

    Args:
        repo: The fixture repo.

    Returns:
        The repo.
    """
    repo.write("house-rules.toml", GATED)
    repo.write(SOURCE, WORST + ALLOWED)
    repo.snapshot()
    return repo


def test_a_new_function_below_the_worst_one_fails(
    gated: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """A limit on the worst function alone lets this one through.

    Args:
        gated: The fixture repo.
        capsys: pytest's output capture.
    """
    assert main(["check"]) == 0
    capsys.readouterr()

    gated.write(SOURCE, WORST + ALLOWED + SECOND)
    code = main(["check", "--base", "HEAD"])
    out = capsys.readouterr().out

    assert code == 1
    assert "complex-function: 2 of 1 (over-ceiling)" in out
    assert (
        "src/app.py:13:5: [complex-function] Row/second has a complexity of 3, above 2."
        in out
    )
    assert "worst has" not in out


def test_an_edit_inside_an_old_complex_function_is_not_new(
    gated: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """Only its first line tells one function from another.

    Args:
        gated: The fixture repo.
        capsys: pytest's output capture.
    """
    edited = WORST.replace("return 3", "return 4")
    gated.write(SOURCE, edited + ALLOWED + SECOND)

    main(["check", "--base", "HEAD"])

    assert "worst has" not in capsys.readouterr().out


def test_a_split_function_lowers_the_count(
    gated: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """`check` then says to lower the ceiling, and `baseline` does it.

    Args:
        gated: The fixture repo.
        capsys: pytest's output capture.
    """
    gated.write(SOURCE, ALLOWED)

    assert main(["check"]) == 0
    assert "Lower it: `house-rules baseline complex-function`" in (
        capsys.readouterr().out
    )
    assert main(["baseline", COMPLEX_FUNCTION]) == 0
    assert "complex-function = { count = 0, revision = 1 }" in gated.read(
        "house-rules.toml"
    )


def test_an_ignore_comment_and_an_exempt_path_work_as_for_any_rule(
    gated: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """The comment's finding is listed and not counted; the path's is dropped.

    Args:
        gated: The fixture repo.
        capsys: pytest's output capture.
    """
    gated.write(SOURCE, f"# ast-grep-ignore: complex-function\n{WORST}")
    gated.write("src/old.py", WORST)
    gated.write(
        "house-rules.toml", f'{GATED}\n[exempt]\ncomplex-function = ["src/old.py"]\n'
    )

    code = main(["check", "--format", "json"])
    report = decode(capsys.readouterr().out)

    assert code == 0
    assert report.at("findings").each() == ()
    hidden = report.at("suppressed").each()
    assert [one.at("path").text() for one in hidden] == [SOURCE]


def test_the_edit_hook_stops_a_function_that_grew(gated: FixtureRepo) -> None:
    """The edit that takes a function over the threshold is handed back.

    Args:
        gated: The fixture repo.
    """
    grown = ALLOWED.replace("return 1", "return 1\n    if a: return 2")
    path = gated.write(SOURCE, WORST + grown)
    payload = json.dumps({"tool_input": {"file_path": str(path)}})

    outcome = run_hook(HookMode.EDIT, payload, gated.root)

    assert outcome.code == 2
    assert "allowed has a complexity of 3" in outcome.stderr


def test_without_the_table_there_is_no_such_rule(
    repo: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """A repo that upgrades sees nothing new.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
    """
    repo.write(SOURCE, WORST)
    main(["baseline"])
    capsys.readouterr()

    assert main(["check"]) == 0
    assert COMPLEX_FUNCTION not in capsys.readouterr().out
    rule_set = load_rule_set(load_settings(repo.root))
    assert rule_set.scan_dirs == rule_set.rule_dirs


def test_a_repo_that_turns_it_on_is_told_to_record_a_ceiling(
    repo: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """The editor's config leaves the rule out, since it would mark everything.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
    """
    repo.write("house-rules.toml", f"{SETTINGS}\n[complexity]\nthreshold = 10\n")

    assert main(["check"]) == 1
    assert "complex-function is on, and has no ceiling here." in capsys.readouterr().out
    assert main(["config"]) == 0
    assert "measured" not in repo.read(".house-rules/build/sgconfig.yml")


def test_a_file_python_cannot_parse_stops_the_check(
    gated: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """A count that skipped the file would pass and be wrong.

    Args:
        gated: The fixture repo.
        capsys: pytest's output capture.
    """
    gated.write("src/broken.py", "def f():\n    return 1\n\nx = = 2\n")

    code = main(["check"])

    assert code == 2
    assert "src/broken.py: this Python can't parse the file" in capsys.readouterr().err


@pytest.mark.parametrize(
    "table",
    ["threshold = 0", "threshold = true", 'threshold = "10"', "", "limit = 10"],
)
def test_a_table_that_does_not_read_is_an_error(repo: FixtureRepo, table: str) -> None:
    """A misspelt key can't leave the rule off without a word.

    Args:
        repo: The fixture repo.
        table: What the table holds.
    """
    repo.write("house-rules.toml", f"[complexity]\n{table}\n")

    with pytest.raises(ConfigError, match="threshold = <a whole number"):
        load_settings(repo.root)


def test_the_report_uses_the_threshold_and_counts_a_function_once(
    gated: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """The finding and the complexity are one problem.

    Args:
        gated: The fixture repo.
        capsys: pytest's output capture.
    """
    main(["refactor", "report"])

    out = capsys.readouterr().out
    assert "src/app.py  (2 points)\n      +2 for complexity above 2: worst 4\n" in out
    assert "for findings" not in out
