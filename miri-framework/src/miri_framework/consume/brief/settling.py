"""Settling one claim from the index against the installed source.

Split out of `builder.py` when it crossed the ~700-line cap. The builder
walks a task's read-steps; this answers one question about one symbol,
which is a different job and the only part of the brief that compares a
publisher's claim with the code.

Both functions take the provider rather than a builder, because neither
needs anything else the builder carries.
"""

from __future__ import annotations

from typing import Final

from ...mcp.envelope import ApiIndexEnvelope, DocumentEnvelope, ResolveEnvelope
from ...mcp.provider import MetadataProvider
from ..models import SymbolFinding
from ..pointers import DeclaredPointer, PointerDisposition
from ..vocabulary import SymbolStatus

#: The manifest section describing raised exceptions, and the field
#: in it that says when each is raised.
ERROR_HANDLING_KEY: Final[str] = "error_handling"
WHEN_KEY: Final[str] = "when"
#: The manifest this consumer reads. Named here rather than imported
#: from the provider package, which is a module in this distribution.
DOC_SDK_MANIFEST: Final[str] = "sdk-manifest.json"


def index_entry(provider: MetadataProvider, package: str, name: str) -> tuple[str, str]:
    """What the publisher's index says about one symbol.

    Args:
        package: Top-level import name.
        name: The symbol to look up.

    Returns:
        Its declared purpose and declared file, each empty when the
        index does not carry the symbol or could not be read.
    """
    envelope = provider.api_index(package, name)
    if not isinstance(envelope, ApiIndexEnvelope):
        return "", ""
    entry = envelope.entries.get(name)
    if entry is not None:
        return entry.purpose, entry.file or ""
    # Not in the routing index. For a raised exception it will be in
    # `error_handling`, which is the manifest's answer to "what does
    # this mean and when is it raised" — the question task 3.4 exists
    # to ask. Asking a package to diagnose an exception and reading
    # nothing because the name is not a routing entry is a lookup in
    # the wrong half of the document (reported against 0.8.6).
    return _error_handling_entry(provider, package, name), ""


def _error_handling_entry(
    provider: MetadataProvider, package: str, name: str
) -> str:
    """What the manifest says about one raised exception.

    Args:
        provider: The metadata surface.
        package: Top-level import name.
        name: The exception's name.

    Returns:
        The publisher's `when` text, or "" when the manifest declares
        nothing about it or could not be read.
    """
    document = provider.document(package, DOC_SDK_MANIFEST)
    if not isinstance(document, DocumentEnvelope):
        return ""
    # A served document is whatever the publisher wrote. It is typed
    # `JsonValue`, so a manifest that is a list, a string or null
    # reaches here and must read as "declares nothing" rather than
    # raising on the first `.get`.
    served = document.document
    if not isinstance(served, dict):
        return ""
    declared = served.get(ERROR_HANDLING_KEY)
    if not isinstance(declared, dict):
        return ""
    described = declared.get(name)
    if not isinstance(described, dict):
        return ""
    when = described.get(WHEN_KEY)
    return when if isinstance(when, str) else ""

def verify_symbol(
provider: MetadataProvider,
package: str,
name: str,
purpose: str,
declared_file: str,
) -> SymbolFinding:
    """Settle one symbol against the installed source.

    Args:
        package: Top-level import name.
        name: The symbol as the index names it.
        purpose: The publisher's description.
        declared_file: The publisher's file pointer. Classified for
            confinement and never opened.

    Returns:
        The finding. A symbol static analysis cannot see is
        UNVERIFIED — never reported as non-existent, because
        `not-in-source` refutes nothing (MIRI-CONSUMER-011).
    """
    pointer = DeclaredPointer.classify(declared_file)
    envelope = provider.resolve(package, name)
    if not isinstance(envelope, ResolveEnvelope):
        return SymbolFinding(
            name=name,
            purpose=purpose,
            status=SymbolStatus.UNVERIFIED,
            evidence="unresolvable",
            pointer=pointer,
        )
    resolution = envelope.resolution
    if resolution.found:
        found_at = f"{resolution.file}:{resolution.line}"
        # Where the index SAID, against where it was found. A bare
        # name can land on a different definition entirely, and
        # reporting that as `verified-present` vouches for more
        # than was checked.
        #
        # Only a CONFINED pointer is carried. The declared path is
        # publisher-controlled text — the adversarial fixture's is
        # `../../etc/passwd` — and this field reaches both the
        # terminal and `--json`, so carrying it unclassified would
        # turn a disagreement report into a way to print a hostile
        # path. Where the pointer is not confined the pointer
        # section already reports it, on its own terms, and the
        # comparison is not attempted.
        safe_declared = (
            declared_file
            if pointer.disposition is PointerDisposition.CONFINED
            else ""
        )
        elsewhere = bool(safe_declared) and not found_at.startswith(
            safe_declared
        )
        return SymbolFinding(
            name=name,
            kind=resolution.kind or "",
            purpose=purpose,
            status=(
                SymbolStatus.VERIFIED_ELSEWHERE
                if elsewhere
                else SymbolStatus.VERIFIED_PRESENT
            ),
            evidence=resolution.evidence.value,
            location=found_at,
            # Carried, not discarded. This is the answer to "how do
            # I call this", and it was computed and thrown away.
            signature=resolution.signature or "",
            declared_file=safe_declared,
            pointer=pointer,
        )
    return SymbolFinding(
        name=name,
        purpose=purpose,
        status=SymbolStatus.UNVERIFIED,
        evidence=resolution.evidence.value,
        pointer=pointer,
    )
