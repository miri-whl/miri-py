"""One field of the wrong type costs the reader that field, not the document.

Publishers write these documents, so every level can hold anything. Each
case here is a document with something wrong in it, and what the consumer
still reads around the mistake.
"""

from __future__ import annotations

import pytest

from miri_framework.consume.brief.published import (
    PATTERN_LEVELS,
    PublishedLifecycle,
    PublishedPatternLabel,
    PublishedTestDocument,
)
from miri_framework.consume.brief.settling import _ManifestErrors
from miri_framework.consume.brief.upgrades import PublishedUpgrade
from miri_framework.json_types import JsonValue
from miri_framework.mcp.documents import _ManifestSlice

pytestmark = pytest.mark.unit

UNRANKED = len(PATTERN_LEVELS)


def upgrade(document: JsonValue) -> PublishedUpgrade:
    """An upgrade document, read.

    Args:
        document: The document as the publisher wrote it.

    Returns:
        The model.
    """
    read = PublishedUpgrade.read(document)
    assert read is not None
    return read


@pytest.mark.parametrize(
    ("document", "detail"),
    [
        ({"releases": []}, "document read; it declares no releases"),
        ({"releases": [{}]}, "1 release; no deprecations or removals"),
        ({"releases": [5, {}]}, "2 releases; no deprecations or removals"),
        (
            {"releases": [{"removed": ["a", 5], "deprecated": "x"}]},
            "1 release; 2 deprecation(s) or removal(s) to read before upgrading",
        ),
        (
            {"releases": None, "from_version": "1", "to_version": "2"},
            "1 to 2: no breaking changes or deprecations declared",
        ),
        (
            {"releases": "x", "from_version": 1, "breaking_changes": [{}, 5]},
            "2 breaking change(s) or deprecation(s) to read",
        ),
    ],
)
def test_an_upgrade_counts_what_the_document_lists(
    document: JsonValue, detail: str
) -> None:
    """An item nobody can read still counts as one the publisher listed.

    Args:
        document: The document as the publisher wrote it.
        detail: The line a reader is shown.
    """
    assert upgrade(document).detail() == detail


def test_a_release_that_does_not_read_uses_up_its_place() -> None:
    """The newest three entries are looked at, whether or not they read."""
    document: JsonValue = {
        "releases": [{"version": "4"}, 5, {"version": 2}, {"version": "1"}]
    }

    assert [release.version for release in upgrade(document).newest(3)] == ["4", ""]


def test_a_release_relays_each_form_an_item_takes() -> None:
    """Text, and an object under any of three keys, up to the limit."""
    (release,) = upgrade(
        {
            "releases": [
                {
                    "version": "1.0",
                    "fixed": ["last"],
                    "added": ["a", "", 5, {"summary": 5, "title": "t"}, {}],
                    "removed": [{"summary": "", "description": "d"}],
                }
            ]
        }
    ).newest(1)

    assert [(item.section, item.summary) for item in release.changes(8)] == [
        ("added", "a"),
        ("added", "t"),
        ("removed", "d"),
        ("fixed", "last"),
    ]
    assert len(release.changes(2)) == 2


@pytest.mark.parametrize(
    ("entry", "label", "level", "warns"),
    [
        ({"name": "N", "complexity": "Beginner"}, "N", 0, False),
        ({"name": "", "id": "i", "complexity": 5}, "i", UNRANKED, False),
        ({"name": 5, "id": "i"}, "", UNRANKED, False),
        ({"name": "N", "description": ["a Warning"]}, "N", UNRANKED, True),
        ({"id": "i", "description": None}, "i", UNRANKED, False),
        ("a warning", "", UNRANKED, False),
    ],
)
def test_a_pattern_is_labelled_whatever_else_is_wrong(
    entry: JsonValue, label: str, level: int, warns: bool
) -> None:
    """Each field of a pattern's label is judged on its own.

    Args:
        entry: The pattern as the publisher wrote it.
        label: What a pointer line calls it; "" when it can't be named.
        level: Where it sorts.
        warns: Whether its prose carries a warning.
    """
    read = PublishedPatternLabel.of(entry)

    assert (read.label(), read.level(), read.warns_in_prose()) == (label, level, warns)


def test_one_list_of_a_test_document_survives_the_other() -> None:
    """A malformed `patterns` leaves the declared doubles readable."""
    document = PublishedTestDocument.read(
        {"supported_test_doubles": ["A", 5, {"name": "B"}, {"name": 5}], "patterns": 5}
    )

    assert document is not None
    assert [double.name for double in document.doubles()] == ["A", "B", ""]
    assert document.patterns == ()


@pytest.mark.parametrize(
    ("handling", "when"),
    [
        ({"E": {"when": "w"}, "F": 5}, "w"),
        ({"E": {"when": 5}}, ""),
        ({"E": "w"}, ""),
        ({"F": {"when": "w"}}, ""),
        (["E"], ""),
        (None, ""),
    ],
)
def test_an_exception_is_described_only_in_words(
    handling: JsonValue, when: str
) -> None:
    """Only a string under the exception's own `when` is relayed.

    Args:
        handling: The manifest's `error_handling`.
        when: What the reader is told.
    """
    errors = _ManifestErrors.read({"error_handling": handling})

    assert errors is not None
    assert errors.raised_when("E") == when


@pytest.mark.parametrize(
    ("identity", "declares"),
    [({"purl": "pkg:pypi/a"}, True), ({"purl": " "}, False), ({"purl": 5}, False)]
    + [(value, False) for value in ("pkg:pypi/a", ["purl"], None)],
)
def test_only_a_written_purl_is_a_claim(identity: JsonValue, declares: bool) -> None:
    """An `identity` of another shape claims nothing.

    Args:
        identity: The lifecycle document's `identity`.
        declares: Whether the document claims a purl.
    """
    lifecycle = PublishedLifecycle.of({"identity": identity})

    assert lifecycle.declares_an_identity() is declares


@pytest.mark.parametrize(
    ("reference", "names"),
    [
        ({"primary_classes": ["B", 5, "A"]}, ("B", "A")),
        ({"primary_classes": "B"}, ()),
        (["B"], ()),
        (None, ()),
    ],
)
def test_a_malformed_quick_reference_is_no_preference(
    reference: JsonValue, names: tuple[str, ...]
) -> None:
    """It costs the ordering and never the index.

    Args:
        reference: The manifest's `quick_reference`.
        names: The entry points it recommends.
    """
    manifest = _ManifestSlice.model_validate(
        {"api_index": {"A": {}}, "quick_reference": reference}
    )

    assert manifest.preferred_names() == names
    assert list(manifest.entries()) == ["A"]
