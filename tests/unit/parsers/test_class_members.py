"""What a class body contributes to its analysis.

The sync and async branches were twins: both recorded the method, but
only the sync one checked for `property`. So an async property was
`is_property=True` on its own record and absent from the class's
`properties` map — the same fact, disagreed on in two places.
"""

from __future__ import annotations

import ast

from miri_py.features.generate.engine.parsers.analysis.definitions import analyze_class

_SOURCE = '''
class C:
    @property
    def sync_prop(self):
        """Sync."""

    @property
    async def async_prop(self):
        """Async."""

    def plain(self):
        """Plain."""

    async def plain_async(self):
        """Plain async."""

    count: int = 0
    name = "x"
'''


def _analysed() -> object:
    """The analysis of the sample class.

    Returns:
        Its `ClassAnalysis`.
    """
    return analyze_class(ast.parse(_SOURCE).body[0])


class TestProperties:
    """Both kinds of property reach the same place."""

    def test_an_async_property_is_recorded(self) -> None:
        """It was `is_property=True` and absent from the map."""
        analysis = _analysed()

        assert "async_prop" in analysis.properties

    def test_both_properties_are_recorded(self) -> None:
        """Sync and async alike."""
        assert sorted(_analysed().properties) == ["async_prop", "sync_prop"]

    def test_the_two_records_agree(self) -> None:
        """`is_property` and membership say the same thing."""
        analysis = _analysed()

        for name, method in analysis.methods.items():
            assert method.is_property == (name in analysis.properties)

    def test_plain_methods_are_not_properties(self) -> None:
        """Neither sync nor async."""
        analysis = _analysed()

        assert "plain" not in analysis.properties
        assert "plain_async" not in analysis.properties


class TestMembers:
    """Everything else a class body declares."""

    def test_every_method_is_recorded(self) -> None:
        """Sync and async both."""
        assert sorted(_analysed().methods) == [
            "async_prop",
            "plain",
            "plain_async",
            "sync_prop",
        ]

    def test_class_variables(self) -> None:
        """Annotated and bare assignments alike."""
        assert sorted(_analysed().class_variables) == ["count", "name"]
