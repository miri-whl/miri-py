"""`lifecycle.json` as a wheel ships it, read field by field.

The identity, advisory, update and support checks (MIRI-PY-005, 019 to
023, 026, 027 and 033) read this document, and every network check finds
its registry through it. It used to be one strict
model, so a single field of the wrong type made the whole document read
as absent and every one of those checks answer as if the wheel shipped
none. Read field by field, the wrong field reads as empty and the rest
still reads.

These readers tolerate the schema's vocabularies on purpose: a status or
type outside its enum loads as written, so MIRI-PY-033 and 021 can report
it. The generator's models in `core.lifecycle` enforce them, so that what
it writes is valid; the two are not merged
(`tests/unit/builders/test_lifecycle_blocks.py` pins why).

An absent field reads as "", as every check already treated it.
"""

from __future__ import annotations

from pydantic import Field, StrictStr

from ..foreign import Foreign


class ShippedIdentity(Foreign):
    """The `identity` block.

    Attributes:
        purl: The package URL the wheel claims.
        distribution: `private` or the public default.
        registry: Where the wheel says it is published.
    """

    purl: StrictStr = ""
    distribution: StrictStr = ""
    registry: StrictStr = ""


class ShippedAdvisorySource(Foreign):
    """One entry of `advisory_sources`.

    `path` was once read beside `url`, with `location()` falling back to
    it. No schema-valid document carries it: the schema allows `type`,
    `ecosystem`, `url` and `authoritative` and nothing else, and for
    `osv-local` the `url` itself holds a local path. The fallback made the
    one malformed entry MIRI-PY-021 should flag look located.

    Attributes:
        type: Which kind of source this is, as written.
        url: Where it lives. For `osv-local`, a local path.
    """

    type: StrictStr = ""
    url: StrictStr = ""

    def location(self) -> str:
        """Where this source says it is.

        Returns:
            The url, or "" when the entry names nowhere.
        """
        return self.url


class ShippedUpdateCheck(Foreign):
    """The `update_check` block.

    Attributes:
        type: How updates are checked for.
        url: The endpoint, when the type needs one.
    """

    type: StrictStr = ""
    url: StrictStr = ""


class ShippedSupport(Foreign):
    """The `support` block.

    Attributes:
        status: Where in its life the package is, as written.
        replacement: What supersedes it, for the statuses that need one.
        security_policy: Where the security policy is published.
    """

    status: StrictStr = ""
    replacement: StrictStr = ""
    security_policy: StrictStr = ""


class ShippedLifecycle(Foreign):
    """A `lifecycle.json`, as read out of a wheel.

    Attributes:
        identity: What the wheel claims to be.
        advisory_sources: The advisory entries that read.
        update_check: How a consumer learns about new releases.
        support: The package's lifecycle status.
        vex: Where the VEX document is published, when one is.
    """

    identity: ShippedIdentity = Field(default_factory=ShippedIdentity)
    advisory_sources: tuple[ShippedAdvisorySource, ...] = ()
    update_check: ShippedUpdateCheck = Field(default_factory=ShippedUpdateCheck)
    support: ShippedSupport = Field(default_factory=ShippedSupport)
    vex: StrictStr = ""
