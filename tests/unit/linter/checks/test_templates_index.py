"""What MIRI-PY-038 and MIRI-PY-009 make of an index of the wrong shape.

Both read a list somebody else wrote: the templates a wheel says it ships,
and the versions a package index says it holds. A value of the wrong type
in either must neither end the run nor pass for an empty list.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Final

import pytest
from pydantic import JsonValue

from miri_py.features.score.engine import CheckOutcome
from miri_py.features.score.engine.context import WheelContext
from miri_py.features.score.engine.implementations._shared import SimpleIndexResponse
from miri_py.features.score.engine.implementations.discovery import (
    check_templates_coherent,
)
from tests.unit.linter.checks.test_implementations import (
    DIST_INFO,
    build_wheel,
    definition_of,
)

INDEX: Final[str] = f"{DIST_INFO}/TEMPLATES.json"
TEMPLATE: Final[str] = "example_pkg/templates/basic.py"
UNINDEXED: Final[str] = "template file 'basic.py' is not in the index"


def _outcome(folder: Path, index: JsonValue) -> CheckOutcome:
    """MIRI-PY-038 on a wheel shipping one template and this index.

    Args:
        folder: Where to build the wheel.
        index: The whole TEMPLATES.json.

    Returns:
        The check's outcome.
    """
    wheel = build_wheel(folder, {TEMPLATE: "x = 1\n", INDEX: json.dumps(index)})
    return check_templates_coherent(
        WheelContext(wheel), definition_of(check_templates_coherent)
    )


@pytest.mark.unit
class TestATemplatesIndex:
    """Which entries of a malformed index still count."""

    def test_an_entry_that_is_not_an_object_costs_the_others_nothing(
        self, tmp_path: Path
    ) -> None:
        """The good entry beside the junk is still judged.

        Args:
            tmp_path: Where the wheel is built.
        """
        good: JsonValue = {"file": "templates/basic.py", "placeholders": None}

        assert _outcome(tmp_path, {"templates": [3, good, None]}).is_passed()

    def test_an_entry_with_a_bad_file_costs_the_others_nothing(
        self, tmp_path: Path
    ) -> None:
        """A `file` that isn't a string names no file; the next one still does.

        Args:
            tmp_path: Where the wheel is built.
        """
        good: JsonValue = {"file": "templates/basic.py", "placeholders": []}
        bad: JsonValue = {"file": 3, "placeholders": []}

        assert _outcome(tmp_path, {"templates": [bad, good]}).is_passed()

    @pytest.mark.parametrize(
        ("templates", "messages"),
        [
            ({"basic": {"file": "templates/basic.py", "placeholders": {}}}, []),
            (
                {"junk": 3, "basic": {"file": "basic.py", "placeholders": {}}},
                [],
            ),
            (
                {"basic": {"file": "basic.py"}},
                ["template entry basic.py documents no placeholders"],
            ),
            (
                {"gone": {"file": "templates/gone.py", "placeholders": {}}},
                ["indexed template 'gone.py' has no file", UNINDEXED],
            ),
            ({"basic": {"file": 3, "placeholders": {}}}, [UNINDEXED]),
            ({}, [UNINDEXED]),
        ],
    )
    def test_templates_keyed_by_id_are_read(
        self, tmp_path: Path, templates: JsonValue, messages: list[str]
    ) -> None:
        """The standard's own form (§4.4) is judged like a list of entries.

        Args:
            tmp_path: Where the wheel is built.
            templates: The index's `templates`, by template id.
            messages: What the check reports, in order.
        """
        outcome = _outcome(tmp_path, {"templates": templates})

        assert [found.message for found in outcome.violations] == messages

    def test_an_entry_without_placeholders_is_reported(self, tmp_path: Path) -> None:
        """Absent placeholders are a problem; the test above passes on null ones.

        Args:
            tmp_path: Where the wheel is built.
        """
        outcome = _outcome(tmp_path, {"templates": [{"file": "basic.py"}]})

        assert [found.message for found in outcome.violations] == [
            "template entry basic.py documents no placeholders"
        ]

    @pytest.mark.parametrize(
        "index",
        [
            [],
            None,
            {},
            {"templates": {"file": "basic.py"}},
            {"templates": [{"file": 3, "placeholders": []}]},
        ],
    )
    def test_an_index_of_the_wrong_shape_indexes_nothing(
        self, tmp_path: Path, index: JsonValue
    ) -> None:
        """The shipped template is then missing from it.

        Args:
            tmp_path: Where the wheel is built.
            index: The whole TEMPLATES.json.
        """
        outcome = _outcome(tmp_path, index)

        assert [found.message for found in outcome.violations] == [UNINDEXED]


@pytest.mark.unit
class TestASimpleIndexPage:
    """An answer without a version list is no answer, not an empty project."""

    @pytest.mark.parametrize(
        "body", [None, [], "1.0", {}, {"versions": None}, {"versions": {"1.0": {}}}]
    )
    def test_a_page_without_a_version_list_is_not_read(self, body: JsonValue) -> None:
        """Reading it as "no releases" would call the wheel a first release.

        Args:
            body: The decoded response.
        """
        assert SimpleIndexResponse.of(body) is None

    def test_an_empty_list_is_an_answer(self) -> None:
        """The index knows the project and holds no release of it."""
        page = SimpleIndexResponse.of({"versions": []})

        assert page is not None
        assert page.declared_versions() == ()
