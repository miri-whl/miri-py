"""Turning a raised contract error into its §4.3 envelope.

Operations raise `DiscoveryError` internally so a failing condition stays
next to its cause; every public operation returns an envelope. This is
the one place that conversion happens, which is also why the decorator is
typed through `Concatenate`/`ParamSpec` instead of a bare `Callable`: an
unparameterised Callable erases the wrapped method's return type, and a
decorator that erases the envelope typing it exists to guarantee is worse
than no decorator at all.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import wraps
from typing import Concatenate, ParamSpec, TypeVar

from .envelope import DiscoveryError, DiscoveryErrorCode, Envelope, ErrorEnvelope

_P = ParamSpec("_P")
#: The provider an operation is a method of.
_Provider = TypeVar("_Provider")
_Operation = Callable[Concatenate[_Provider, _P], Envelope]


def _as_envelope(
    operation: _Operation[_Provider, _P],
) -> _Operation[_Provider, _P]:
    """Convert a raised contract error into its §4.3 envelope.

    Operations raise DiscoveryError internally so the failing condition
    stays next to its cause; every public operation returns an envelope,
    never an exception.

    Typed through a ParamSpec rather than bare ``Callable``. An
    unparameterised Callable erases both halves of the signature: every
    decorated operation was inferred as returning Any, so the decorator
    was quietly undoing the envelope typing it exists to guarantee, and
    no call site was arity-checked either. Constraining the return to
    Envelope is also what caught `_package_root` wearing this decorator
    while returning a Path — harmless only for as long as it never
    raises DiscoveryError, at which point its caller receives an
    ErrorEnvelope where it expects a directory.

    Args:
        operation: The public provider method to wrap.

    Returns:
        The wrapped method, signature preserved.
    """

    @wraps(operation)
    def _wrapped(self: _Provider, *args: _P.args, **kwargs: _P.kwargs) -> Envelope:
        try:
            return operation(self, *args, **kwargs)
        except DiscoveryError as exc:
            package = kwargs.get("package") or (args[0] if args else "")
            return ErrorEnvelope.from_code(exc.code, package=str(package or ""))

    return _wrapped


def raise_stateless_cursor() -> None:
    """Refuse a continuation token this surface can never honor.

    §3.5.1 makes a stateless surface conformant, not deficient: reporting
    ``truncated: true`` with no ``next_cursor`` honestly says "there is
    more and I cannot reach it". What a stateless surface MUST NOT do is
    emit a token it will never honor, or silently restart the ordering
    when handed one — so every cursor is rejected as INVALID_CURSOR, and
    no response ever carries ``next_cursor``.

    Raises:
        DiscoveryError: Always, with INVALID_CURSOR.
    """
    raise DiscoveryError(DiscoveryErrorCode.INVALID_CURSOR)
