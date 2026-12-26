"""The shipped examples and the user guide, as a reader meets them."""

from __future__ import annotations

import re
import subprocess
import sys
from typing import Final

import pytest

from house_rules import get_docs_dir, list_examples, package_version
from house_rules.catalog import read_manifest, shipped_dir
from house_rules.constants import MANIFEST_FILE

#: The examples turn every shipped rule off and keep one local rule on.
RULES_IN_AN_EXAMPLE: Final[int] = len(read_manifest(shipped_dir() / MANIFEST_FILE)) + 1
#: The lines each example must print, in order: the point it exists to show.
EXPECTED: Final[dict[str, tuple[str, ...]]] = {
    "quickstart": (
        f"house-rules {package_version()}: {RULES_IN_AN_EXAMPLE} rules, 1 on",
        "no-print: 2 of none (no-ceiling)",
        "no-print: 2 of 2 (within-ceiling)",
        "house-rules: check passed",
        "no-print: 3 of 2 (over-ceiling)",
        "house-rules: check failed",
    ),
    "ignore_a_deliberate_site": (
        "under a named comment (# ast-grep-ignore: no-print):",
        "  check passed",
        "under a bare comment (# ast-grep-ignore):",
        "  check failed",
    ),
    "read_a_report_as_json": (
        "ok: True",
        "  no-assert: 1 of 1 (within-ceiling)",
        "broken settings refused: house-rules.toml: unknown key(s) ceiling",
    ),
}
#: A relative Markdown link to another page of the guide.
PAGE_LINK: Final[re.Pattern[str]] = re.compile(r"\]\(([\w-]+\.md)\)")
INDEX: Final[str] = "index.md"


def test_every_example_has_an_expectation() -> None:
    """A new example can't ship without a test of what it prints."""
    assert sorted(list_examples()) == sorted(EXPECTED)


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_an_example_runs_as_the_guide_says(name: str) -> None:
    """`python -m house_rules.examples.<name>` exits 0 and makes its point.

    Args:
        name: The example's module name.
    """
    ran = subprocess.run(
        [sys.executable, "-m", f"house_rules.examples.{name}"],
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )

    assert ran.returncode == 0, ran.stderr
    assert in_order(ran.stdout, EXPECTED[name]), ran.stdout


def in_order(output: str, expected: tuple[str, ...]) -> bool:
    """Whether the output holds each expected line, each after the last.

    Args:
        output: What the example printed.
        expected: The lines, compared without their indent.

    Returns:
        True when every line is found, in order.
    """
    remaining = iter(line.strip() for line in output.splitlines())
    return all(line.strip() in remaining for line in expected)


def test_every_page_link_leads_to_a_page() -> None:
    """No page of the guide links to one that isn't there."""
    docs = get_docs_dir()
    broken = [
        f"{page.name} -> {target}"
        for page in sorted(docs.glob("*.md"))
        for target in PAGE_LINK.findall(page.read_text("utf-8"))
        if not (docs / target).is_file()
    ]

    assert broken == []


def test_the_index_lists_every_page() -> None:
    """A reader who starts at the index can reach every page.

    The README is GitHub's view of the folder, which lists the index itself.
    """
    docs = get_docs_dir()
    listed = set(PAGE_LINK.findall((docs / INDEX).read_text("utf-8")))
    pages = {page.name for page in docs.glob("*.md")} - {INDEX, "README.md"}

    assert pages - listed == set()
