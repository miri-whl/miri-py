"""How a distribution name is compared to another distribution name.

PEP 503 says two names are the same when they normalise the same: runs of
``-``, ``_`` and ``.`` collapse to a single ``-``, and the result is
lowercased. So ``zope.interface``, ``zope_interface`` and ``Zope-Interface``
are one project.

This lived in two places byte-for-byte — `builders/lifecycle_builder` and
`linter/checks/context` — and a third, different rule was written inline
in `linter/validators/standard_whl`:

    name.replace("-", "_").lower()

That form maps to underscore rather than hyphen and does not touch dots,
so it called ``zope.interface`` and ``zope_interface`` different
projects. An installed package with a dotted name has a ``dist-info``
directory spelled with an underscore, so the comparison never matched and
the layer reported metadata missing for a package whose metadata was
present.

One rule, one place.
"""

from __future__ import annotations

import re
from typing import Final

# Runs of the separators PEP 503 treats as interchangeable.
_SEPARATOR_RUN: Final[re.Pattern[str]] = re.compile(r"[-_.]+")

CANONICAL_SEPARATOR: Final[str] = "-"
#: What a wheel's filename and an importable name use instead.
ESCAPED_SEPARATOR: Final[str] = "_"


def normalize_name(name: str) -> str:
    """PEP 503 name normalization.

    Args:
        name: A project or distribution name.

    Returns:
        The normalized form: runs of ``-_.`` collapsed to ``-``, lowercased.
    """
    return _SEPARATOR_RUN.sub(CANONICAL_SEPARATOR, name).lower()


def escape_name(name: str) -> str:
    """A distribution name as a wheel's filename spells it.

    Args:
        name: A project or distribution name.

    Returns:
        The name with runs of ``-_.`` collapsed to ``_``, case kept.
    """
    return _SEPARATOR_RUN.sub(ESCAPED_SEPARATOR, name)


def same_distribution(left: str, right: str) -> bool:
    """Whether two names refer to the same distribution.

    Args:
        left: One name, as written anywhere.
        right: The other.

    Returns:
        True when PEP 503 considers them the same project.
    """
    return normalize_name(left) == normalize_name(right)
