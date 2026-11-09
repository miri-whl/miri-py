"""The guard every publisher-authored URL passes before it is shown.

MIRI-CONSUMER-031 scores two arms, and the second is the one consumers
usually miss: emitting a publisher URL to a browser tool, a fetch
capability, a subordinate agent, or a user-facing link is the same
exposure as fetching it, with the audit trail removed. Arranging for
something else to make the request does not make the request safe.

This consumer never resolves a URL, so it takes the other permitted
route: it applies the static half of the guard and emits what survives
in a deliberately inert form. Rendering matters here — a terminal that
auto-links `https://…` has turned a quoted claim into a one-click
request, so the emitted text is defanged rather than merely un-styled.
"""

from __future__ import annotations

import ipaddress
from enum import StrEnum
from typing import Final
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field

# The only scheme a served document may point at (Consumption Map §4).
ALLOWED_SCHEME: Final[str] = "https"

# Hostnames that name a cloud instance-metadata endpoint by name rather
# than by address. Rejecting the address alone leaves the DNS route open.
METADATA_HOSTNAMES: Final[frozenset[str]] = frozenset(
    {
        "metadata.google.internal",
        "metadata",
        "instance-data",
    }
)

# What replaces the scheme separator when a URL is emitted. The convention
# is widely recognised and, more to the point, is not a URL: no terminal,
# markdown renderer, or chat client will linkify it.
DEFANGED_SEPARATOR: Final[str] = "[:]//"


class UrlDisposition(StrEnum):
    """What the guard decided about one publisher-authored URL."""

    #: Nothing was found AGAINST the URL: it parses, its scheme is
    #: allowed, it carries no credentials, and it does not point at a
    #: private, loopback, link-local or cloud-metadata address. That is
    #: all the static guard can establish.
    #:
    #: This was `inert-safe`, which says more. Nothing here resolved
    #: the host or fetched anything, so no claim about the destination
    #: was earned — and the word put a safety claim into a machine
    #: channel beside the advisory fields, where the standard's own
    #: A6 golden forbids output that reads as a clean bill. A guard
    #: that reports "safe" for what it merely did not object to is the
    #: same defect as a surface that reports "verified" for a name it
    #: matched: vouching for more than was checked.
    INERT = "inert"
    REJECTED_SCHEME = "rejected-scheme"
    REJECTED_ADDRESS = "rejected-address"
    REJECTED_CREDENTIALS = "rejected-credentials"
    MALFORMED = "malformed"
    #: The publisher declared no URL here at all. Distinct from
    #: MALFORMED, which says they declared something and it does not
    #: parse. An absent `security_policy` came back `malformed`, which
    #: reads as "the package got it wrong" about a package that simply
    #: said nothing (reported as V6). The file-pointer vocabulary has
    #: carried `not-declared` for this since it was written; this one
    #: did not, because nothing had ever asked it about an empty
    #: string.
    NOT_DECLARED = "not-declared"

    def is_emittable(self) -> bool:
        """Whether the URL may appear in output at all.

        Returns:
            True only when the static guard found nothing against it. A
            rejected URL is reported by its disposition, never by its
            value, so that a reader cannot recover the target by reading
            the rejection.
        """
        return self is UrlDisposition.INERT

    def explain(self) -> str:
        """Why the URL was rejected, for the reader.

        Returns:
            A short reason, or an empty string when nothing was wrong.
        """
        return _DISPOSITION_REASONS.get(self, "")


_DISPOSITION_REASONS: dict[UrlDisposition, str] = {
    UrlDisposition.REJECTED_SCHEME: "not https",
    UrlDisposition.REJECTED_ADDRESS: (
        "points at a private, loopback, link-local, or cloud-metadata address"
    ),
    UrlDisposition.REJECTED_CREDENTIALS: "carries embedded credentials",
    UrlDisposition.MALFORMED: "is not a parsable URL",
    UrlDisposition.NOT_DECLARED: "was not declared",
}


class GuardedUrl(BaseModel):
    """A publisher URL that has been through the static guard.

    Attributes:
        host: The hostname, kept for reporting. Empty when the URL did
            not parse.
        disposition: The guard's decision.
    """

    model_config = ConfigDict(frozen=True)

    raw: str = Field(default="")
    host: str = Field(default="")
    disposition: UrlDisposition = Field(default=UrlDisposition.MALFORMED)

    @classmethod
    def guard(cls, raw: str) -> GuardedUrl:
        """Apply the static half of the SSRF guard.

        Static means no name resolution: this consumer does not connect,
        and resolving a publisher-supplied hostname is itself an outbound
        request. A consumer that goes on to *fetch* the URL must repeat
        the guard against the resolved address and again after every
        redirect — see :meth:`address_is_forbidden`, which is the arm
        that applies once an address is in hand.

        Args:
            raw: The URL exactly as the package declared it.

        Returns:
            The guarded URL, carrying its disposition.
        """
        # Nothing declared is not something declared badly. Checked
        # before parsing, because `urlsplit("")` succeeds and then
        # fails the netloc arm, which is how an absent key came to
        # report as a publisher error.
        if not raw.strip():
            return cls(raw=raw, disposition=UrlDisposition.NOT_DECLARED)
        try:
            parts = urlsplit(raw.strip())
        except ValueError:
            return cls(raw=raw, disposition=UrlDisposition.MALFORMED)

        if not parts.scheme or not parts.netloc:
            return cls(raw=raw, disposition=UrlDisposition.MALFORMED)

        host = (parts.hostname or "").lower()
        if not host:
            return cls(raw=raw, disposition=UrlDisposition.MALFORMED)

        # Address before scheme, deliberately. A URL can fail several
        # arms at once, and reporting only the first one checked
        # understates what was found: `http://169.254.169.254/` is not
        # merely unencrypted, it is aimed at the instance-metadata
        # endpoint, and a reader told only "not https" may reasonably
        # conclude the fix is to change the scheme.
        if host in METADATA_HOSTNAMES or cls.address_is_forbidden(host):
            return cls(raw=raw, host=host, disposition=UrlDisposition.REJECTED_ADDRESS)
        if parts.username or parts.password:
            return cls(
                raw=raw, host=host, disposition=UrlDisposition.REJECTED_CREDENTIALS
            )
        if parts.scheme.lower() != ALLOWED_SCHEME:
            return cls(raw=raw, host=host, disposition=UrlDisposition.REJECTED_SCHEME)
        return cls(raw=raw, host=host, disposition=UrlDisposition.INERT)

    @staticmethod
    def address_is_forbidden(host: str) -> bool:
        """Whether a host names an address no consumer may connect to.

        Args:
            host: A hostname or a literal IP address.

        Returns:
            True when ``host`` is a literal address in a private,
            loopback, link-local, reserved, or unspecified range. A
            non-literal hostname returns False here: only resolution can
            settle it, and this consumer does not resolve.
        """
        try:
            address = ipaddress.ip_address(host.strip("[]"))
        except ValueError:
            return False
        return (
            address.is_private
            or address.is_loopback
            or address.is_link_local
            or address.is_reserved
            or address.is_multicast
            or address.is_unspecified
        )

    def inert_text(self) -> str:
        """The URL in a form nothing will follow.

        Returns:
            The defanged URL, or an empty string when the guard rejected
            it. Emitting even a defanged rejected URL would restore the
            target a reader could retype.
        """
        if not self.disposition.is_emittable():
            return ""
        return self.raw.replace("://", DEFANGED_SEPARATOR, 1)

    def report_line(self) -> str:
        """One line describing the URL and what was done with it.

        Returns:
            The inert URL, or a rejection naming only the host.
        """
        if self.disposition.is_emittable():
            return self.inert_text()
        # "Withheld" is a statement about what this tool chose not to
        # print. Nothing was withheld where the publisher declared
        # nothing, and saying so would blame them for our silence.
        if self.disposition is UrlDisposition.NOT_DECLARED:
            return "none declared"
        return f"withheld ({self.disposition.explain()})"


def guard_all(raw_urls: list[str]) -> list[GuardedUrl]:
    """Guard a list of publisher-authored URLs.

    Args:
        raw_urls: URLs exactly as the package declared them.

    Returns:
        One guarded URL per input, in the same order.
    """
    return [GuardedUrl.guard(url) for url in raw_urls]
