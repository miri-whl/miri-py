"""radon reports one object of files; `analyze-code` averages what reads in it."""

from __future__ import annotations

import json

import pytest

from miri_py.features.analyze.engine.radon import RadonOutput

pytestmark = pytest.mark.unit


def test_every_block_of_every_file_counts() -> None:
    """The numbers keep the report's order, whole or fractional."""
    report = {
        "a.py": [{"complexity": 3, "name": "f"}, {"complexity": 1.5}],
        "b.py": [{"complexity": 7}],
    }

    output = RadonOutput.of(json.dumps(report))

    assert output.complexities() == [3, 1.5, 7]
    assert output.as_written() == report


def test_a_file_radon_could_not_parse_has_no_blocks() -> None:
    """radon puts an error object where the list of blocks goes."""
    report = {"bad.py": {"error": "invalid syntax"}, "b.py": [{"complexity": 7}]}

    output = RadonOutput.of(json.dumps(report))

    assert output.complexities() == [7]
    assert output.as_written() == report


def test_one_block_that_does_not_read_does_not_cost_the_rest() -> None:
    """Only a number is a complexity, and only an object is a block."""
    blocks = [{"complexity": True}, {"complexity": "7"}, {}, None, {"complexity": 2}]

    assert RadonOutput.of(json.dumps({"a.py": blocks})).complexities() == [2]


@pytest.mark.parametrize("stdout", ["", "not json", "[]", "3", "null"])
def test_output_that_is_not_an_object_is_an_empty_report(stdout: str) -> None:
    """radon printed nothing to average, which is not an error.

    Args:
        stdout: What it printed.
    """
    output = RadonOutput.of(stdout)

    assert output.complexities() == []
    assert output.as_written() == {}
