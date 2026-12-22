"""A purl's qualifiers are not part of its version.

The checks read purls with `^pkg:(type)/(path)@(version)$`, so
`pkg:generic/x@1.0?repository_url=...` had the version
`1.0?repository_url=...`, and a wheel that declared its channel the way
standard 0.10.0 asks failed MIRI-PY-019's version clause.
"""

from __future__ import annotations

import pytest

from miri_framework.purl import Purl

REPO = "https://github.com/acme/thing"


@pytest.mark.unit
class TestParse:
    """Each part lands in its own field."""

    def test_a_generic_purl_keeps_its_qualifier_out_of_the_version(self) -> None:
        """The case that failed: the version stops at the `?`."""
        purl = Purl.parse(f"pkg:generic/thing@1.2.0?repository_url={REPO}")

        assert purl is not None
        assert (purl.type, purl.name, purl.version) == ("generic", "thing", "1.2.0")
        assert purl.repository_url == REPO
        assert purl.is_direct

    def test_a_pypi_purl(self) -> None:
        """The common case reads as before."""
        purl = Purl.parse("pkg:pypi/miri-py@0.12.0")

        assert purl is not None
        assert (purl.type, purl.name, purl.version) == ("pypi", "miri-py", "0.12.0")
        assert purl.qualifiers == {}
        assert not purl.is_generic

    def test_namespace_qualifiers_and_subpath(self) -> None:
        """A namespace, several qualifiers and a subpath all separate."""
        purl = Purl.parse(
            "pkg:generic/acme/thing@3.2?repository_url=https%3A%2F%2Fx.example"
            "&checksum=sha256:ab#bin/thing"
        )

        assert purl is not None
        assert (purl.namespace, purl.name, purl.version) == ("acme", "thing", "3.2")
        assert purl.repository_url == "https://x.example"
        assert purl.qualifiers["checksum"] == "sha256:ab"
        assert purl.subpath == "bin/thing"

    def test_generic_without_a_repository_is_not_direct(self) -> None:
        """No `repository_url` names no channel (MIRI-PY-019, 0.10.0)."""
        purl = Purl.parse("pkg:generic/thing@1.0")

        assert purl is not None
        assert purl.is_generic
        assert not purl.is_direct

    @pytest.mark.parametrize(
        "text",
        [
            "thing@1.0",
            "pkg:/thing@1.0",
            "pkg:pypi/thing",
            "pkg:pypi/thing@",
            "pkg:Pypi/x@1",
        ],
        ids=["no-scheme", "no-type", "no-version", "empty-version", "upper-type"],
    )
    def test_not_a_versioned_purl(self, text: str) -> None:
        """What the schema's pattern refuses, this refuses."""
        assert Purl.parse(text) is None
