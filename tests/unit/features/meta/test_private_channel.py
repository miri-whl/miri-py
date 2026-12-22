"""`check-update` reads a private repository's releases with a token it sends nowhere else.

miri is distributed through the private miri-whl/miri-py repository's
GitHub releases (D6, D17), so its release manifest and its advisory
archive answer only with a token. These pin where the token comes from and
which hosts it may reach.
"""

import io
import json
import zipfile
from http import HTTPStatus

import pytest

from miri_framework.cli.describe import AdvisorySource
from miri_framework.cli.distribution import GitHubAsset, GitHubRelease
from miri_py.core import http
from miri_py.core.lifecycle import AdvisorySourceKind
from miri_py.features.meta.service import update

ARCHIVE = "osv-advisories.zip"
#: A value planted in the environment, to see where it is sent.
PLANTED = "t0k"
LOCAL = AdvisorySource(
    type=AdvisorySourceKind.OSV_LOCAL,
    ecosystem=None,
    url=f"https://github.com/miri-whl/miri-py/releases/latest/download/{ARCHIVE}",
)


def release_with(url: str) -> GitHubRelease:
    """A latest release whose advisory archive is served at `url`.

    Args:
        url: Where the archive's bytes are.

    Returns:
        The release.
    """
    return GitHubRelease(tag_name="v9.9.9", assets=[GitHubAsset(name=ARCHIVE, url=url)])


def empty_archive() -> bytes:
    """An archive holding no records.

    Returns:
        The zip's bytes.
    """
    bundle = io.BytesIO()
    zipfile.ZipFile(bundle, "w").close()
    return bundle.getvalue()


@pytest.mark.unit
class TestReleaseToken:
    """The token comes from GH_TOKEN, then GITHUB_TOKEN."""

    def test_gh_token_comes_first(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """The GitHub CLI's variable wins over the Actions one."""
        monkeypatch.setenv("GH_TOKEN", "from-gh")
        monkeypatch.setenv("GITHUB_TOKEN", "from-actions")

        assert update.release_token() == "from-gh"

    def test_github_token_when_gh_token_is_empty(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """An empty variable counts as unset."""
        monkeypatch.setenv("GH_TOKEN", "")
        monkeypatch.setenv("GITHUB_TOKEN", "from-actions")

        assert update.release_token() == "from-actions"

    def test_none_without_either(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """No variable, no token."""
        monkeypatch.delenv("GH_TOKEN", raising=False)
        monkeypatch.delenv("GITHUB_TOKEN", raising=False)

        assert update.release_token() is None


@pytest.mark.unit
class TestArchiveToken:
    """The archive's download carries the token only to the API host."""

    def _fetches(self, monkeypatch: pytest.MonkeyPatch) -> list[dict[str, object]]:
        """Record each archive download and answer it with an empty archive.

        Args:
            monkeypatch: pytest's monkeypatch.

        Returns:
            The list each download's arguments are appended to.
        """
        seen: list[dict[str, object]] = []

        def fetch(url: str, **kwargs: object) -> http.BinaryFetchResult:
            seen.append({"url": url, **kwargs})
            return http.BinaryFetchResult(status=HTTPStatus.OK, content=empty_archive())

        monkeypatch.setenv("GH_TOKEN", PLANTED)
        monkeypatch.setattr(http, "http_fetch_bytes", fetch)
        return seen

    def test_an_api_asset_gets_the_token(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """GitHub's asset URL is on the API host, where the token belongs."""
        seen = self._fetches(monkeypatch)
        release = release_with(
            "https://api.github.com/repos/miri-whl/miri-py/releases/assets/1"
        )

        assert update.covering_advisories("0.12.0", (LOCAL,), release) == ([], "")
        assert seen[0]["bearer_token"] == PLANTED
        assert seen[0]["accept"] == "application/octet-stream"

    def test_another_host_gets_no_token(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """An asset URL on any other host is fetched without the token."""
        seen = self._fetches(monkeypatch)
        release = release_with("https://objects.example.com/osv-advisories.zip")

        update.covering_advisories("0.12.0", (LOCAL,), release)

        assert seen[0]["bearer_token"] is None


@pytest.mark.unit
class TestArchiveMissing:
    """No archive to read is an unreachable source, never a clean answer."""

    def test_a_release_without_the_archive(self) -> None:
        """The latest release has no file by the declared name."""
        release = GitHubRelease(tag_name="v9.9.9")

        found, reason = update.covering_advisories("0.12.0", (LOCAL,), release)

        assert found == []
        assert "advisory source unreachable" in reason

    def test_no_release_at_all(self) -> None:
        """Without the release document there is nothing to look the archive up in."""
        found, reason = update.covering_advisories("0.12.0", (LOCAL,), None)

        assert found == []
        assert "advisory source unreachable" in reason

    def test_an_internal_endpoint_is_not_queried(self) -> None:
        """osv-internal has no shape miri knows, so it reads as unreachable."""
        internal = AdvisorySource(
            type=AdvisorySourceKind.OSV_INTERNAL,
            ecosystem=None,
            url="https://osv.internal/",
        )

        found, reason = update.covering_advisories("0.12.0", (internal,), None)

        assert found == []
        assert "advisory source unreachable" in reason


@pytest.mark.unit
def test_the_manifest_is_read_with_the_token(monkeypatch: pytest.MonkeyPatch) -> None:
    """check-update asks GitHub's API for the latest release, with the token."""
    seen: list[dict[str, object]] = []

    def fetch(url: str, **kwargs: object) -> http.FetchResult:
        seen.append({"url": url, **kwargs})
        return http.FetchResult(
            status=HTTPStatus.OK, body=json.dumps({"tag_name": "v9.9.9"})
        )

    monkeypatch.setenv("GH_TOKEN", PLANTED)
    monkeypatch.setattr(http, "http_fetch", fetch)

    comparison = update.check_update()

    assert (
        seen[0]["url"]
        == "https://api.github.com/repos/miri-whl/miri-py/releases/latest"
    )
    assert seen[0]["bearer_token"] == PLANTED
    assert comparison.payload.latest == "9.9.9"
    assert comparison.payload.update_available is True
