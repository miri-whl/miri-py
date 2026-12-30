"""Lifecycle facts say whether a package has left active support."""

import pytest

from miri_framework.consume.models import LifecycleFacts


@pytest.mark.unit
@pytest.mark.parametrize(
    ("status", "past"),
    [
        ("", False),
        ("active", False),
        ("Active", False),
        ("ACTIVE", False),
        ("maintenance", True),
        ("deprecated", True),
        ("eol", True),
        ("EOL", True),
        ("something-new", True),
    ],
)
def test_past_active(status: str, past: bool) -> None:
    """Any declared status but `active` counts, in whatever letter case.

    The schema wants lower case, and a package may still ship "Active".
    The trigger reported it as past support while the brief did not.

    Args:
        status: What the package declares; empty when it declares nothing.
        past: Whether it has left active support.
    """
    assert LifecycleFacts(status=status).is_past_active() is past
