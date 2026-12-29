"""
Changelog builder for MIRI Standard

Builds changelog.json from the file a project keeps in its repository and
names in `[tool.miri.changelog] source`. Nothing here writes a changelog
for a project: what a release changed is the producer's to say. What the
producer can't do by hand is stamp the build time, which every document in
the wheel must carry, so a hand-written file had to be edited before each
build.

The source may already describe the next release. A wheel's newest entry
must be the release the wheel is, so entries newer than the project's
version are left out, and a version with no entry is an error.
"""

from __future__ import annotations

import json
from importlib import resources
from pathlib import Path
from typing import Final

import jsonschema
from packaging.version import InvalidVersion, Version
from pydantic import BaseModel, ConfigDict

from miri_framework.documents import ShippedChangelog

from .....constants.files import PACKAGE_IMPORT_NAME, ProjectDirectory
from .....core.json_types import JsonObject
from .....core.pyproject import PyprojectDocument
from .....core.timestamps import utc_stamp

SCHEMA_CHANGELOG: Final[str] = "changelog-v1.json"
SETTING: Final[str] = "[tool.miri.changelog] source"
FIELD_RELEASES: Final[str] = "releases"
FIELD_GENERATED_AT: Final[str] = "generated_at"

ERROR_OUTSIDE: Final[str] = "{setting} {source!r} is outside the project"
ERROR_IS_THE_OUTPUT: Final[str] = (
    "{setting} {source!r} is the file generation writes; keep the source "
    "somewhere else, such as changelog.json beside pyproject.toml"
)
ERROR_UNREADABLE: Final[str] = "{setting} {source!r} cannot be read: {error}"
ERROR_NOT_AN_OBJECT: Final[str] = "{source} is not a JSON object"
ERROR_SCHEMA: Final[str] = "{source} is not a changelog-v1 document: {where}: {error}"
ERROR_BAD_VERSION: Final[str] = "{source}: version {version!r} is not PEP 440"
ERROR_ORDER: Final[str] = (
    "{source}: releases must run newest first, each version once; {later} "
    "comes after {earlier}"
)
ERROR_NO_ENTRY: Final[str] = (
    "{source} has no entry for {version}, the version being built; add one "
    "under releases"
)

REASON_COPIED: Final[str] = "copied from {source}, with this build's stamp"
REASON_LEFT_OUT: Final[str] = "; newer than {version} and left out: {releases}"


class ChangelogSourceError(ValueError):
    """The project's changelog can't be shipped, and the message says why."""


class ChangelogSource(BaseModel):
    """The changelog a project keeps, and where it keeps it.

    Attributes:
        path: The file.
        name: The path as the project declared it, for messages.
    """

    model_config = ConfigDict(frozen=True)

    path: Path
    name: str

    @classmethod
    def declared_in(cls, project_path: Path, target: Path) -> ChangelogSource | None:
        """The source `[tool.miri.changelog]` names.

        Args:
            project_path: The project root.
            target: The changelog.json generation would write.

        Returns:
            The source, or None when the project declares none.

        Raises:
            ChangelogSourceError: When the path leaves the project, or is
                the target. Copying a file over itself would drop the
                entries that are left out of the wheel.
        """
        document = PyprojectDocument.read(project_path)
        if document is None or document.miri is None:
            return None
        if document.miri.changelog is None:
            return None
        name = document.miri.changelog.source
        path = (project_path / name).resolve()
        if not path.is_relative_to(project_path.resolve()):
            raise ChangelogSourceError(
                ERROR_OUTSIDE.format(setting=SETTING, source=name)
            )
        if path == target.resolve():
            raise ChangelogSourceError(
                ERROR_IS_THE_OUTPUT.format(setting=SETTING, source=name)
            )
        return cls(path=path, name=name)

    def for_version(self, version: str) -> ChangelogForWheel:
        """Read the source and pick what a wheel of one version ships.

        Args:
            version: The project's version.

        Returns:
            The part of the changelog the wheel ships.

        Raises:
            ChangelogSourceError: When the file can't be read, doesn't
                match the schema, isn't ordered newest first, or has no
                entry for the version.
        """
        changelog = self._read()
        versions = [
            self._version(release.version or "") for release in changelog.releases
        ]
        for earlier, later in zip(versions, versions[1:], strict=False):
            if later >= earlier:
                raise ChangelogSourceError(
                    ERROR_ORDER.format(source=self.name, later=later, earlier=earlier)
                )
        wheel = self._version(version)
        if wheel not in versions:
            raise ChangelogSourceError(
                ERROR_NO_ENTRY.format(source=self.name, version=version)
            )
        newest = versions.index(wheel)
        return ChangelogForWheel(
            source=self.name,
            version=version,
            changelog=changelog,
            left_out=tuple(str(newer) for newer in versions[:newest]),
        )

    def _read(self) -> ShippedChangelog:
        """The source, checked against the schema.

        Returns:
            The changelog.

        Raises:
            ChangelogSourceError: When it can't be read or doesn't match.
        """
        try:
            text = self.path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as error:
            raise ChangelogSourceError(
                ERROR_UNREADABLE.format(setting=SETTING, source=self.name, error=error)
            ) from error
        changelog = ShippedChangelog.parse(text)
        if changelog is None:
            raise ChangelogSourceError(ERROR_NOT_AN_OBJECT.format(source=self.name))
        schemas = resources.files(PACKAGE_IMPORT_NAME) / ProjectDirectory.SCHEMAS
        schema = json.loads((schemas / SCHEMA_CHANGELOG).read_text(encoding="utf-8"))
        try:
            jsonschema.validate(changelog.as_written(), schema)
        except jsonschema.ValidationError as error:
            raise ChangelogSourceError(
                ERROR_SCHEMA.format(
                    source=self.name, where=error.json_path, error=error.message
                )
            ) from error
        return changelog

    def _version(self, text: str) -> Version:
        """One version, parsed.

        Args:
            text: The version as written.

        Returns:
            It.

        Raises:
            ChangelogSourceError: When it isn't PEP 440.
        """
        try:
            return Version(text)
        except InvalidVersion as error:
            raise ChangelogSourceError(
                ERROR_BAD_VERSION.format(source=self.name, version=text)
            ) from error


class ChangelogForWheel(BaseModel):
    """The changelog one wheel ships.

    Attributes:
        source: The source file, as the project declared it.
        version: The wheel's version.
        changelog: The whole source.
        left_out: The versions newer than the wheel, which it doesn't ship.
    """

    model_config = ConfigDict(frozen=True)

    source: str
    version: str
    changelog: ShippedChangelog
    left_out: tuple[str, ...] = ()

    def reason(self) -> str:
        """Why the document is in the plan, and what it leaves out.

        Returns:
            The plan's reason for it.
        """
        copied = REASON_COPIED.format(source=self.source)
        if not self.left_out:
            return copied
        return copied + REASON_LEFT_OUT.format(
            version=self.version, releases=", ".join(self.left_out)
        )

    def document(self) -> JsonObject:
        """The document to write, stamped with the build time.

        Returns:
            The source as written, without the releases left out.
        """
        shipped = self.changelog.releases[len(self.left_out) :]
        return self.changelog.as_written() | {
            FIELD_GENERATED_AT: utc_stamp(),
            FIELD_RELEASES: [release.as_written() for release in shipped],
        }
