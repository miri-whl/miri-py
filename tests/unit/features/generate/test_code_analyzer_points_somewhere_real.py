"""`CodeAnalyzer` refuses, and names a class that can be imported.

Its message named `miri_py.parsers`, an old path that worked only through
the module aliases 0.14.0 removed.
"""

from __future__ import annotations

import importlib
import re
from pathlib import Path

import pytest

from miri_py import CodeAnalyzer


@pytest.mark.unit
def test_the_class_it_recommends_exists() -> None:
    """A caller who follows the message gets the parser, not an ImportError."""
    with pytest.raises(NotImplementedError) as refused:
        CodeAnalyzer().analyze_project(Path())

    named = re.search(r"Use (miri_py[\w.]*)\.(\w+)", str(refused.value))

    assert named is not None, "the message names no replacement"
    assert hasattr(importlib.import_module(named[1]), named[2])
