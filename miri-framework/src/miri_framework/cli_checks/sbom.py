"""Whether a document is a CycloneDX or SPDX SBOM for the release under test.

`remote` finds the document; this reads it. A JSON document must carry its
format's marker and list a component or package at the release's version.
"""

from __future__ import annotations

from typing import Final

from pydantic import Field, StrictStr

from ..foreign import Foreign

#: CycloneDX's JSON marker, and its XML namespace.
CYCLONEDX: Final[str] = "CycloneDX"
CYCLONEDX_XML_NAMESPACE: Final[str] = "cyclonedx.org/schema/bom"
#: How an SPDX document opens, in JSON and in tag-value form.
SPDX_PREFIX: Final[str] = "SPDX-"
SPDX_TAG_VALUE: Final[str] = "SPDXVersion: SPDX-"

NOT_AN_SBOM: Final[str] = "{where} is not a CycloneDX or SPDX document"
NOT_THIS_RELEASE: Final[str] = (
    "{where} lists no component at version {version}, so it does not "
    "describe the release under test"
)


class Component(Foreign):
    """A CycloneDX component, as far as a version and nested parts.

    Attributes:
        version: Its version, when it states one.
        components: The components inside it.
    """

    version: StrictStr | None = None
    components: tuple[Component, ...] = ()

    def versions(self) -> list[str | None]:
        """This component's version and those of every part inside it.

        Returns:
            The versions, outermost first.
        """
        found: list[str | None] = [self.version]
        for part in self.components:
            found.extend(part.versions())
        return found


class CycloneDxMetadata(Foreign):
    """CycloneDX's `metadata`, as far as the component it describes.

    Attributes:
        component: The thing the document is about, when it says.
    """

    component: Component | None = None


class SpdxPackage(Foreign):
    """An SPDX package, as far as its version.

    Attributes:
        version_info: Its version, when it states one.
    """

    version_info: StrictStr | None = Field(default=None, alias="versionInfo")


class SbomDocument(Foreign):
    """The slice of a CycloneDX or SPDX JSON document the check reads.

    Attributes:
        bom_format: CycloneDX's format marker.
        spdx_version: SPDX's version marker.
        metadata: CycloneDX's metadata.
        components: CycloneDX's component list.
        packages: SPDX's package list.
    """

    bom_format: StrictStr | None = Field(default=None, alias="bomFormat")
    spdx_version: StrictStr | None = Field(default=None, alias="spdxVersion")
    metadata: CycloneDxMetadata = Field(default_factory=CycloneDxMetadata)
    components: tuple[Component, ...] = ()
    packages: tuple[SpdxPackage, ...] = ()

    def is_sbom(self) -> bool:
        """Whether the document says it is CycloneDX or SPDX.

        Returns:
            True for either format's marker.
        """
        spdx = (self.spdx_version or "").startswith(SPDX_PREFIX)
        return self.bom_format == CYCLONEDX or spdx

    def versions(self) -> list[str | None]:
        """Every version the document gives a component or package.

        Returns:
            The versions.
        """
        found: list[str | None] = []
        if self.metadata.component is not None:
            found.extend(self.metadata.component.versions())
        for component in self.components:
            found.extend(component.versions())
        found.extend(package.version_info for package in self.packages)
        return found


def sbom_problems(content: bytes, version: str, where: str) -> list[str]:
    """What keeps a document from being this release's SBOM.

    A JSON document must carry CycloneDX's or SPDX's marker and list a
    component or package at the release's version. CycloneDX XML and SPDX
    tag-value are recognised by their markers, and their version is
    looked for as text, which is a weaker test than the JSON one.

    Args:
        content: The bytes found.
        version: The release under test, from `identity.version`.
        where: The URL or path, for the messages.

    Returns:
        The problems; empty when the document is the release's SBOM.
    """
    text = content.decode("utf-8", "replace")
    document = SbomDocument.parse(text)
    if document is not None:
        if not document.is_sbom():
            return [NOT_AN_SBOM.format(where=where)]
        if version not in document.versions():
            return [NOT_THIS_RELEASE.format(where=where, version=version)]
        return []
    if CYCLONEDX_XML_NAMESPACE not in text and SPDX_TAG_VALUE not in text:
        return [NOT_AN_SBOM.format(where=where)]
    if version not in text:
        return [NOT_THIS_RELEASE.format(where=where, version=version)]
    return []
