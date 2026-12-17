"""`error_handling` must list exception types, not whatever was raised.

A consumer team's SDK shipped twenty `error_handling` keys of which
seven were real. The other thirteen were `exc`, `error`, `refusal`,
`converted`, `last_exception`, `parse_error`, `enhanced_error`,
`_error_for_status`, `Exception`, `ValueError`, `TypeError`,
`NotImplementedError` and `HTTPError`.

They filed it against their own SDK's metadata, which was reasonable
and wrong: miri generated that file. `raise exc` and `raise MyError()`
reduce to the same recorded name once the call is unwrapped, so every
re-raise of a caught exception was published as a type the package
defines.

The builtins among those thirteen are kept deliberately. Catching
`ValueError` is a real part of a caller's contract, and so is a
dependency's `HTTPError`. What goes is anything that is not a type at
all, plus `Exception` itself, which names no specific failure.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from miri_py.features.generate.engine.builders.manifest_builder import (
    collect_source_evidence,
)

SOURCE = '''import httpx


class RefusedError(Exception):
    """The package's own."""


def _error_for_status(response):
    """A factory, not a type."""
    return ValueError("x")


def reraises():
    try:
        pass
    except Exception as exc:
        raise exc


def converts():
    converted = RuntimeError("x")
    raise converted


def own():
    raise RefusedError("no")


def builtin():
    raise ValueError("bad")


def vague():
    raise Exception("something went wrong")


def factory(response):
    raise _error_for_status(response)


def dependency():
    raise httpx.HTTPError("net")


def imported():
    raise AuthError("declared in another module of this package")
'''


@pytest.fixture
def kept(tmp_path: Path) -> set[str]:
    """The names that survive the filter for one module.

    Args:
        tmp_path: Where to write it.

    Returns:
        The recorded exception names.
    """
    module = tmp_path / "m.py"
    module.write_text(SOURCE, encoding="utf-8")
    return set(collect_source_evidence([module]).raised_exceptions)


@pytest.mark.unit
class TestWhatIsNotAnExceptionType:
    """The thirteen, by the reason each one is not a type."""

    def test_a_reraised_variable_is_dropped(self, kept: set[str]) -> None:
        """`raise exc` re-raises something already in hand."""
        assert "exc" not in kept
        assert "converted" not in kept

    def test_a_factory_function_is_dropped(self, kept: set[str]) -> None:
        """`_error_for_status` returns an exception; it is not one."""
        assert "_error_for_status" not in kept

    def test_bare_exception_is_dropped(self, kept: set[str]) -> None:
        """An entry saying "something went wrong" is not a diagnosis."""
        assert "Exception" not in kept


@pytest.mark.unit
class TestWhatIsOne:
    """The control. Filtering everything is not the fix."""

    def test_a_class_the_package_defines(self, kept: set[str]) -> None:
        """The case the section exists for."""
        assert "RefusedError" in kept

    def test_a_builtin_the_caller_may_catch(self, kept: set[str]) -> None:
        """`ValueError` is part of the contract, not noise."""
        assert "ValueError" in kept

    def test_a_dependency_s_exception(self, kept: set[str]) -> None:
        """`httpx.HTTPError` is raised at the caller as surely as our own."""
        assert "HTTPError" in kept

    def test_a_class_declared_in_another_module(self, kept: set[str]) -> None:
        """Evidence is collected per file; the type is still a type.

        A rule that kept only classes defined in the SAME file would
        drop every exception a package declares in `errors.py` and
        raises everywhere else, which is how most packages are laid
        out. The shape of the raise carries this, not the location.
        """
        assert "AuthError" in kept
