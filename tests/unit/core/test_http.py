"""The fetcher refuses to be steered by the URLs a package declares.

Moved from the network checks' tests with `http_fetch`, which now lives in
`core/http.py` because `check-update` uses it too.
"""

import pytest


@pytest.mark.unit
class TestFetchSchemeValidation:
    """Metadata-supplied URLs must never open local files."""

    def test_file_scheme_rejected(self):
        """A file:// URL is refused without touching the filesystem."""
        from miri_py.core.http import http_fetch

        result = http_fetch("file:///etc/passwd")
        assert result.status == 0
        assert result.body == ""


@pytest.mark.unit
class TestFetchSsrfHardening:
    """Package-declared URLs cannot steer the fetcher at internal targets."""

    def test_plain_http_is_refused(self):
        """Security-signal URLs must be https; http is refused outright."""
        from miri_py.core.http import http_fetch

        result = http_fetch("http://pypi.org/simple/example/")
        assert result.status == 0

    def test_private_address_is_refused(self, monkeypatch):
        """Hosts resolving into RFC 1918 space are refused."""
        from miri_py.core import http as net

        monkeypatch.setattr(net, "_resolve_addresses", lambda host: ["10.0.0.7"])
        reason = net._unsafe_url_reason("https://internal.example/")
        assert reason is not None and "non-public" in reason

    def test_metadata_endpoint_is_refused(self, monkeypatch):
        """The cloud metadata address (link-local) is refused."""
        from miri_py.core import http as net

        monkeypatch.setattr(net, "_resolve_addresses", lambda host: ["169.254.169.254"])
        assert net._unsafe_url_reason("https://metadata.example/") is not None

    def test_loopback_is_refused(self, monkeypatch):
        """localhost cannot be reached through declared URLs."""
        from miri_py.core import http as net

        monkeypatch.setattr(net, "_resolve_addresses", lambda host: ["127.0.0.1"])
        assert net._unsafe_url_reason("https://localhost/") is not None

    def test_public_address_passes(self, monkeypatch):
        """A host resolving only to public space is fetchable."""
        from miri_py.core import http as net

        monkeypatch.setattr(net, "_resolve_addresses", lambda host: ["151.101.0.223"])
        assert net._unsafe_url_reason("https://pypi.org/") is None

    def test_unresolvable_host_is_refused(self, monkeypatch):
        """A host that does not resolve is refused, not attempted."""
        from miri_py.core import http as net

        def _fail(host):
            raise OSError("resolution failed")

        monkeypatch.setattr(net, "_resolve_addresses", _fail)
        assert net._unsafe_url_reason("https://nope.invalid/") is not None

    def test_redirect_to_private_target_raises(self, monkeypatch):
        """A redirect hop into private space is refused mid-flight."""
        from miri_py.core import http as net

        monkeypatch.setattr(net, "_resolve_addresses", lambda host: ["192.168.1.5"])
        handler = net._ValidatedRedirectHandler()
        with pytest.raises(net.UnsafeFetchUrl, match="refused"):
            handler.redirect_request(
                None, None, 302, "Found", {}, "https://internal.example/loot"
            )
