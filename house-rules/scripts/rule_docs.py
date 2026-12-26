"""Render the user guide's rule pages from the rule files and their tests.

The rules index, `docs/rules.md`, and each rule's page and drawing,
`docs/rules/<id>.md` and `docs/rules/<id>.svg`, are generated, so the guide
and the rules it describes can't drift apart. For each rule, in
`manifest.json`'s order, it reads:

- `manifest.json`: the id, severity and revision the runner reads;
- `rules/<id>.yml`: `message`, `note` (how to fix a finding), and the
  `metadata` fields `finds` and `why-short` (the index's table), `details`
  (what the rule flags), `why` (the bug it stops) and `diagram` (the call
  path that bug travels);
- the rule's tests, in the folder `sgconfig.yml`'s `testConfigs` names: each
  `invalid` case is an example of what the rule flags, and each `valid` case
  one it leaves alone, under the comment written above it.

`load_rule_page` builds the content, a `RulePage`; `rule_pages.render_files`
writes it as Markdown and SVG; `rule_diagram` draws the call paths.

It runs in the package's development environment, which has PyYAML; the
wheel's runner needs no YAML library and doesn't import this module. From
the package folder:

    python scripts/rule_docs.py           # write the rule pages
    python scripts/rule_docs.py --check   # exit 1 when one is stale
"""

from __future__ import annotations

import argparse
import json
import sys
import tomllib
from collections.abc import Sequence
from pathlib import Path
from typing import Final, TypeAlias

import yaml
from yaml.nodes import MappingNode, Node, ScalarNode, SequenceNode

from rule_diagram import (
    Diagram,
    DiagramCall,
    DiagramError,
    DiagramNode,
    Tone,
    check_diagram,
)
from rule_pages import (
    IMAGE_SUFFIX,
    PAGE_SUFFIX,
    REGENERATE,
    RULE_FOLDER,
    Example,
    RuleDoc,
    RulePage,
    render_files,
)

#: A parsed YAML or JSON document. Both arrive untyped from their parsers,
#: and each value is narrowed where it is read.
YamlValue: TypeAlias = (
    "str | int | float | bool | None | list[YamlValue] | dict[str, YamlValue]"
)

PACKAGE: Final[Path] = Path(__file__).resolve().parent.parent
DOCS: Final[str] = "src/house_rules/docs"
MANIFEST: Final[str] = "src/house_rules/manifest.json"
RULES_DIR: Final[str] = "src/house_rules/rules"
SGCONFIG: Final[str] = "sgconfig.yml"
PYPROJECT: Final[str] = "pyproject.toml"
RULE_SUFFIX: Final[str] = ".yml"
TEST_SUFFIX: Final[str] = "-test.yml"
ENCODING: Final[str] = "utf-8"
#: The test-file keys, in the order the page shows them.
FLAGGED_KEY: Final[str] = "invalid"
LEFT_ALONE_KEY: Final[str] = "valid"
COMMENT: Final[str] = "#"
EXIT_OK: Final[int] = 0
EXIT_STALE: Final[int] = 1


class RuleDocError(Exception):
    """A file the page is rendered from is missing a field, or has one of the
    wrong type."""


def load_rule_page(package: Path = PACKAGE) -> RulePage:
    """Read the page's content from the package's files.

    Args:
        package: The package folder, which holds `pyproject.toml`.

    Returns:
        The page's content.

    Raises:
        RuleDocError: A file lacks a field the page needs.
    """
    project = tomllib.loads((package / PYPROJECT).read_text(ENCODING))
    version = _text(project.get("project", {}), "version", PYPROJECT)
    manifest: YamlValue = json.loads((package / MANIFEST).read_text(ENCODING))
    entries = _items(_mapping(manifest, MANIFEST).get("rules"), MANIFEST)
    tests = _tests_dir(package)
    rules = tuple(
        _rule_doc(package, tests, _mapping(entry, MANIFEST)) for entry in entries
    )
    return RulePage(version=version, rules=rules)


def _tests_dir(package: Path) -> Path:
    """The folder that holds the rule tests, as `sgconfig.yml` names it.

    Args:
        package: The package folder.

    Returns:
        The first `testConfigs` entry's `testDir`.

    Raises:
        RuleDocError: `sgconfig.yml` names no test folder.
    """
    config: YamlValue = yaml.safe_load((package / SGCONFIG).read_text(ENCODING))
    configs = _items(_mapping(config, SGCONFIG).get("testConfigs"), SGCONFIG)
    if not configs:
        raise RuleDocError(f"{SGCONFIG}: testConfigs names no test folder")
    return package / _text(_mapping(configs[0], SGCONFIG), "testDir", SGCONFIG)


def _rule_doc(package: Path, tests: Path, entry: dict[str, YamlValue]) -> RuleDoc:
    """Gather one rule's section.

    Args:
        package: The package folder.
        tests: The rule tests folder.
        entry: The rule's manifest entry.

    Returns:
        The rule's content.

    Raises:
        RuleDocError: The rule file or its manifest entry lacks a field.
    """
    rule_id = _text(entry, "id", MANIFEST)
    where = f"{RULES_DIR}/{rule_id}{RULE_SUFFIX}"
    rule = _mapping(yaml.safe_load((package / where).read_text(ENCODING)), where)
    metadata = _mapping(rule.get("metadata"), f"{where}: metadata")
    revision = entry.get("revision")
    if not isinstance(revision, int):
        raise RuleDocError(f"{MANIFEST}: {rule_id} needs an int revision")
    flagged, left_alone = _examples(tests / f"{rule_id}{TEST_SUFFIX}")
    return RuleDoc(
        id=rule_id,
        severity=_text(entry, "severity", MANIFEST),
        revision=revision,
        message=_text(rule, "message", where),
        finds=_text(metadata, "finds", where),
        why_short=_text(metadata, "why-short", where),
        details=_text(metadata, "details", where).strip(),
        why=_text(metadata, "why", where).strip(),
        fix=_text(rule, "note", where).strip(),
        flagged=flagged,
        left_alone=left_alone,
        diagram=_diagram(metadata.get("diagram"), where),
    )


def _diagram(value: YamlValue, where: str) -> Diagram:
    """Read a rule's call path from its `metadata.diagram`.

    Args:
        value: The `diagram` field.
        where: The rule file, for the error message.

    Returns:
        The diagram, checked by `check_diagram`.

    Raises:
        RuleDocError: The field is missing, has a field of the wrong type, or
            describes a diagram that can't be drawn.
    """
    spec = _mapping(value, f"{where}: metadata.diagram")
    nodes_field = f"{where}: metadata.diagram.nodes"
    nodes: list[DiagramNode] = []
    for key, item in _mapping(spec.get("nodes"), nodes_field).items():
        node = _mapping(item, f"{nodes_field}.{key}")
        row = node.get("row")
        if not isinstance(row, int):
            raise RuleDocError(f"{nodes_field}.{key}: needs an int `row`")
        tone = node.get("tone", Tone.PLAIN.value)
        if not isinstance(tone, str) or tone not in {t.value for t in Tone}:
            raise RuleDocError(f"{nodes_field}.{key}: unknown tone {tone!r}")
        nodes.append(
            DiagramNode(
                key=key,
                row=row,
                code=_text(node, "code", where).rstrip("\n"),
                note=_text(node, "note", where).strip(),
                tone=Tone(tone),
            )
        )
    calls_field = f"{where}: metadata.diagram.calls"
    calls = tuple(
        DiagramCall(
            source=_text(call, "from", calls_field),
            target=_text(call, "to", calls_field),
            passes=str(call.get("passes", "")),
        )
        for call in (
            _mapping(item, calls_field)
            for item in _items(spec.get("calls"), calls_field)
        )
    )
    diagram = Diagram(nodes=tuple(nodes), calls=calls)
    try:
        check_diagram(diagram, where)
    except DiagramError as error:
        raise RuleDocError(str(error)) from error
    return diagram


def _examples(path: Path) -> tuple[tuple[Example, ...], tuple[Example, ...]]:
    """Read a rule's test cases with the comments written above them.

    The cases are read from YAML's node tree, which keeps each case's line,
    so the comment lines just above a case can be found in the text.

    Args:
        path: The rule's test file.

    Returns:
        The `invalid` cases, then the `valid` ones.

    Raises:
        RuleDocError: The file isn't a mapping of case lists.
    """
    text = path.read_text(ENCODING)
    lines = text.splitlines()
    root = yaml.compose(text)
    if not isinstance(root, MappingNode):
        raise RuleDocError(f"{path.name}: not a mapping")
    pairs: list[tuple[Node, Node]] = root.value
    cases: dict[str, tuple[Example, ...]] = {}
    for key, value in pairs:
        if not isinstance(key, ScalarNode) or not isinstance(value, SequenceNode):
            continue
        items: list[Node] = value.value
        cases[str(key.value)] = tuple(_example(path, lines, item) for item in items)
    return cases.get(FLAGGED_KEY, ()), cases.get(LEFT_ALONE_KEY, ())


def _example(path: Path, lines: Sequence[str], item: Node) -> Example:
    """One test case and the comment above it.

    Args:
        path: The test file, for the error message.
        lines: The test file's lines.
        item: The case's node.

    Returns:
        The case.

    Raises:
        RuleDocError: The case isn't a string.
    """
    if not isinstance(item, ScalarNode):
        raise RuleDocError(f"{path.name}: each case must be a string")
    comment: list[str] = []
    index = item.start_mark.line - 1
    while index >= 0 and lines[index].strip().startswith(COMMENT):
        comment.insert(0, lines[index].strip().removeprefix(COMMENT).strip())
        index -= 1
    return Example(code=str(item.value), comment=tuple(comment))


def _mapping(value: YamlValue, where: str) -> dict[str, YamlValue]:
    """Narrow a parsed value to a mapping.

    Args:
        value: The value.
        where: The file and field, for the error message.

    Returns:
        The mapping.

    Raises:
        RuleDocError: The value isn't a mapping.
    """
    if not isinstance(value, dict):
        raise RuleDocError(f"{where}: expected a mapping")
    return value


def _items(value: YamlValue, where: str) -> list[YamlValue]:
    """Narrow a parsed value to a list.

    Args:
        value: The value.
        where: The file and field, for the error message.

    Returns:
        The list.

    Raises:
        RuleDocError: The value isn't a list.
    """
    if not isinstance(value, list):
        raise RuleDocError(f"{where}: expected a list")
    return value


def _text(mapping: dict[str, YamlValue], key: str, where: str) -> str:
    """Read a string field.

    Args:
        mapping: The mapping that holds it.
        key: The field.
        where: The file, for the error message.

    Returns:
        The field's text.

    Raises:
        RuleDocError: The field is missing or isn't a string.
    """
    value = mapping.get(key)
    if not isinstance(value, str) or not value.strip():
        raise RuleDocError(f"{where}: needs a text field `{key}`")
    return value


def stale_message(paths: Sequence[str] = ()) -> str:
    """Say which generated files are stale, and how to bring them up to date.

    Args:
        paths: The stale files, under `docs/`.

    Returns:
        The message.
    """
    which = ", ".join(f"{DOCS}/{path}" for path in paths) or "the rule pages"
    return (
        f"{which} differ from what the rule files render; "
        f"run `{REGENERATE}` in the package folder and commit the result."
    )


def stale_files(package: Path, rendered: dict[str, str]) -> list[str]:
    """The generated files that differ from a fresh render, or shouldn't exist.

    Args:
        package: The package folder.
        rendered: Every generated file, by its path under `docs/`.

    Returns:
        Each stale path under `docs/`, sorted: a file that is missing or
        differs, and a page or drawing in `docs/rules/` no rule renders.
    """
    docs = package / DOCS
    stale = {
        path
        for path, text in rendered.items()
        if not (docs / path).is_file() or (docs / path).read_text(ENCODING) != text
    }
    stale |= {path for path in _generated_on_disk(docs) if path not in rendered}
    return sorted(stale)


def _generated_on_disk(docs: Path) -> list[str]:
    """The pages and drawings now in `docs/rules/`.

    Args:
        docs: The guide's folder.

    Returns:
        Each one's path under `docs/`.
    """
    folder = docs / RULE_FOLDER
    if not folder.is_dir():
        return []
    return [
        f"{RULE_FOLDER}/{file.name}"
        for file in sorted(folder.iterdir())
        if file.suffix in {PAGE_SUFFIX, IMAGE_SUFFIX}
    ]


def main(argv: Sequence[str] | None = None, package: Path = PACKAGE) -> int:
    """Write the rule pages, or with `--check` say whether they are current.

    Writing also removes a page or drawing in `docs/rules/` that no rule
    renders any more.

    Args:
        argv: The arguments; the process's own when None.
        package: The package folder.

    Returns:
        0 when the pages were written or are current, 1 when `--check` found
        one stale.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--check",
        action="store_true",
        help="write nothing; exit 1 when a page differs from what it renders",
    )
    arguments = parser.parse_args(argv)
    rendered = render_files(load_rule_page(package))
    stale = stale_files(package, rendered)
    if arguments.check:
        if not stale:
            return EXIT_OK
        print(stale_message(stale), file=sys.stderr)
        return EXIT_STALE
    docs = package / DOCS
    (docs / RULE_FOLDER).mkdir(exist_ok=True)
    for path in stale:
        target = docs / path
        if path in rendered:
            target.write_text(rendered[path], encoding=ENCODING)
            print(f"wrote {DOCS}/{path}")
            continue
        target.unlink()
        print(f"removed {DOCS}/{path}")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
