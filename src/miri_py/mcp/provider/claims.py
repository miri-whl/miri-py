"""Checking a publisher's claim against the installed source.

Split out of `operations.py` for the 700-line cap. The operations
module serves documents and views; this answers the separate question
of whether one claim inside a view survives a look at the code.

Nothing here opens a publisher-supplied path. The declared file is
used only to choose among definitions the scan already parsed.
"""

from __future__ import annotations

from miri_framework.mcp.construction import signatures_agree
from miri_framework.mcp.source import _SourceScan


def signature_disputed(
    scan: _SourceScan | None, symbol: str, declared: str, declared_file: str
) -> bool | None:
    """Whether the index's signature survives a look at the source.

    Args:
        scan: The parsed package, or None when it could not be read.
        symbol: The entry's name.
        declared: The signature the producer published, or "".
        declared_file: The file the producer pointed at, or "".

    Returns:
        True where both exist and disagree, False where they agree,
        and None where nothing was checked. None rather than False for
        the last: a consumer must not read "we did not look" as "they
        agree".
    """
    if scan is None or not declared:
        return None
    resolution = scan.resolve(symbol, declared_file)
    if not resolution.found or not resolution.signature:
        return None
    return not signatures_agree(resolution.signature, declared)
