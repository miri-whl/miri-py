"""The rule pages are rendered from the rule files, and kept in step with them.

`docs/rules.md` (the index) and `docs/rules/<id>.md` and `<id>.svg` (each
rule's page and drawing) ship in the wheel and in the docs site.
`scripts/rule_docs.py` renders them from `manifest.json`, each rule's YAML and
each rule's tests, so a rule changed without its pages fails here, with the
command that fixes it. Each drawing's code is checked against its rule too: the
line it marks as the finding must be flagged, and its fix must not be.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Final

import pytest

from house_rules.scan import ast_grep_binary
from rule_diagram import Tone
from rule_docs import (
    DOCS,
    MANIFEST,
    RULES_DIR,
    RuleDocError,
    load_rule_page,
    main,
    stale_files,
)
from rule_pages import (
    FOLDER_README,
    INDEX,
    REGENERATE,
    image_path,
    page_path,
    render_files,
)

PACKAGE: Final[Path] = Path(__file__).resolve().parent.parent
#: The files the pages are rendered from, copied for a test that edits them.
SOURCES: Final[tuple[str, ...]] = (
    "pyproject.toml",
    "sgconfig.yml",
    MANIFEST,
    RULES_DIR,
    "rule-tests",
    DOCS,
)
#: A Markdown heading.
HEADING: Final[re.Pattern[str]] = re.compile(r"^#+ (.+)$", re.MULTILINE)
#: A relative link or image, such as `(rules/raw-json-dict.md)`.
RELATIVE_LINK: Final[re.Pattern[str]] = re.compile(r"\]\(((?!https?:)[^)#\s]+)\)")
#: The index's link to each rule's page.
RULE_LINK: Final[re.Pattern[str]] = re.compile(r"\]\(rules/([\w-]+)\.md\)")
#: A link from the rule folder's README to a page beside it: ``](record-spill.md)``.
FOLDER_LINK: Final[re.Pattern[str]] = re.compile(r"\]\(([\w-]+)\.md\)")


def _copy_package(folder: Path) -> Path:
    """Copy the files the pages are rendered from.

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


def _findings(rule_id: str, code: str, folder: Path) -> int:
    """How many findings one shipped rule reports in a piece of code.

    Args:
        rule_id: The rule.
        code: The code, written to a file of its own.
        folder: Where to write it.

    Returns:
        The number of findings.
    """
    case = folder / f"{rule_id}.py"
    case.write_text(code + "\n", encoding="utf-8")
    rule = PACKAGE / RULES_DIR / f"{rule_id}.yml"
    ran = subprocess.run(
        [ast_grep_binary(), "scan", "--rule", str(rule), "--json=compact", str(case)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert ran.returncode in (0, 1), ran.stderr
    return len(json.loads(ran.stdout or "[]"))


def test_the_rule_pages_are_rendered_from_the_rule_files() -> None:
    """The committed index, pages and drawings are what the rule files render."""
    rendered = render_files(load_rule_page(PACKAGE))

    assert stale_files(PACKAGE, rendered) == []


def test_the_index_links_every_rule_to_its_page() -> None:
    """Each row links its rule's page, in the manifest's order, and it exists."""
    index = (PACKAGE / DOCS / INDEX).read_text("utf-8")

    assert RULE_LINK.findall(index) == _manifest_ids()
    assert "When a rule changes" in HEADING.findall(index)
    for rule_id in _manifest_ids():
        assert (PACKAGE / DOCS / page_path(rule_id)).is_file()


def test_the_rule_folder_readme_links_every_rule_to_its_page() -> None:
    """GitHub shows docs/rules/README.md, so it lists every rule in manifest order."""
    readme = (PACKAGE / DOCS / FOLDER_README).read_text("utf-8")

    assert FOLDER_LINK.findall(readme) == _manifest_ids()
    assert "(../rules.md)" in readme


@pytest.mark.parametrize("rule_id", _manifest_ids())
def test_each_page_has_its_sections_and_its_drawing(rule_id: str) -> None:
    """A rule's page has its title, its sections and its drawing, and its links land.

    Args:
        rule_id: The rule.
    """
    page_file = PACKAGE / DOCS / page_path(rule_id)
    page = page_file.read_text("utf-8")
    links = RELATIVE_LINK.findall(page)

    assert HEADING.findall(page)[:1] == [rule_id]
    for section in ("Why it's a rule", "What it finds", "How to fix a finding"):
        assert section in HEADING.findall(page)
    assert f"{rule_id}.svg" in links
    assert (PACKAGE / DOCS / image_path(rule_id)).is_file()
    assert [link for link in links if not (page_file.parent / link).exists()] == []


@pytest.mark.parametrize("rule_id", _manifest_ids())
def test_each_drawing_marks_a_real_finding_and_a_real_fix(
    rule_id: str, tmp_path: Path
) -> None:
    """The drawing's amber code is flagged by its rule, and its green code isn't.

    Args:
        rule_id: The rule.
        tmp_path: pytest's temporary folder.
    """
    page = load_rule_page(PACKAGE)
    rule = next(rule for rule in page.rules if rule.id == rule_id)
    (finding,) = rule.diagram.of_tone(Tone.FINDING)
    (fix,) = rule.diagram.of_tone(Tone.FIX)

    assert _findings(rule_id, finding.code, tmp_path) >= 1
    assert _findings(rule_id, fix.code, tmp_path) == 0


def test_each_page_shows_its_tests_and_their_comments() -> None:
    """A rule's flagged and left-alone cases are its tests, under their comments."""
    page = load_rule_page(PACKAGE)
    rule = next(rule for rule in page.rules if rule.id == "any-in-annotation")

    assert rule.flagged[0].code == "def f(x: Any) -> None: ..."
    commented = [case for case in rule.left_alone if case.comment]
    assert commented[0].comment == (
        "typeshed requires `other: object` of __eq__ and __ne__.",
    )
    assert "def __eq__(self, other: object) -> bool: ..." in commented[0].code


def test_a_one_word_edit_makes_a_page_stale_until_it_is_rendered(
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
    assert page_path("nested-if-in-loop") in message
    assert (written, current) == (0, 0)
    page = package / DOCS / page_path("nested-if-in-loop")
    assert "early exits" in page.read_text("utf-8")


def test_a_page_no_rule_renders_is_stale_and_removed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A page left behind by a removed rule fails `--check`, and a render removes it.

    Args:
        tmp_path: pytest's temporary folder.
        capsys: pytest's output capture.
    """
    package = _copy_package(tmp_path)
    orphan = package / DOCS / page_path("retired-rule")
    orphan.write_text("# retired-rule\n", "utf-8")

    stale = main(["--check"], package=package)
    message = capsys.readouterr().err
    written = main([], package=package)

    assert stale == 1
    assert page_path("retired-rule") in message
    assert written == 0
    assert not orphan.exists()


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


def test_a_drawing_without_one_finding_is_refused(tmp_path: Path) -> None:
    """A diagram must mark exactly one node as the finding.

    Args:
        tmp_path: pytest's temporary folder.
    """
    package = _copy_package(tmp_path)
    rule = package / RULES_DIR / "enum-no-str-alias.yml"
    text = rule.read_text("utf-8")
    rule.write_text(text.replace("tone: finding", "tone: plain", 1), "utf-8")

    with pytest.raises(RuleDocError, match=r"exactly one `finding` node"):
        load_rule_page(package)


def test_a_line_too_long_for_its_box_is_refused(tmp_path: Path) -> None:
    """A line of code wider than its box stops the render, naming the line.

    Args:
        tmp_path: pytest's temporary folder.
    """
    package = _copy_package(tmp_path)
    rule = package / RULES_DIR / "enum-no-str-alias.yml"
    text = rule.read_text("utf-8")
    long_call = 'render(docs_path("dosc"))  # ' + "x" * 40
    rule.write_text(text.replace('render(docs_path("dosc"))', long_call), "utf-8")

    with pytest.raises(RuleDocError, match=r"in node typo is \d+ characters"):
        load_rule_page(package)
