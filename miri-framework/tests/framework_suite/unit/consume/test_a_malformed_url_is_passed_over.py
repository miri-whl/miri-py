"""One URL of the wrong type doesn't cost a reader the whole brief.

`{"advisory_sources": [{"url": 5}]}` raised a pydantic error out of
`miri consume`, on the document whose reader promises that nothing here
raises.
"""

from __future__ import annotations

import pytest

from miri_framework.consume.brief.published import PublishedLifecycle
from miri_framework.json_types import JsonValue

pytestmark = pytest.mark.unit

GOOD = "https://example.com/advisories"


@pytest.mark.parametrize("url", [None, 5, False, [], {}, [GOOD]])
def test_a_url_of_another_type_declares_nothing(url: JsonValue) -> None:
    """The entry is passed over and the ones beside it are kept.

    Args:
        url: What the publisher wrote for one entry's `url`.
    """
    lifecycle = PublishedLifecycle.of(
        {
            "advisory_sources": [{"url": url}, {"url": GOOD}],
            "update_check": {"url": url},
        }
    )

    assert lifecycle.advisory_urls() == [GOOD]
    assert lifecycle.update_urls() == []


@pytest.mark.parametrize(
    ("declared", "urls"),
    [
        (GOOD, [GOOD]),
        ({"url": GOOD, "type": "osv"}, [GOOD]),
        ([GOOD, {"url": GOOD}], [GOOD, GOOD]),
        ([None, 5, "", [], [GOOD], {"type": "osv"}], []),
        (None, []),
        (5, []),
    ],
)
def test_each_form_the_field_takes_is_read(
    declared: JsonValue, urls: list[str]
) -> None:
    """A list, one object and a bare string all read.

    Args:
        declared: The field as the publisher wrote it.
        urls: The URLs it declares.
    """
    assert PublishedLifecycle.of({"update_check": declared}).update_urls() == urls
