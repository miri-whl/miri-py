"""The rules page is rendered from the rule files, and kept in step with them.

`docs/rules.md` ships in the wheel and in the docs site. `scripts/rule_docs.py`
renders it from `manifest.json`, each rule's YAML and each rule's tests, so a
rule changed without its page fails here, with the command that fixes it.
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Final

import pytest

from rule_docs import (
    MANIFEST,
    PAGE,
    REGENERATE,
    RULES_DIR,
    RuleDocError,
    load_rule_page,
    main,
    render_markdown,
    stale_message,
)

PACKAGE: Final[Path] = Path(__file__).resolve().parent.parent
#: The files the page is rendered from, copied for a test that edits them.
SOURCES: Final[tuple[str, ...]] = (
    "pyproject.toml",
    "sgconfig.yml",
    MANIFEST,
    RULES_DIR,
    "rule-tests",
    PAGE,
)
#: A Markdown heading, whose text is its anchor on the site.
HEADING: Final[re.Pattern[str]] = re.compile(r"^#+ (.+)$", re.MULTILINE)
#: An in-page link, such as `(#raw-json-dict)`.
IN_PAGE_LINK: Final[re.Pattern[str]] = re.compile(r"\]\(#([\w-]+)\)")


def _copy_package(folder: Path) -> Path:
    """Copy the files the page is rendered from.

    Args:
        folder: Where to copy them.

    Returns:
        The copy's package folder.
    """
    for relative in SOURCES:
        source, target = PACKAGE / relative, folder / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.is_dir():
            shutil.copytree(source, target)
        else:
            shutil.copy2(source, target)
    return folder


def _manifest_ids() -> list[str]:
    """The shipped rules' ids, in the manifest's order.

    Returns:
        Each id.
    """
    document = json.loads((PACKAGE / MANIFEST).read_text("utf-8"))
    return [str(entry["id"]) for entry in document["rules"]]


def test_the_rules_page_is_rendered_from_the_rule_files() -> None:
    """The committed page is what the rule files render today."""
    rendered = render_markdown(load_rule_page(PACKAGE))

    assert (PACKAGE / PAGE).read_text("utf-8") == rendered, stale_message()


def test_every_rule_has_a_section_its_table_row_links_to() -> None:
    """Each rule's table link lands on its section, in the manifest's order."""
    page = (PACKAGE / PAGE).read_text("utf-8")
    headings = HEADING.findall(page)

    assert IN_PAGE_LINK.findall(page) == _manifest_ids()
    assert [h for h in headings if h in _manifest_ids()] == _manifest_ids()
    assert "When a rule changes" in headings


def test_each_section_shows_its_tests_and_their_comments() -> None:
    """A rule's flagged and left-alone cases are its tests, under their comments."""
    page = load_rule_page(PACKAGE)
    rule = next(rule for rule in page.rules if rule.id == "any-in-annotation")

    assert rule.flagged[0].code == "def f(x: Any) -> None: ..."
    commented = [case for case in rule.left_alone if case.comment]
    assert commented[0].comment == (
        "typeshed requires `other: object` of __eq__ and __ne__.",
    )
    assert "def __eq__(self, other: object) -> bool: ..." in commented[0].code


def test_a_one_word_edit_makes_the_page_stale_until_it_is_rendered(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`--check` fails after a rule's text changes, and passes once rewritten.

    Args:
        tmp_path: pytest's temporary folder.
        capsys: pytest's output capture.
    """
    package = _copy_package(tmp_path)
    rule = package / RULES_DIR / "nested-if-in-loop.yml"
    rule.write_text(
        rule.read_text("utf-8").replace("guard clauses", "early exits", 1), "utf-8"
    )

    stale = main(["--check"], package=package)
    message = capsys.readouterr().err
    written = main([], package=package)
    current = main(["--check"], package=package)

    assert stale == 1
    assert REGENERATE in message
    assert (written, current) == (0, 0)
    assert "early exits" in (package / PAGE).read_text("utf-8")


def test_a_missing_field_names_its_file(tmp_path: Path) -> None:
    """A rule without a page field stops the render, naming the file and field.

    Args:
        tmp_path: pytest's temporary folder.
    """
    package = _copy_package(tmp_path)
    rule = package / RULES_DIR / "raw-json-dict.yml"
    text = rule.read_text("utf-8")
    rule.write_text(re.sub(r"\n  why-short: .*", "", text), "utf-8")

    with pytest.raises(RuleDocError, match=r"raw-json-dict\.yml: .*`why-short`"):
        load_rule_page(package)
