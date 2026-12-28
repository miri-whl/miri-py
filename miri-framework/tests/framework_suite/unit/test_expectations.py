"""The expectation grammar decides on its own value (`{op: wanted}`)."""

from __future__ import annotations

import pytest

from miri_framework.json_types import JsonObject, JsonValue
from miri_framework.operators.expectations import ABSENT, Absent, Expectation

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("written", "actual", "holds"),
    [
        ({"eq": None}, None, True),
        ({"eq": None}, ABSENT, False),
        ({"ne": 1}, ABSENT, True),
        ({"ne": 1}, 1, False),
        ({"in": ["a", None]}, None, True),
        ({"in": ["a"]}, ABSENT, False),
        ({"exists": True}, None, True),
        ({"exists": False}, ABSENT, True),
        ({"matches": "^a"}, "ab", True),
        ({"matches": "5"}, 5, False),
        ({"about": 5}, 5, False),
    ],
)
def test_an_expectation_judges_one_value(
    written: JsonObject, actual: JsonValue | Absent, holds: bool
) -> None:
    """Null is a value a rule may ask for; absence is not.

    Args:
        written: The expectation as a rule writes it.
        actual: The value found.
        holds: Whether it meets the expectation.
    """
    assert Expectation.of(written).holds(actual) is holds


@pytest.mark.parametrize("written", [{}, {"eq": 1, "ne": 2}])
def test_an_expectation_has_one_operator(written: JsonObject) -> None:
    """None or two is refused.

    Args:
        written: The expectation as a rule writes it.
    """
    with pytest.raises(ValueError):
        Expectation.of(written)
