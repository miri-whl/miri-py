"""CLI command and option constants."""

from enum import StrEnum
from pathlib import Path
from typing import Final

from .files import ProjectDirectory

#: The folder `init`'s richer templates add for the metadata.
AGENT_METADATA_DIR: Final[str] = "agent-metadata"


# Template Types
class InitTemplate(StrEnum):
    """The project templates `miri init` can scaffold.

    These were three `Final[str]` constants used by nothing, while
    `cli/init.py` spelled the values out as literals at five sites — and
    inconsistently, `("advanced", "sdk")` at two and
    `["advanced", "sdk"]` at a third. A constant nothing references does
    not prevent a misspelling; only the type does.

    The "richer than basic" grouping is a property of the templates, so
    it is stated here once rather than re-derived at each call site.
    """

    BASIC = "basic"
    ADVANCED = "advanced"
    SDK = "sdk"

    def scaffolds_extras(self) -> bool:
        """Whether this template lays down the advanced extras.

        Returns:
            True for every template richer than `BASIC`.
        """
        return self is not InitTemplate.BASIC

    def directories(self, package_dir: Path) -> list[Path]:
        """The folders this template lays down in a package, in creation order.

        Args:
            package_dir: The package root.

        Returns:
            The folders: the basic four, then the extras for a richer
            template.
        """
        examples = package_dir / ProjectDirectory.EXAMPLES
        templates = package_dir / ProjectDirectory.TEMPLATES
        folders = [
            examples,
            examples / "use_cases",
            package_dir / ProjectDirectory.DOCS,
            templates,
        ]
        if self.scaffolds_extras():
            folders.extend(
                [
                    package_dir / AGENT_METADATA_DIR,
                    examples / "tutorials",
                    templates / "projects",
                ]
            )
        return folders

    @classmethod
    def of(cls, name: str) -> "InitTemplate":
        """The template a name selects, falling back to `BASIC`.

        `init` takes the name as a bare `str` from the CLI, so an
        unrecognised value has to resolve to something. It resolves to
        the least surprising template rather than raising, which is
        what the literal comparisons did implicitly.

        Args:
            name: The `--template` value.

        Returns:
            The matching template, or `BASIC`.
        """
        return next((t for t in cls if t.value == name), cls.BASIC)


# Environment opt-in for the --execute confirmation gate (non-interactive
# runs must consent explicitly; a stderr warning is not consent).
ENV_MIRI_EXECUTE: Final[str] = "MIRI_EXECUTE"
ENV_FLAG_ENABLED: Final[str] = "1"


# Where miri is actually distributed (D6, D17): wheels attached to the
# private repository's GitHub releases. Nothing is on PyPI, whose JSON
# page this pointed at and which answered 404.
SOURCE_REPOSITORY_URL: Final[str] = "https://github.com/miri-whl/miri-py"
#: The purl the describe schema names for direct distribution:
#: `pkg:generic` with a `repository_url` qualifier.
PURL_TEMPLATE: Final[str] = (
    "pkg:generic/miri-py@{version}?repository_url=" + SOURCE_REPOSITORY_URL
)
#: Each release's CycloneDX SBOM, which release.yml attaches beside the
#: wheel. A `pkg:generic` purl brings MIRI-CLI-024 into scope, and this is
#: how miri meets it.
SBOM_URL_TEMPLATE: Final[str] = (
    SOURCE_REPOSITORY_URL + "/releases/download/v{version}/miri_py-{version}.cdx.json"
)
#: The release manifest `--describe` declares and `check-update` reads.
#: The repository is private, so it answers only with a token.
LATEST_RELEASE_URL: Final[str] = (
    "https://api.github.com/repos/miri-whl/miri-py/releases/latest"
)
UPDATE_CHECK_TYPE_GITHUB_RELEASES: Final[str] = "github-releases"
#: The media type GitHub's REST API documents for its JSON responses.
GITHUB_API_ACCEPT: Final[str] = "application/vnd.github+json"
#: The API host; the release token is sent to URLs under it and no other.
GITHUB_API_ROOT: Final[str] = "https://api.github.com/"
#: What a release asset's API URL needs, to serve the file itself.
OCTET_STREAM: Final[str] = "application/octet-stream"
#: Where `check-update` looks for that token, in order: the GitHub CLI's
#: variable, then the one GitHub Actions provides.
RELEASE_TOKEN_VARIABLES: Final[tuple[str, ...]] = ("GH_TOKEN", "GITHUB_TOKEN")
#: miri's own advisories, as an OSV offline archive: release.yml zips the
#: records under `security/advisories/` and attaches the zip to each
#: release. The latest release's copy is the one that knows of advisories
#: against older versions. MIRI-CLI-023 asks a private tool for a source
#: besides public OSV, which has no records for it.
ADVISORY_ARCHIVE_NAME: Final[str] = "osv-advisories.zip"
ADVISORY_ARCHIVE_URL: Final[str] = (
    SOURCE_REPOSITORY_URL + "/releases/latest/download/" + ADVISORY_ARCHIVE_NAME
)
SECURITY_POLICY_URL: Final[str] = SOURCE_REPOSITORY_URL + "/blob/main/SECURITY.md"
