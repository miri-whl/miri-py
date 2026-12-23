"""Whether a document is a CycloneDX or SPDX SBOM for the release under test.

`remote` finds the document; this reads it. A JSON document must carry its
format's marker and list a component or package at the release's version.
"""

from __future__ import annotations

import json
from typing import Final

from pydantic import BaseModel, ConfigDict, Field, JsonValue, ValidationError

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


class Component(BaseModel):
    """A CycloneDX component, as far as a version and nested parts.

    Attributes:
        version: Its version, when it states one.
        components: The components inside it.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    version: JsonValue = None
    components: list[Component] = Field(default_factory=list)

    def versions(self) -> list[JsonValue]:
        """This component's version and those of every part inside it.

        Returns:
            The versions, outermost first.
        """
        found: list[JsonValue] = [self.version]
        for part in self.components:
            found.extend(part.versions())
        return found


class CycloneDxMetadata(BaseModel):
    """CycloneDX's `metadata`, as far as the component it describes.

    Attributes:
        component: The thing the document is about, when it says.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    component: Component | None = None


class SpdxPackage(BaseModel):
    """An SPDX package, as far as its version.

    Attributes:
        version_info: Its version, when it states one.
    """

    model_config = ConfigDict(frozen=True, extra="ignore", populate_by_name=True)

    version_info: JsonValue = Field(default=None, alias="versionInfo")


class SbomDocument(BaseModel):
    """The slice of a CycloneDX or SPDX JSON document the check reads.

    Attributes:
        bom_format: CycloneDX's format marker.
        spdx_version: SPDX's version marker.
        metadata: CycloneDX's metadata.
        components: CycloneDX's component list.
        packages: SPDX's package list.
    """

    model_config = ConfigDict(frozen=True, extra="ignore", populate_by_name=True)

    bom_format: JsonValue = Field(default=None, alias="bomFormat")
    spdx_version: JsonValue = Field(default=None, alias="spdxVersion")
    metadata: CycloneDxMetadata = Field(default_factory=CycloneDxMetadata)
    components: list[Component] = Field(default_factory=list)
    packages: list[SpdxPackage] = Field(default_factory=list)

    def is_sbom(self) -> bool:
        """Whether the document says it is CycloneDX or SPDX.

        Returns:
            True for either format's marker.
        """
        spdx = isinstance(self.spdx_version, str) and self.spdx_version.startswith(
            SPDX_PREFIX
        )
        return self.bom_format == CYCLONEDX or spdx

    def versions(self) -> list[JsonValue]:
        """Every version the document gives a component or package.

        Returns:
            The versions.
        """
        found: list[JsonValue] = []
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
    try:
        parsed = json.loads(text)
    except ValueError:
        parsed = None
    if isinstance(parsed, dict):
        try:
            document = SbomDocument.model_validate(parsed)
        except ValidationError:
            return [NOT_AN_SBOM.format(where=where)]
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
