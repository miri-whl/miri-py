"""Shared fixture package for the base-resolution corpus.

Not a conftest: imported by name, so the corpus module owns it.
"""

from __future__ import annotations

from typing import Final

#: `base.Base` takes `(client, *, timeout=1)`, `alt.Base` takes
#: `(alt_only)`, and `thing.Thing` takes `(unrelated)`. Which one
#: answers is the measurement in every case.
SUPPORT: Final[dict[str, str]] = {
    "__init__.py": "",
    "base.py": """
class Base:
    def __init__(self, client, *, timeout=1):
        self.client = client


class Outer:
    class Inner:
        def __init__(self, nested_only):
            self.nested_only = nested_only

        class Deep:
            def __init__(self, deep_only):
                self.deep_only = deep_only
""",
    "alt.py": """
class Base:
    def __init__(self, alt_only):
        self.alt_only = alt_only
""",
    "thing.py": """
class Thing:
    def __init__(self, unrelated):
        self.unrelated = unrelated
""",
    "inner.py": "from .alt import Base\n",
    "pkg2/__init__.py": "from ..alt import Base as Thing\n",
}
