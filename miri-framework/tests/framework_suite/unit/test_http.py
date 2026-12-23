"""The fetcher refuses to be steered by the URLs a package declares.

Moved with `http_fetch` from the network checks' tests, then from miri's
`core` into the framework, where the cli family's SBOM rule fetches too.
"""

import pytest

from miri_framework.http import github_token


@pytest.mark.unit
class TestFetchSchemeValidation:
    """Metadata-supplied URLs must never open local files."""

    def test_file_scheme_rejected(self):
        """A file:// URL is refused without touching the filesystem."""
        from miri_framework.http import http_fetch

        result = http_fetch("file:///etc/passwd")
        assert result.status == 0
        assert result.body == ""


@pytest.mark.unit
class TestFetchSsrfHardening:
    """Package-declared URLs cannot steer the fetcher at internal targets."""

    def test_plain_http_is_refused(self):
        """Security-signal URLs must be https; http is refused outright."""
        from miri_framework.http import http_fetch

        result = http_fetch("http://pypi.org/simple/example/")
        assert result.status == 0

    def test_private_address_is_refused(self, monkeypatch):
        """Hosts resolving into RFC 1918 space are refused."""
        from miri_framework import http as net

        monkeypatch.setattr(net, "_resolve_addresses", lambda host: ["10.0.0.7"])
        reason = net._unsafe_url_reason("https://internal.example/")
        assert reason is not None and "non-public" in reason

    def test_metadata_endpoint_is_refused(self, monkeypatch):
        """The cloud metadata address (link-local) is refused."""
        from miri_framework import http as net

        monkeypatch.setattr(net, "_resolve_addresses", lambda host: ["169.254.169.254"])
        assert net._unsafe_url_reason("https://metadata.example/") is not None

    def test_loopback_is_refused(self, monkeypatch):
        """localhost cannot be reached through declared URLs."""
        from miri_framework import http as net

        monkeypatch.setattr(net, "_resolve_addresses", lambda host: ["127.0.0.1"])
        assert net._unsafe_url_reason("https://localhost/") is not None

    def test_public_address_passes(self, monkeypatch):
        """A host resolving only to public space is fetchable."""
        from miri_framework import http as net

        monkeypatch.setattr(net, "_resolve_addresses", lambda host: ["151.101.0.223"])
        assert net._unsafe_url_reason("https://pypi.org/") is None

    def test_unresolvable_host_is_refused(self, monkeypatch):
        """A host that does not resolve is refused, not attempted."""
        from miri_framework import http as net

        def _fail(host):
            raise OSError("resolution failed")

        monkeypatch.setattr(net, "_resolve_addresses", _fail)
        assert net._unsafe_url_reason("https://nope.invalid/") is not None

    def test_redirect_to_private_target_raises(self, monkeypatch):
        """A redirect hop into private space is refused mid-flight."""
        from miri_framework import http as net

        monkeypatch.setattr(net, "_resolve_addresses", lambda host: ["192.168.1.5"])
        handler = net._ValidatedRedirectHandler()
        with pytest.raises(net.UnsafeFetchUrl, match="refused"):
            handler.redirect_request(
                None, None, 302, "Found", {}, "https://internal.example/loot"
            )


class _Response:
    """A stand-in for urllib's response: a status and a body to read.

    Attributes:
        status: The HTTP status.
        body: What `read` returns.
    """

    def __init__(self, body: bytes) -> None:
        self.status = 200
        self.body = body

    def __enter__(self) -> "_Response":
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def read(self, limit: int) -> bytes:
        """The body, cut at `limit`.

        Args:
            limit: The most bytes to return.

        Returns:
            The bytes.
        """
        return self.body[:limit]


@pytest.mark.unit
class TestBearerToken:
    """A release token reaches the host it was sent to, and no other."""

    def _capture(self, monkeypatch, body: bytes = b"{}") -> list:
        """Replace the opener with one that records each request.

        Args:
            monkeypatch: pytest's monkeypatch.
            body: What every request answers.

        Returns:
            The list the requests are appended to.
        """
        from miri_framework import http as net

        seen: list = []

        class _Opener:
            def open(self, request, timeout):
                seen.append(request)
                return _Response(body)

        monkeypatch.setattr(net, "_resolve_addresses", lambda host: ["140.82.112.6"])
        monkeypatch.setattr(net, "_OPENER", _Opener())
        return seen

    def test_the_token_is_an_unredirected_header(self, monkeypatch):
        """Sent with the request, kept off any request a redirect makes."""
        from miri_framework.http import http_fetch

        seen = self._capture(monkeypatch)
        http_fetch(
            "https://api.github.com/repos/o/r/releases/latest", bearer_token="t0k"
        )

        request = seen[0]
        assert request.unredirected_hdrs == {"Authorization": "Bearer t0k"}
        assert "Authorization" not in request.headers

    def test_no_token_sends_no_authorization(self, monkeypatch):
        """Without a token the request carries no Authorization at all."""
        from miri_framework.http import http_fetch

        seen = self._capture(monkeypatch)
        http_fetch("https://api.github.com/repos/o/r/releases/latest")

        assert not seen[0].has_header("Authorization")

    def test_a_redirect_leaves_the_token_behind(self, monkeypatch):
        """The request urllib builds for a redirect has no Authorization."""
        import urllib.request

        from miri_framework import http as net

        monkeypatch.setattr(net, "_resolve_addresses", lambda host: ["185.199.108.133"])
        original = urllib.request.Request(
            "https://api.github.com/repos/o/r/releases/assets/1"
        )
        original.add_unredirected_header("Authorization", "Bearer t0k")

        followed = net._ValidatedRedirectHandler().redirect_request(
            original, None, 302, "Found", {}, "https://objects.githubusercontent.com/x"
        )

        assert followed is not None
        assert not followed.has_header("Authorization")

    def test_bytes_come_back_as_bytes(self, monkeypatch):
        """A binary body is returned whole, not decoded as text."""
        from miri_framework.http import http_fetch_bytes

        self._capture(monkeypatch, body=b"PK\x05\x06" + b"\x00" * 18)
        result = http_fetch_bytes("https://api.github.com/repos/o/r/releases/assets/1")

        assert result.ok()
        assert result.content.startswith(b"PK")


@pytest.mark.unit
class TestGitHubToken:
    """The token comes from GH_TOKEN, then GITHUB_TOKEN."""

    def test_gh_token_comes_first(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """The GitHub CLI's variable wins over the Actions one."""
        monkeypatch.setenv("GH_TOKEN", "from-gh")
        monkeypatch.setenv("GITHUB_TOKEN", "from-actions")

        assert github_token() == "from-gh"

    def test_github_token_when_gh_token_is_empty(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """An empty variable counts as unset."""
        monkeypatch.setenv("GH_TOKEN", "")
        monkeypatch.setenv("GITHUB_TOKEN", "from-actions")

        assert github_token() == "from-actions"

    def test_none_without_either(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """No variable, no token."""
        monkeypatch.delenv("GH_TOKEN", raising=False)
        monkeypatch.delenv("GITHUB_TOKEN", raising=False)

        assert github_token() is None
