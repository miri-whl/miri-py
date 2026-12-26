"""The METADATA layer of the wheel context: what the wheel declares itself.

Parses `<dist-info>/METADATA` once and answers its headers: the declared
name and version, and the plain-text fields the report's artifact block
quotes back. Reads the archive only through `WheelArchive`.
"""

from __future__ import annotations

import email
import email.message
from functools import cached_property

from .constants import (
    HEADER_HOME_PAGE,
    HEADER_NAME,
    HEADER_PROJECT_URL,
    HEADER_VERSION,
    METADATA_UNDECLARED,
    PROJECT_URL_HOME_LABELS,
)
from .context_archive import WheelArchive


class DeclaredMetadata(WheelArchive):
    """The wheel's METADATA headers, parsed once."""

    @cached_property
    def metadata_headers(self) -> email.message.Message | None:
        """Parsed METADATA headers, or None when missing/unparsable."""
        if self.dist_info is None:
            return None
        text = self.read_text(f"{self.dist_info}/METADATA")
        if text is None:
            return None
        try:
            return email.message_from_string(text)
        except Exception:
            return None

    def _homepage(self) -> str:
        """Where the wheel says it lives.

        `Home-page` is the older spelling; a modern wheel declares
        `Project-URL: Label, https://…` instead and may carry several,
        so the first recognised label wins.

        Returns:
            The URL, or "" when METADATA declares none.
        """
        home = self._header(HEADER_HOME_PAGE)
        if home:
            return home

        headers = self.metadata_headers
        if headers is None:
            return ""
        entries: dict[str, str] = {}
        for raw in headers.get_all(HEADER_PROJECT_URL) or []:
            label, separator, url = str(raw).partition(",")
            if separator:
                entries.setdefault(label.strip().lower(), url.strip())
        for label in PROJECT_URL_HOME_LABELS:
            if label in entries:
                return entries[label]
        return next(iter(entries.values()), "")

    def _header(self, name: str) -> str:
        """One METADATA header, as text.

        Args:
            name: The header name.

        Returns:
            Its value with surrounding whitespace removed, or "" when
            the header is absent or the wheel has no METADATA. Core
            metadata writes "UNKNOWN" for an undeclared field, which is
            not a value and is treated as absent.
        """
        headers = self.metadata_headers
        if headers is None:
            return ""
        value = str(headers.get(name) or "").strip()
        return "" if value.upper() == METADATA_UNDECLARED else value

    @cached_property
    def declared_name(self) -> str | None:
        """The Name header from METADATA."""
        headers = self.metadata_headers
        return headers.get(HEADER_NAME) if headers else None

    @cached_property
    def declared_version(self) -> str | None:
        """The Version header from METADATA."""
        headers = self.metadata_headers
        return headers.get(HEADER_VERSION) if headers else None
