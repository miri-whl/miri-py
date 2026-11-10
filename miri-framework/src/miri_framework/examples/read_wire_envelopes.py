"""Read wire envelopes

Every operation returns an envelope, and there are exactly three
shapes. Served carries the thing. Absent is a *successful* answer that
the thing does not exist. Error means the request could not be answered
at all. Collapsing the middle one into the third is the mistake this
contract exists to prevent: an agent told "error" retries, while an
agent told "absent" stops looking and gets on with the task.

The error codes are a closed set, they are added and never renamed, and
each one declares whether retrying could ever help. None of the current
codes are transient, which is worth knowing before writing a retry loop
around any of them.

Usage:
    python -m miri_framework.examples.read_wire_envelopes

Steps:
- Ask for a document.
- Branch on the envelope kind.
- Handle all three.

Category: discovery
Complexity: beginner
Tags: discovery, envelopes, three-answers
Estimated time: 5 minutes
Prerequisites: none
Related patterns: serve_metadata
Key points:
- The surface gives three answers: present, absent, and error — not two.
- Absent is a successful answer about a package that ships nothing.
- An error envelope carries a code a caller can branch on.
"""

from __future__ import annotations

from typing import Final

from miri_framework.mcp.envelope import (
    MAX_INDEX_ENTRIES,
    SURFACE_VERSION,
    AbsentEnvelope,
    ApiIndexEntry,
    ApiIndexEnvelope,
    DiscoveryError,
    DiscoveryErrorBody,
    DiscoveryErrorCode,
    ErrorEnvelope,
    Operation,
    Outcome,
    ResponseEnvelope,
)

PACKAGE: Final[str] = "demo_sdk"


def served() -> ApiIndexEnvelope:
    """A page of the api index, as the surface serves it.

    The index is paged rather than returned whole: a large package
    would otherwise spend an agent's entire context on one answer.

    Returns:
        The envelope, carrying one entry and saying how many the
        operation selected before its cap applied.
    """
    return ApiIndexEnvelope(
        package=PACKAGE,
        purl="pkg:pypi/demo-sdk@1.4.0",
        entries={
            "Client": ApiIndexEntry(
                type="class",
                purpose="The one entry point; everything else hangs off it.",
            )
        },
        # The COUNT, which §3.5.1 requires from standard 0.9.0 even when
        # nothing was cut. `truncated` is derived from it against `cap`,
        # so there is no boolean to pass and no way for the two to
        # disagree. This example passed `truncated=False` beside one
        # entry, which a reader would have copied.
        matched=1,
        # The identity is derived from the installed distribution, never
        # taken from the manifest's claim about itself. When the two
        # disagree the rejected claim travels with the response, because
        # a routing answer is exactly where a spoofed identity would work.
        purl_mismatch="pkg:pypi/demo-sdk@9.9.9",
    )


def absent() -> AbsentEnvelope:
    """A document the package does not ship.

    Returns:
        The absent envelope: ok stays true, present goes false, and the
        reason tells the agent why looking further will not help.
    """
    return AbsentEnvelope(
        package=PACKAGE,
        name="migration-guide.json",
        reason="the package ships no migration guide for this release",
    )


def failed(code: DiscoveryErrorCode) -> ErrorEnvelope:
    """A request that could not be answered.

    Args:
        code: Which contract failure occurred.

    Returns:
        The error envelope, carrying the code and its retryability.
    """
    return ErrorEnvelope.from_code(code, package=PACKAGE)


def classify(envelope: ResponseEnvelope) -> Outcome:
    """Which of the three result classes an envelope belongs to.

    Args:
        envelope: Any response envelope.

    Returns:
        The §8 outcome a log records for it.
    """
    if isinstance(envelope, ErrorEnvelope):
        return Outcome.ERROR
    if isinstance(envelope, AbsentEnvelope):
        return Outcome.ABSENT
    return Outcome.SERVED


def main() -> None:
    """Show all three shapes, then what the error codes promise."""
    print(f"surface {SURFACE_VERSION}, {len(list(Operation))} operations:")
    print("  " + ", ".join(operation.value for operation in Operation))

    print("\nthree shapes, one per result class:")
    for envelope in (served(), absent(), failed(DiscoveryErrorCode.NOT_DISCOVERABLE)):
        wire = envelope.to_wire()
        print(
            f"  {classify(envelope).value:8s} ok={wire.get('ok')} keys={sorted(wire)}"
        )

    index = served()
    print(
        f"\nrouting identity: serving {index.identity()}, "
        f"rejected claim {index.disputed_identity()}"
    )

    print("\nerror codes, and whether a retry could ever help:")
    for code in DiscoveryErrorCode:
        body = DiscoveryErrorBody.from_code(code)
        print(f"  {code.value:24s} retryable={body.retryable}")

    # Raised internally, serialized at the boundary: a failure crosses
    # the wire as an envelope, never as a traceback the caller has to
    # parse out of a stream.
    try:
        raise DiscoveryError(DiscoveryErrorCode.PACKAGE_NOT_INSTALLED)
    except DiscoveryError as error:
        envelope = failed(error.code)
        print(f"\nraised {error.code.value} → served as {envelope.to_wire()}")

    print(
        f"\nindex pages cap at {MAX_INDEX_ENTRIES} entries; absence is an "
        "answer, not a failure, and only the error shape means try "
        "something else"
    )


if __name__ == "__main__":
    main()
