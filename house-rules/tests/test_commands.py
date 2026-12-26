"""`house-rules baseline`, `rules` and `config` on a fixture repo."""

from __future__ import annotations

import subprocess
import tomllib
from pathlib import Path

import pytest

from conftest import (
    NO_EVAL,
    NO_EVAL_RULE,
    SETTINGS,
    SOURCE,
    FixtureRepo,
    shipped_package,
)
from house_rules import catalog
from house_rules.cli import main
from house_rules.constants import MANIFEST_FILE
from house_rules.scan import ast_grep_binary


def run(capsys: pytest.CaptureFixture[str], *arguments: str) -> tuple[int, str, str]:
    """Run `house-rules` in the working directory.

    Args:
        capsys: pytest's output capture.
        *arguments: The arguments.

    Returns:
        The exit code, stdout and stderr.
    """
    code = main(list(arguments))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def ceilings(repo: FixtureRepo) -> dict[str, dict[str, int]]:
    """Read the fixture's `[ceilings]` table.

    Args:
        repo: The fixture repo.

    Returns:
        The table.
    """
    table = tomllib.loads(repo.read("house-rules.toml"))
    found: dict[str, dict[str, int]] = table.get("ceilings", {})
    return found


def test_baseline_records_rules_without_a_ceiling(
    repo: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """`baseline` with no ids records today's count, and `check` then passes.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
    """
    repo.write(SOURCE, "print(1)\nprint(2)\nprint(3)\n")

    code, out, _ = run(capsys, "baseline")

    assert code == 0
    assert "no-print = { count = 3, revision = 1 }" in out
    assert ceilings(repo) == {"no-print": {"count": 3, "revision": 1}}
    assert repo.read("house-rules.toml").startswith(SETTINGS)
    assert run(capsys, "check")[0] == 0


def test_baseline_by_id_rewrites_and_keeps_comments(
    repo: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """`baseline <id>` lowers a ceiling in place, keeping its comment.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
    """
    repo.write(
        "house-rules.toml",
        SETTINGS + "\n[ceilings]\nno-print = { count = 9, revision = 1 }  # T3\n",
    )

    code, _, _ = run(capsys, "baseline", "no-print")

    assert code == 0
    assert "no-print = { count = 0, revision = 1 }  # T3" in repo.read(
        "house-rules.toml"
    )


def test_baseline_with_nothing_to_do(
    repo: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """`baseline` says so when every rule has a ceiling, and changes nothing.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
    """
    text = SETTINGS + "\n[ceilings]\nno-print = { count = 4, revision = 1 }\n"
    repo.write("house-rules.toml", text)

    code, out, _ = run(capsys, "baseline")

    assert code == 0
    assert "every rule that is on has a ceiling" in out
    assert repo.read("house-rules.toml") == text


def test_baseline_refuses_an_unknown_id(
    repo: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """`baseline` with an id no rule has exits 2 and writes nothing.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
    """
    code, _, err = run(capsys, "baseline", "no-such-rule")

    assert code == 2
    assert "no rule that is on has the id no-such-rule" in err
    assert repo.read("house-rules.toml") == SETTINGS


def test_rules_lists_the_shipped_rules_in_a_bare_repo(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """With no settings, `rules` lists every shipped rule, on, with no ceiling.

    It reads the real package's rules folder and manifest, so it also shows
    that each shipped rule loads and scans.

    Args:
        tmp_path: pytest's temporary folder.
        capsys: pytest's output capture.
        monkeypatch: pytest's patcher.
    """
    shipped = catalog.read_manifest(catalog.shipped_dir() / MANIFEST_FILE)
    monkeypatch.chdir(tmp_path)

    code, out, _ = run(capsys, "rules")

    assert code == 0
    table, footer = out.strip().split("\n\n")
    rows = {line.split()[0]: line.split() for line in table.splitlines()[1:]}
    assert sorted(rows) == sorted(rule.id for rule in shipped)
    assert footer.endswith("house-rules rules <id>")
    assert all(row[1:5] == ["shipped", "on", "none", "0"] for row in rows.values())


def test_rules_says_so_when_there_are_none(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """With no shipped and no local rule, `rules` says there are none.

    Args:
        tmp_path: pytest's temporary folder.
        capsys: pytest's output capture.
        monkeypatch: pytest's patcher.
    """
    shipped = shipped_package(tmp_path / "shipped", {})
    monkeypatch.setattr(catalog, "shipped_dir", lambda: shipped)
    (tmp_path / "repo").mkdir()
    monkeypatch.chdir(tmp_path / "repo")

    code, out, _ = run(capsys, "rules")

    assert code == 0
    assert out.strip().endswith(": no rules")


def test_rules_lists_each_rule(
    repo: FixtureRepo,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """`rules` gives each rule's origin, state, ceiling, count and revision.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
        monkeypatch: pytest's patcher.
        tmp_path: pytest's temporary folder.
    """
    shipped = shipped_package(tmp_path / "with-eval", {NO_EVAL: NO_EVAL_RULE})
    monkeypatch.setattr(catalog, "shipped_dir", lambda: shipped)
    repo.write(SOURCE, "print(1)\n")
    repo.write(
        "house-rules.toml",
        'off = ["no-eval"]\n'
        + SETTINGS
        + "\n[ceilings]\nno-print = { count = 4, revision = 1 }\n",
    )

    code, out, _ = run(capsys, "rules")

    table = out.strip().split("\n\n")[0]
    lines = [line.split() for line in table.splitlines()]
    assert code == 0
    assert lines == [
        ["RULE", "ORIGIN", "STATE", "CEILING", "COUNT", "REVISION"],
        ["no-eval", "shipped", "off", "none", "-", "1"],
        ["no-print", "local", "on", "4", "1", "1"],
    ]


def test_rules_with_an_id_prints_the_shipped_page(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """`rules ID` prints the wheel's page for a shipped rule, outside any repo.

    It reads the real package's guide, so it also shows the page ships where
    the command looks. The generated comment is left out.

    Args:
        tmp_path: pytest's temporary folder.
        capsys: pytest's output capture.
        monkeypatch: pytest's patcher.
    """
    monkeypatch.chdir(tmp_path)

    code, out, _ = run(capsys, "rules", "enum-no-str-alias")

    assert code == 0
    assert out.startswith("# enum-no-str-alias\n")
    assert "## Why it's a rule" in out
    assert "## How to fix a finding" in out
    assert "<!--" not in out
    assert "\n\n\n" not in out
    assert "This page: " in out
    assert out.strip().endswith("enum-no-str-alias.svg")


def test_rules_with_a_local_id_prints_its_rule_file(
    repo: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """A local rule has no page, so `rules ID` prints its own YAML file.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
    """
    code, out, _ = run(capsys, "rules", "no-print")

    assert code == 0
    assert "no-print has no page in the guide" in out
    assert "id: no-print" in out


def test_rules_with_an_unknown_id_says_so(
    repo: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """An id no rule has is an error that names the listing command.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
    """
    code, _, err = run(capsys, "rules", "no-such-rule")

    assert code == 2
    assert "no rule has the id no-such-rule" in err
    assert "`house-rules rules` lists them" in err


def test_rules_doesnt_take_the_folder_readme_for_a_rule(
    repo: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """`docs/rules/README.md` ships beside the pages, and README is no rule's id.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
    """
    code, out, err = run(capsys, "rules", "README")

    assert code == 2
    assert out == ""
    assert "no rule has the id README" in err


@pytest.mark.parametrize("rule_id", ["../no-print", "rules/x", ".hidden", "a b"])
def test_rules_refuses_an_id_that_names_a_path(
    repo: FixtureRepo, capsys: pytest.CaptureFixture[str], rule_id: str
) -> None:
    """An id with a path in it is refused before any file is read.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
        rule_id: The id.
    """
    code, out, err = run(capsys, "rules", rule_id)

    assert code == 2
    assert out == ""
    assert "isn't a rule id" in err


def test_config_writes_a_merged_sgconfig(
    repo: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """`config` writes a config ast-grep can scan with, in a self-ignoring folder.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
    """
    repo.write(SOURCE, "print(1)\n")

    code, out, _ = run(capsys, "config")

    written = repo.root / ".house-rules" / "build" / "sgconfig.yml"
    assert code == 0
    assert str(written) in out
    ignore = repo.read(".house-rules/build/.gitignore")
    assert ignore.startswith("# Written by house-rules config")
    assert ignore.endswith("\n*\n")
    assert not (repo.root / ".house-rules" / ".gitignore").exists()
    assert str((repo.root / "rules-local").resolve()) in written.read_text(
        encoding="utf-8"
    )
    scanned = subprocess.run(
        [ast_grep_binary(), "scan", "-c", str(written), "--json=compact", "src"],
        cwd=repo.root,
        capture_output=True,
        text=True,
        check=False,
    )
    assert '"ruleId":"no-print"' in scanned.stdout


def test_config_removes_what_0_1_0_left_and_nothing_else(
    repo: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """`config` removes 0.1.0's bare `*` and merged config, by their exact text.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
    """
    repo.write(".house-rules/.gitignore", "*\n")
    repo.write(
        ".house-rules/sgconfig.yml",
        "# Written by `house-rules config`; run it again instead of editing.\n"
        "ruleDirs: []\n",
    )

    code, out, _ = run(capsys, "config")

    assert code == 0
    assert not (repo.root / ".house-rules" / ".gitignore").exists()
    assert not (repo.root / ".house-rules" / "sgconfig.yml").exists()
    assert out.count("left by house-rules 0.1.0") == 2


def test_config_keeps_files_a_person_wrote(
    repo: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """A `.gitignore` or `sgconfig.yml` with other text in `.house-rules/` stays.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
    """
    repo.write(".house-rules/.gitignore", "*\n!rules/\n")
    repo.write(".house-rules/sgconfig.yml", "ruleDirs:\n  - rules\n")

    code, out, _ = run(capsys, "config")

    assert code == 0
    assert repo.read(".house-rules/.gitignore") == "*\n!rules/\n"
    assert repo.read(".house-rules/sgconfig.yml") == "ruleDirs:\n  - rules\n"
    assert "left by house-rules 0.1.0" not in out
