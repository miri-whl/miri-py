"""`house-rules check`, run with the real ast-grep on a fixture repo."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from conftest import (
    LOCAL_DIR,
    NO_EVAL,
    NO_EVAL_RULE,
    NO_PRINT,
    SETTINGS,
    SOURCE,
    FixtureRepo,
    no_print_rule,
    shipped_package,
)
from house_rules import catalog
from house_rules.cli import main

PRINTS = "print(1)\nprint(2)\n"
CEILING_TWO = SETTINGS + "\n[ceilings]\nno-print = { count = 2, revision = 1 }\n"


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


def test_passes_at_the_ceiling(
    repo: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """Two findings under a ceiling of two pass.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
    """
    repo.write(SOURCE, PRINTS)
    repo.write("house-rules.toml", CEILING_TWO)

    code, out, _ = run_check(capsys)

    assert code == 0
    assert "no-print: 2 of 2 (within-ceiling)" in out
    assert out.rstrip().endswith("check passed")


def test_fails_above_the_ceiling_and_lists_the_findings(
    repo: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """A count above its ceiling fails and lists the rule's findings.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
    """
    repo.write(SOURCE, PRINTS + "print(3)\n")
    repo.write("house-rules.toml", CEILING_TWO)

    code, out, _ = run_check(capsys)

    assert code == 1
    assert "src/app.py:3:1: [no-print] Call the logger, not print." in out
    assert "no-print: 3 findings, above the ceiling of 2" in out
    assert "`house-rules rules no-print` says why the rule exists" in out


def test_says_to_lower_a_ceiling_the_count_is_under(
    repo: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """A count under its ceiling passes with a note to lower it.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
    """
    repo.write(SOURCE, "print(1)\n")
    repo.write("house-rules.toml", CEILING_TWO)

    code, out, _ = run_check(capsys)

    assert code == 0
    assert "under the ceiling of 2. Lower it: `house-rules baseline no-print`" in out


def test_fails_on_a_rule_with_no_ceiling(
    repo: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """A rule with no ceiling fails even at zero, and names the fix.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
    """
    code, out, _ = run_check(capsys)

    assert code == 1
    assert "no-print is a local rule with no ceiling here." in out
    assert "Run `house-rules baseline no-print`" in out


def test_fails_on_a_revision_newer_than_the_ceiling(
    repo: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """A rule whose revision moved past its ceiling's fails until re-baselined.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
    """
    repo.write(f"{LOCAL_DIR}/{NO_PRINT}.yml", no_print_rule(revision=2))
    repo.write("house-rules.toml", CEILING_TWO)

    code, out, _ = run_check(capsys)

    assert code == 1
    assert "no-print is at revision 2" in out
    assert "counted at revision 1" in out


def test_a_named_ignore_is_listed_and_not_counted(
    repo: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """A finding under `# ast-grep-ignore: <id>` is listed but not counted.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
    """
    repo.write(
        SOURCE,
        PRINTS + "print(3)  # ast-grep-ignore: no-print\n"
        "# ast-grep-ignore: no-print\nprint(4)\n",
    )
    repo.write("house-rules.toml", CEILING_TWO)

    code, out, _ = run_check(capsys)

    assert code == 0
    assert "no-print: 2 of 2" in out
    listed = out.split("Under an ignore comment (listed, not counted):")[1]
    assert "src/app.py:3:1: [no-print]" in listed
    assert "src/app.py:5:1: [no-print]" in listed


def test_a_bare_ignore_fails(
    repo: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """A bare `# ast-grep-ignore` fails the check, with its line.

    The empty `__init__.py` beside it is one ast-grep skips, which its
    `--inspect` output reports without a language.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
    """
    repo.write(SOURCE, PRINTS + "print(3)  # ast-grep-ignore\n")
    repo.write("src/__init__.py", "")
    repo.write("house-rules.toml", CEILING_TWO)

    code, out, _ = run_check(capsys)

    assert code == 1
    assert "src/app.py:3: `# ast-grep-ignore` names no rule" in out


def test_exempt_and_excluded_paths_are_not_counted(
    repo: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """`[exempt]` drops a rule's findings in a file; `exclude` skips the file.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
    """
    repo.write(SOURCE, PRINTS)
    repo.write("src/boundary.py", PRINTS)
    repo.write("src/pkg/_gen.py", PRINTS)
    repo.write(
        "house-rules.toml",
        'exclude = ["**/_gen.py"]\n'
        + CEILING_TWO
        + '\n[exempt]\nno-print = ["src/boundary.py"]\n',
    )

    code, out, _ = run_check(capsys)

    assert code == 0, out
    assert "no-print: 2 of 2" in out


def test_a_string_that_quotes_a_bare_ignore_is_no_comment(
    repo: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """A docstring that explains the comment passes, and a real one still fails.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
    """
    quoted = (
        '"""Write `# ast-grep-ignore` with an id.\n\nA bare # ast-grep-ignore."""\n'
    )
    repo.write("house-rules.toml", CEILING_TWO)
    repo.write(SOURCE, quoted + PRINTS)
    passed, _, _ = run_check(capsys)
    repo.write(SOURCE, quoted + "x = '# ast-grep-ignore'  # ast-grep-ignore\n")
    failed, out, _ = run_check(capsys)

    assert (passed, failed) == (0, 1)
    assert out.count("names no rule") == 1
    assert "src/app.py:4: `# ast-grep-ignore` names no rule" in out


def test_github_format_marks_the_lines(
    repo: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """`--format github` writes an error annotation on each failing line.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
    """
    repo.write(SOURCE, PRINTS + "print(3)  # ast-grep-ignore\n")
    repo.write("house-rules.toml", CEILING_TWO.replace("count = 2", "count = 1"))

    code, out, _ = run_check(capsys, "--format", "github")

    assert code == 1
    assert (
        "::error file=src/app.py,line=1,col=1,endLine=1,title=house-rules no-print::"
        "Call the logger, not print." in out
    )
    assert "::error file=src/app.py,line=3,title=house-rules::" in out


def test_json_format_lists_findings_by_file_and_line(
    repo: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """`--format json` carries every counted and suppressed finding.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
    """
    repo.write(SOURCE, PRINTS + "print(3)  # ast-grep-ignore: no-print\n")
    repo.write("house-rules.toml", CEILING_TWO)

    code, out, _ = run_check(capsys, "--format", "json")

    report = json.loads(out)
    assert code == 0
    assert report["ok"] is True
    assert [(f["path"], f["line"]) for f in report["findings"]] == [
        ("src/app.py", 1),
        ("src/app.py", 2),
    ]
    assert [f["line"] for f in report["suppressed"]] == [3]
    assert report["rules"][0]["rule"]["origin"] == "local"


def test_shipped_rules_need_a_ceiling_unless_off(
    repo: FixtureRepo,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """A new shipped rule fails without a ceiling, and passes once turned off.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
        monkeypatch: pytest's patcher.
        tmp_path: pytest's temporary folder.
    """
    shipped = shipped_package(tmp_path / "with-eval", {NO_EVAL: NO_EVAL_RULE})
    monkeypatch.setattr(catalog, "shipped_dir", lambda: shipped)
    repo.write(SOURCE, "eval('1')\n")
    repo.write("house-rules.toml", CEILING_TWO)

    code, out, _ = run_check(capsys)
    assert code == 1
    assert "no-eval is new in house-rules" in out

    repo.write("house-rules.toml", 'off = ["no-eval"]\n' + CEILING_TWO)
    code, out, _ = run_check(capsys)
    assert code == 0, out
    assert "no-eval: - of none (off)" in out


@pytest.mark.parametrize(
    ("settings", "message"),
    [
        ('off = ["nothing"]\n' + SETTINGS, "off names no rule: nothing"),
        (SETTINGS.replace("rules-local", "nowhere"), "not a folder"),
    ],
)
def test_a_bad_rule_setup_is_an_error(
    repo: FixtureRepo,
    capsys: pytest.CaptureFixture[str],
    settings: str,
    message: str,
) -> None:
    """A setting that names a missing rule or folder exits 2 with a message.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
        settings: The settings file.
        message: Part of the expected message.
    """
    repo.write("house-rules.toml", settings)

    code, _, err = run_check(capsys)

    assert code == 2
    assert message in err


def test_a_local_rule_cannot_take_a_shipped_id(
    repo: FixtureRepo,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """A local rule with a shipped rule's id is refused, even when that is off.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
        monkeypatch: pytest's patcher.
        tmp_path: pytest's temporary folder.
    """
    shipped = shipped_package(tmp_path / "with-print", {NO_PRINT: no_print_rule()})
    monkeypatch.setattr(catalog, "shipped_dir", lambda: shipped)
    repo.write("house-rules.toml", 'off = ["no-print"]\n' + SETTINGS)

    code, _, err = run_check(capsys)

    assert code == 2
    assert "has a shipped rule's id" in err


@pytest.mark.parametrize(
    ("name", "text", "message"),
    [
        ("other.yml", no_print_rule(), "name the file no-print.yml"),
        ("two.yml", "id: two\n---\nid: three\n", "keep one rule per file"),
        ("none.yml", "language: python\n", "no top-level `id:`"),
    ],
)
def test_a_local_rule_keeps_the_layout(
    repo: FixtureRepo,
    capsys: pytest.CaptureFixture[str],
    name: str,
    text: str,
    message: str,
) -> None:
    """A local rule file holds one rule and is named for its id.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
        name: The rule file's name.
        text: Its YAML.
        message: Part of the expected message.
    """
    (repo.root / LOCAL_DIR / f"{NO_PRINT}.yml").unlink()
    repo.write(f"{LOCAL_DIR}/{name}", text)

    code, _, err = run_check(capsys)

    assert code == 2
    assert message in err


def test_notes_what_0_1_0_left_without_failing(
    repo: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """A bare `*` left in `.house-rules/` is noted, naming `config`, and passes.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
    """
    repo.write(SOURCE, PRINTS)
    repo.write("house-rules.toml", CEILING_TWO)
    repo.write(".house-rules/.gitignore", "*\n")

    code, out, _ = run_check(capsys)

    assert code == 0
    assert ".house-rules/.gitignore was left by house-rules 0.1.0" in out
    assert "Run `house-rules config` to remove it." in out
