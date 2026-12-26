"""`house-rules check --all`: list every finding that counts.

Without `--all`, the text report lists only the findings of the rules above
their ceilings, so a passing repo shows none of its findings. With it, the
report lists every finding the count is made of, the same set the JSON holds
under `findings`, sorted by file and line.
"""

from __future__ import annotations

import json
from typing import Final

import pytest

from conftest import SETTINGS, SOURCE, FixtureRepo
from house_rules.cli import main

PRINTS: Final[str] = "print(1)\nprint(2)\n"
OTHER: Final[str] = "src/aaa.py"
CEILING_THREE: Final[str] = (
    SETTINGS + "\n[ceilings]\nno-print = { count = 3, revision = 1 }\n"
)
HEADING: Final[str] = "Every finding that counts:"
FAILING_HEADING: Final[str] = "Findings of the rules above their ceilings"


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


def listed(out: str) -> list[str]:
    """The finding lines under the `--all` heading.

    Args:
        out: The text report.

    Returns:
        Each listed finding, as `path:line:column: [rule] message`.
    """
    lines = out.split(HEADING, 1)[1].splitlines()[1:]
    found: list[str] = []
    for line in lines:
        if not line.startswith("  "):
            break
        found.append(line.strip())
    return found


def test_all_lists_the_findings_of_a_passing_check(
    repo: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """A check that passes lists no finding, and with `--all` lists each one.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
    """
    repo.write(SOURCE, PRINTS)
    repo.write(OTHER, "print(0)\n")
    repo.write("house-rules.toml", CEILING_THREE)

    _, plain, _ = run_check(capsys)
    code, out, _ = run_check(capsys, "--all")

    assert "src/app.py:1" not in plain
    assert code == 0
    assert listed(out) == [
        "src/aaa.py:1:1: [no-print] Call the logger, not print.",
        "src/app.py:1:1: [no-print] Call the logger, not print.",
        "src/app.py:2:1: [no-print] Call the logger, not print.",
    ]
    assert out.rstrip().endswith("check passed")


def test_all_lists_what_the_json_counts(
    repo: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """`--all` lists the JSON's `findings`, and none of its `suppressed`.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
    """
    repo.write(SOURCE, PRINTS + "print(3)  # ast-grep-ignore: no-print\n")
    repo.write(OTHER, "print(0)\n")
    repo.write("house-rules.toml", CEILING_THREE)

    _, document, _ = run_check(capsys, "--format", "json")
    _, out, _ = run_check(capsys, "--all")

    counted = json.loads(document)["findings"]
    assert [entry.split(":", 2)[:2] for entry in listed(out)] == sorted(
        [finding["path"], str(finding["line"])] for finding in counted
    )
    assert "src/app.py:3:1" not in "\n".join(listed(out))


def test_all_lists_a_failing_rule_once(
    repo: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """Over the ceiling, `--all` replaces the failing rule's list.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
    """
    repo.write(SOURCE, PRINTS + "print(3)\nprint(4)\n")
    repo.write("house-rules.toml", CEILING_THREE)

    code, out, _ = run_check(capsys, "--all")

    assert code == 1
    assert FAILING_HEADING not in out
    assert len(listed(out)) == 4
    assert out.count("src/app.py:4:1: [no-print]") == 1


def test_all_says_so_when_nothing_counts(
    repo: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """With no finding, `--all` says there is none.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
    """
    repo.write("house-rules.toml", CEILING_THREE)

    code, out, _ = run_check(capsys, "--all")

    assert code == 0
    assert "No finding counts." in out


def test_all_and_base_do_not_mix(
    repo: FixtureRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    """`--all` lists every finding and `--base` only the new ones: pick one.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
    """
    with pytest.raises(SystemExit) as stopped:
        main(["check", "--all", "--base", "HEAD"])

    assert stopped.value.code == 2
    assert "not allowed with argument" in capsys.readouterr().err
