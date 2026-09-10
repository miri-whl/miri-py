"""The generator and the AST parser must emit exactly what they emit today.

`core/generator.py` (1167 lines) and `parsers/ast_parser.py` (876) are
both over the file-size cap and both about to be split. Line coverage on
them is 85%, which says the lines run — not that the bytes are the same.

That distinction is not theoretical here. Splitting `linter/main.py`
surfaced three defects that had been latent for releases, every one of
which the full suite was green across. And the `wheel_structure.py`
split, which was covered by a golden, caught three unintended changes
the suite also missed: a lifted body referencing a closed file handle, a
dropped assignment, and a reworded severity message.

So: record every byte first, require zero diff after. What these two
produce is metadata nobody reads by hand, which is precisely why a
silent change to it would survive.

Regenerate deliberately and only when a change is intended:
    poetry run python scripts/record_generation_golden.py
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from scripts.record_generation_golden import (
    record_docstrings,
    record_generator,
    record_parser,
)

GOLDEN = Path(__file__).resolve().parents[1] / "fixtures" / "generation_corpus"


def _golden(name: str) -> dict[str, Any]:
    """One recorded golden.

    Args:
        name: Filename under the corpus directory.

    Returns:
        Its parsed content.
    """
    return json.loads((GOLDEN / name).read_text())


def _first_difference(expected: Any, actual: Any, trail: str = "") -> str:
    """Where two recorded structures first disagree.

    A raw dict-vs-dict assertion on a document this size prints
    thousands of lines and buries the one field that moved.

    Args:
        expected: The recorded value.
        actual: The value produced now.
        trail: Dotted path walked so far.

    Returns:
        A description of the first difference, or "" when equal.
    """
    if isinstance(expected, dict) and isinstance(actual, dict):
        for key in sorted(set(expected) | set(actual)):
            if key not in expected:
                return f"{trail}.{key}: added (not in golden)"
            if key not in actual:
                return f"{trail}.{key}: gone (was in golden)"
            found = _first_difference(expected[key], actual[key], f"{trail}.{key}")
            if found:
                return found
        return ""
    if isinstance(expected, list) and isinstance(actual, list):
        if len(expected) != len(actual):
            return f"{trail}: {len(expected)} entries in golden, {len(actual)} now"
        for index, (want, got) in enumerate(zip(expected, actual, strict=True)):
            found = _first_difference(want, got, f"{trail}[{index}]")
            if found:
                return found
        return ""
    if expected != actual:
        return f"{trail}: golden {expected!r}, now {actual!r}"
    return ""


@pytest.mark.unit
def test_the_golden_is_not_empty() -> None:
    """An empty golden would make every test below vacuously pass."""
    assert _golden("ast_parser_golden.json"), "parser golden is empty"
    assert _golden("generator_golden.json"), "generator golden is empty"


@pytest.mark.unit
def test_the_ast_parser_analyses_every_file_the_same_way() -> None:
    """Every recorded analysis must come back byte-identical."""
    expected = _golden("ast_parser_golden.json")
    actual = record_parser()

    assert set(expected) == set(actual), "the corpus itself changed"
    difference = _first_difference(expected, actual)
    assert not difference, f"ast_parser output changed at {difference}"


@pytest.mark.unit
def test_the_generator_writes_the_same_documents() -> None:
    """Every generated document must come back byte-identical."""
    expected = _golden("generator_golden.json")
    actual = record_generator()

    assert set(expected) == set(actual), (
        f"different documents produced: golden {sorted(expected)}, "
        f"now {sorted(actual)}"
    )
    difference = _first_difference(expected, actual)
    assert not difference, f"generator output changed at {difference}"


@pytest.mark.unit
def test_the_docstring_parser_reads_every_format_the_same_way() -> None:
    """Every recorded parse must come back byte-identical.

    The parser returns `dict[str, Any]` for a structure with fourteen
    keys, three of them lists of dicts that already have model classes
    (`ParameterInfo`, `ReturnInfo`, `ExceptionInfo`) which it flattens
    with `to_dict()` on the way out. Typing that is a change to what it
    emits, so the shape is pinned first.
    """
    expected = _golden("docstring_golden.json")
    actual = record_docstrings()

    assert set(expected) == set(actual), "the docstring corpus itself changed"
    difference = _first_difference(expected, actual)
    assert not difference, f"docstring parsing changed at {difference}"
