"""An import must be attributed to the right place.

Import categories feed the SDK manifest's dependency reporting, so a
standard-library module misfiled as third party becomes a dependency the
package does not have — and a consumer reading the manifest to decide
what to install is told to install part of Python.

That is not hypothetical. This was a hand-maintained set of 95 module
names where the interpreter knows 290. `__future__` was not in it, and
`from __future__ import annotations` opens nearly every modern Python
file — so essentially every manifest this tool generated declared
`__future__` as a third-party dependency. `zipfile`, `importlib`,
`asyncio`, `ctypes` and 96 others were in the same position, and three
entries (`cgi`, `symbol`, `uu`) named modules Python has since removed.

The fix is to ask the interpreter. These tests keep it asked.
"""

from __future__ import annotations

import json
import sys

import pytest

from miri_py.features.generate.engine.parsers.analysis import (
    ImportCategory,
    ImportRecord,
    categorize_import,
    is_standard_library,
)

# Every one of these was misfiled as third-party by the hand-maintained
# set. `__future__` is first because it is in almost every file.
FORMERLY_MISFILED = [
    "__future__",
    "zipfile",
    "importlib",
    "asyncio",
    "ctypes",
    "contextvars",
    "gzip",
    "locale",
    "mmap",
    "difflib",
    "fnmatch",
]


@pytest.mark.unit
@pytest.mark.parametrize("module", FORMERLY_MISFILED)
def test_a_standard_library_module_is_not_a_dependency(module: str) -> None:
    """Each of these was reported as a third-party dependency."""
    assert is_standard_library(module), (
        f"{module} ships with Python; reporting it as a dependency tells a "
        f"consumer to install part of the interpreter"
    )


@pytest.mark.unit
def test_the_classification_matches_the_running_interpreter() -> None:
    """No hand-maintained list: the answer tracks the Python in use.

    A set typed against one version is wrong on the next — modules are
    added and removed. Asking `sys` is right on every version by
    construction.
    """
    for module in sorted(sys.stdlib_module_names):
        if module.startswith("_"):
            continue
        assert is_standard_library(module), f"{module} is stdlib here"


@pytest.mark.unit
def test_a_removed_module_is_no_longer_claimed() -> None:
    """`cgi`, `symbol` and `uu` were listed after Python dropped them."""
    for module in ("cgi", "symbol", "uu"):
        assert is_standard_library(module) == (module in sys.stdlib_module_names)


@pytest.mark.unit
def test_a_real_dependency_is_still_third_party() -> None:
    """The fix must not sweep genuine dependencies into the stdlib."""
    for module in ("pydantic", "click", "pytest", "rich"):
        assert not is_standard_library(module)


@pytest.mark.unit
def test_submodules_are_judged_by_their_top_level_package() -> None:
    """`os.path` is stdlib because `os` is."""
    assert is_standard_library("os.path")
    assert is_standard_library("importlib.metadata")
    assert not is_standard_library("pydantic.fields")


@pytest.mark.unit
def test_a_relative_import_is_relative_before_anything_else() -> None:
    """Level beats name: a relative import is never a dependency."""
    record = ImportRecord.model_validate(
        {"type": "from_import", "level": 1, "module": "os"}
    )
    assert categorize_import(record, "miri_py") is ImportCategory.RELATIVE


@pytest.mark.unit
def test_the_current_module_makes_an_import_local() -> None:
    """An import under the module being analyzed is local, not external.

    This is the one piece of parser state the classification needs, and
    it is now an argument rather than an attribute read off a parser.
    """
    local = ImportRecord.model_validate(
        {"type": "import", "level": 0, "module": "miri_py.core.models"}
    )
    assert categorize_import(local, "miri_py") is ImportCategory.LOCAL

    external = ImportRecord.model_validate(
        {"type": "import", "level": 0, "module": "pydantic"}
    )
    assert categorize_import(external, "miri_py") is ImportCategory.THIRD_PARTY


@pytest.mark.unit
def test_the_category_is_an_enum_that_still_serialises_as_its_name() -> None:
    """Categories are enum members, and JSON keys stay unchanged.

    They index `analysis["imports"]` and are written into generated
    metadata, so the enum has to be a StrEnum — a plain Enum would key
    the dict by member and change every document.
    """
    assert ImportCategory.THIRD_PARTY == "third_party"
    assert json.dumps(list(ImportCategory)) == (
        '["relative", "standard_library", "local", "third_party"]'
    )
