"""`house-rules check --base REF`: show only the findings REF doesn't have.

Each test commits a base with old findings, tags it, then adds a finding, so
a rule goes over its ceiling by one. With `--base` the report lists and marks
that one finding; without it, every finding of the rule, as before. The
verdict is the same either way.
"""

from __future__ import annotations

import json
from typing import Final

import pytest

from conftest import NO_PRINT, SETTINGS, SOURCE, FixtureRepo
from house_rules.cli import main
from house_rules.history import new_findings
from house_rules.scan import Finding

BASE: Final[str] = "base"
OLD_PRINTS: Final[str] = "".join(f"print({n})\n" for n in range(1, 6))
NEW_LINE: Final[int] = 6
WITH_NEW: Final[str] = OLD_PRINTS + "print('new')\n"
CEILING_FIVE: Final[str] = (
    SETTINGS + "\n[ceilings]\nno-print = { count = 5, revision = 1 }\n"
)
MARK: Final[str] = "::error file=src/app.py,line="
MARK_TITLE: Final[str] = "title=house-rules no-print::"


def run_check(
    capsys: pytest.CaptureFixture[str], *arguments: str
) -> tuple[int, str, str]:
    """Run `house-rules check` in the working directory.

    Args:
        capsys: pytest's output capture.
        *arguments: Extra arguments.

    Returns:
        The exit code, stdout and stderr.
    """
    code = main(["check", *arguments])
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def marked_lines(out: str) -> list[int]:
    """The lines a github report marks for the `no-print` rule.

    Args:
        out: The report.

    Returns:
        Each marked line in `src/app.py`, in order.
    """
    return [
        int(line.removeprefix(MARK).split(",", 1)[0])
        for line in out.splitlines()
        if line.startswith(MARK) and MARK_TITLE in line
    ]


@pytest.fixture
def over_by_one(repo: FixtureRepo) -> FixtureRepo:
    """A repo whose base has five findings at a ceiling of five, then one more.

    The base is committed and tagged `base`; the sixth finding is committed
    on top, as a pull request's branch has it.

    Args:
        repo: The fixture repo.

    Returns:
        The repo, one over its ceiling.
    """
    repo.write(SOURCE, OLD_PRINTS)
    repo.write("house-rules.toml", CEILING_FIVE)
    repo.snapshot()
    repo.tag(BASE)
    repo.write(SOURCE, WITH_NEW)
    repo.snapshot()
    return repo


def test_base_marks_only_the_new_finding(
    over_by_one: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """With `--base`, github marks the one finding the base lacks.

    Args:
        over_by_one: The repo, one over its ceiling.
        capsys: pytest's output capture.
    """
    code, out, _ = run_check(capsys, "--format", "github", "--base", BASE)

    assert code == 1
    assert marked_lines(out) == [NEW_LINE]
    assert "Findings of the rules above their ceilings, new since base:" in out
    assert "no-print: 6 findings, above the ceiling of 5" in out


def test_without_base_every_finding_is_marked(
    over_by_one: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """The control: without `--base`, every finding of the rule is marked.

    Args:
        over_by_one: The repo, one over its ceiling.
        capsys: pytest's output capture.
    """
    code, out, _ = run_check(capsys, "--format", "github")

    assert code == 1
    assert marked_lines(out) == list(range(1, NEW_LINE + 1))
    assert "Findings of the rules above their ceilings:" in out


def test_base_marks_one_more_copy_of_old_code(
    repo: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """A finding whose code the file already had is marked on its own line.

    The base holds `print(1)` five times, each after its own assignment;
    the branch adds a sixth at the top. Only the line it wrote is marked.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
    """
    old = "".join(f"x{n} = {n}\nprint(1)\n" for n in range(1, 6))
    repo.write(SOURCE, old)
    repo.write("house-rules.toml", CEILING_FIVE)
    repo.snapshot()
    repo.tag(BASE)
    repo.write(SOURCE, "y = 0\nprint(1)\n" + old)

    code, out, _ = run_check(capsys, "--format", "github", "--base", BASE)

    assert code == 1
    assert marked_lines(out) == [2]


def test_base_keeps_the_verdict(
    over_by_one: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """`--base` narrows what is shown; the verdict and the counts stay.

    Args:
        over_by_one: The repo, one over its ceiling.
        capsys: pytest's output capture.
    """
    plain_code, plain, _ = run_check(capsys, "--format", "json")
    based_code, based, _ = run_check(capsys, "--format", "json", "--base", BASE)

    plain_report, based_report = json.loads(plain), json.loads(based)
    assert plain_code == based_code == 1
    assert plain_report["ok"] is based_report["ok"] is False
    assert plain_report["problems"] == based_report["problems"]
    assert plain_report["findings"] == based_report["findings"]
    assert (plain_report["base"], plain_report["new_findings"]) == (None, [])
    assert based_report["base"] == BASE
    assert [f["line"] for f in based_report["new_findings"]] == [NEW_LINE]


def test_base_passes_what_passes(
    repo: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """A check within its ceilings passes with `--base`, as without it.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
    """
    repo.write(SOURCE, OLD_PRINTS)
    repo.write("house-rules.toml", CEILING_FIVE)
    repo.snapshot()
    repo.tag(BASE)

    code, out, _ = run_check(capsys, "--format", "github", "--base", BASE)

    assert code == 0
    assert marked_lines(out) == []
    assert out.rstrip().endswith("check passed")


def test_a_file_the_base_lacks_is_all_new(
    over_by_one: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """Every finding in a file the base doesn't have is new.

    Args:
        over_by_one: The repo, one over its ceiling.
        capsys: pytest's output capture.
    """
    over_by_one.write("src/added.py", "print('a')\nprint('b')\n")

    code, out, _ = run_check(capsys, "--base", BASE)

    assert code == 1
    listed = out.split("new since base:")[1]
    assert "src/added.py:1:1: [no-print]" in listed
    assert "src/added.py:2:1: [no-print]" in listed
    assert f"src/app.py:{NEW_LINE}:1: [no-print]" in listed
    assert "src/app.py:1:1:" not in listed


def test_base_says_when_nothing_is_new(
    over_by_one: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """A rule over its ceiling with nothing new since the base still fails.

    Here the branch lowered the ceiling below the base's own count, so no
    finding is new, nothing is marked, and the report says why.

    Args:
        over_by_one: The repo, one over its ceiling.
        capsys: pytest's output capture.
    """
    over_by_one.write(SOURCE, OLD_PRINTS)
    over_by_one.write("house-rules.toml", CEILING_FIVE.replace("= 5", "= 4"))

    code, out, _ = run_check(capsys, "--format", "github", "--base", BASE)

    assert code == 1
    assert marked_lines(out) == []
    assert "No finding of the rules above their ceilings is new since base." in out


def test_a_finding_under_a_comment_at_the_base_is_new_without_it(
    over_by_one: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """A finding the base hid under a named comment is new once uncovered.

    Args:
        over_by_one: The repo, one over its ceiling.
        capsys: pytest's output capture.
    """
    over_by_one.write(
        SOURCE, OLD_PRINTS + "print('kept')  # ast-grep-ignore: no-print\n"
    )
    over_by_one.snapshot()
    over_by_one.tag("hidden")
    over_by_one.write(SOURCE, OLD_PRINTS + "print('kept')\n")

    code, out, _ = run_check(capsys, "--format", "github", "--base", "hidden")

    assert code == 1
    assert marked_lines(out) == [NEW_LINE]


@pytest.mark.parametrize("ref", ["no-such-ref", "--help"])
def test_a_base_git_cannot_find_is_an_error(
    over_by_one: FixtureRepo, capsys: pytest.CaptureFixture[str], ref: str
) -> None:
    """A ref git can't resolve exits 2 with a message naming the fix.

    Args:
        over_by_one: The repo, one over its ceiling.
        capsys: pytest's output capture.
        ref: The ref.
    """
    code, out, err = run_check(capsys, f"--base={ref}")

    assert (code, out) == (2, "")
    assert err.startswith(f"house-rules: --base {ref}: git can't find that commit")
    assert "fetch-depth: 0" in err


def _finding(line: int, text: str) -> Finding:
    """A `no-print` finding on a line.

    Args:
        line: Its line.
        text: Its matched code.

    Returns:
        The finding.
    """
    return Finding(NO_PRINT, SOURCE, line, 1, line, len(text) + 1, "", "", text)


def test_new_findings_traces_lines_through_the_edit() -> None:
    """One more copy of old code marks only the line the edit wrote."""
    before_text = "print(1)\nprint(1)\n"
    now_text = "x = 0\nprint(1)\nprint(1)\nprint(1)\n"
    before = [_finding(1, "print(1)"), _finding(2, "print(1)")]
    now = [_finding(line, "print(1)") for line in (2, 3, 4)]

    assert [f.line for f in new_findings(now, before, now_text, before_text)] == [4]


def test_new_findings_lets_moved_code_be() -> None:
    """Code that moved is not new; code the edit added is."""
    before_text = "print(1)\nprint(2)\n"
    now_text = "print(2)\nprint(3)\nprint(1)\n"
    before = [_finding(1, "print(1)"), _finding(2, "print(2)")]
    now = [_finding(1, "print(2)"), _finding(2, "print(3)"), _finding(3, "print(1)")]

    assert [f.line for f in new_findings(now, before, now_text, before_text)] == [2]
