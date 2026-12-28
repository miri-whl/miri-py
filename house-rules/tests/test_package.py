"""The package's own layout: the shipped rules, their manifest and their tests."""

from __future__ import annotations

import json
import re
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Final

import pytest

from conftest import no_print_rule
from layout import rule_problems

PACKAGE: Final[Path] = Path(__file__).resolve().parent.parent
RULES: Final[Path] = PACKAGE / "src" / "house_rules" / "rules"
MANIFEST: Final[Path] = PACKAGE / "src" / "house_rules" / "manifest.json"
RULE_TESTS: Final[Path] = PACKAGE / "rule-tests"
README: Final[Path] = PACKAGE / "README.md"
DOCS: Final[Path] = PACKAGE / "src" / "house_rules" / "docs"
#: A relative link in the README, such as `(src/house_rules/docs/index.md)`.
README_LINK: Final[re.Pattern[str]] = re.compile(r"\]\(((?!https?:)[^)#\s]+)\)")
#: What the wheel's own text must not name: other repos' names, and any remote
#: but the package's home.
README_UNSAID: Final[tuple[str, ...]] = (
    "arghos",
    "wayfinder",
    "patitur",
    "github.com/",
)
#: The package's own home, public since December 25, 2026: the one remote the
#: text may give.
HOME_REMOTE: Final[str] = "github.com/miri-whl/miri-py"
RULE_TEST: Final[str] = "id: no-print\nvalid: ['log(1)']\ninvalid: ['print(1)']\n"
ENTRY: Final[dict[str, object]] = {
    "id": "no-print",
    "revision": 1,
    "severity": "error",
    "replaces": "a test",
}


def unsaid_text(text: str) -> str:
    """The text to search for unsaid words: lowercased, the home remote taken out.

    Args:
        text: A README, guide page or summary.

    Returns:
        The text in lower case without the package's home remote, so a link
        to any other repository still shows up as `github.com/`.
    """
    return text.lower().replace(HOME_REMOTE, "")


def test_the_shipped_rules_keep_the_layout() -> None:
    """Every shipped rule is alone in its file, listed and tested."""
    assert rule_problems(RULES, MANIFEST, RULE_TESTS) == []


def test_the_readme_is_the_long_description_and_its_links_lead_somewhere() -> None:
    """pyproject ships the README, whose links reach files in the package."""
    project = tomllib.loads((PACKAGE / "pyproject.toml").read_text("utf-8"))
    text = README.read_text("utf-8")
    links = README_LINK.findall(text)

    assert project["project"]["readme"] == README.name
    assert links
    assert [link for link in links if not (PACKAGE / link).exists()] == []
    assert [word for word in README_UNSAID if word in unsaid_text(text)] == []


def test_the_wheel_text_names_no_other_repo() -> None:
    """The summary and every guide page stay as neutral as the README."""
    project = tomllib.loads((PACKAGE / "pyproject.toml").read_text("utf-8"))
    texts = {"description": project["project"]["description"]}
    guide = sorted([*DOCS.rglob("*.md"), *DOCS.rglob("*.svg")])
    texts |= {str(page.relative_to(DOCS)): page.read_text("utf-8") for page in guide}

    named = [
        (where, word)
        for where, text in texts.items()
        for word in README_UNSAID
        if word in unsaid_text(text)
    ]

    assert len(texts) > 1
    assert named == []


def test_the_guide_readme_links_every_page() -> None:
    """GitHub shows docs/README.md, so it links each guide page, and each link lands."""
    readme = DOCS / "README.md"
    links = README_LINK.findall(readme.read_text("utf-8"))
    # `rules/` has a README of its own, which its generator writes.
    guide = [page for page in DOCS.rglob("*.md") if page.parent.name != "rules"]
    pages = sorted(
        page.relative_to(DOCS).as_posix() for page in guide if page != readme
    )

    assert [page for page in pages if page not in links] == []
    assert [link for link in links if not (DOCS / link).exists()] == []


def test_the_shipped_configs_name_folders_that_exist() -> None:
    """Both sgconfig files name the folders the package holds."""
    shipped = (PACKAGE / "src" / "house_rules" / "sgconfig.yml").read_text("utf-8")
    development = (PACKAGE / "sgconfig.yml").read_text("utf-8")

    assert "  - rules\n" in shipped
    assert RULES.is_dir()
    assert "  - src/house_rules/rules\n" in development
    assert "testDir: rule-tests" in development
    assert RULE_TESTS.is_dir()


def _good(folder: Path) -> tuple[Path, Path, Path]:
    """Lay out one rule that keeps every rule of the layout.

    Args:
        folder: Where to lay it out.

    Returns:
        The rules folder, the manifest and the rule tests folder.
    """
    rules, tests = folder / "rules", folder / "rule-tests"
    rules.mkdir()
    tests.mkdir()
    (rules / "no-print.yml").write_text(no_print_rule(), encoding="utf-8")
    (tests / "no-print-test.yml").write_text(RULE_TEST, encoding="utf-8")
    manifest = folder / "manifest.json"
    manifest.write_text(json.dumps({"rules": [ENTRY]}), encoding="utf-8")
    return rules, manifest, tests


def _two_rules(rules: Path, manifest: Path, tests: Path) -> None:
    """Put a second rule in the same file.

    Args:
        rules: The rules folder.
        manifest: The manifest.
        tests: The rule tests folder.
    """
    path = rules / "no-print.yml"
    path.write_text(
        path.read_text("utf-8") + "---\n" + no_print_rule(), encoding="utf-8"
    )


def _renamed(rules: Path, manifest: Path, tests: Path) -> None:
    """Name the file for another id.

    Args:
        rules: The rules folder.
        manifest: The manifest.
        tests: The rule tests folder.
    """
    (rules / "no-print.yml").rename(rules / "no-prints.yml")


def _unlisted(rules: Path, manifest: Path, tests: Path) -> None:
    """Leave the rule out of the manifest.

    Args:
        rules: The rules folder.
        manifest: The manifest.
        tests: The rule tests folder.
    """
    manifest.write_text(json.dumps({"rules": []}), encoding="utf-8")


def _listed_twice(rules: Path, manifest: Path, tests: Path) -> None:
    """List a rule the folder doesn't hold.

    Args:
        rules: The rules folder.
        manifest: The manifest.
        tests: The rule tests folder.
    """
    extra = {**ENTRY, "id": "gone"}
    manifest.write_text(json.dumps({"rules": [ENTRY, extra]}), encoding="utf-8")


def _revision_differs(rules: Path, manifest: Path, tests: Path) -> None:
    """Raise the rule's revision without the manifest.

    Args:
        rules: The rules folder.
        manifest: The manifest.
        tests: The rule tests folder.
    """
    (rules / "no-print.yml").write_text(no_print_rule(revision=2), encoding="utf-8")


def _severity_differs(rules: Path, manifest: Path, tests: Path) -> None:
    """Lower the rule's severity without the manifest.

    Args:
        rules: The rules folder.
        manifest: The manifest.
        tests: The rule tests folder.
    """
    path = rules / "no-print.yml"
    path.write_text(
        path.read_text("utf-8").replace("severity: error", "severity: warning"),
        encoding="utf-8",
    )


def _untested(rules: Path, manifest: Path, tests: Path) -> None:
    """Delete the rule's test file.

    Args:
        rules: The rules folder.
        manifest: The manifest.
        tests: The rule tests folder.
    """
    (tests / "no-print-test.yml").unlink()


def _stray_test(rules: Path, manifest: Path, tests: Path) -> None:
    """Add a test file for a rule that doesn't exist.

    Args:
        rules: The rules folder.
        manifest: The manifest.
        tests: The rule tests folder.
    """
    (tests / "gone-test.yml").write_text(RULE_TEST, encoding="utf-8")


Breakage = Callable[[Path, Path, Path], None]


@pytest.mark.parametrize(
    ("break_it", "problem"),
    [
        (_two_rules, "holds 2 rules, not 1"),
        (_renamed, "its id is no-print"),
        (_unlisted, "no-print: not in the manifest"),
        (_listed_twice, "gone: in the manifest, with no rule file"),
        (_revision_differs, "the manifest's revision differs"),
        (_severity_differs, "the manifest's severity differs"),
        (_untested, "no-print: no no-print-test.yml"),
        (_stray_test, "gone-test.yml: tests no rule"),
    ],
)
def test_the_layout_checks_fail_on_a_bad_fixture(
    tmp_path: Path, break_it: Breakage, problem: str
) -> None:
    """Each check passes a good fixture and catches its own breakage.

    Args:
        tmp_path: pytest's temporary folder.
        break_it: Breaks one rule of the layout.
        problem: Part of the message the check must give.
    """
    rules, manifest, tests = _good(tmp_path)
    assert rule_problems(rules, manifest, tests) == []

    break_it(rules, manifest, tests)

    problems = rule_problems(rules, manifest, tests)
    assert any(problem in found for found in problems), problems
