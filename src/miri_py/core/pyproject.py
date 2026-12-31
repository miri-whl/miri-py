"""Reading `pyproject.toml`, once.

Five modules parsed this file, each with its own probe chain and its own
idea of what a missing key means:

- `core/validator.py` — `document.get("tool")`, then `TOOL_MIRI in tools`.
- `core/package_layout.py` — `document.get("project")`, then `.get("name")`.
- `core/generation/package_facts.py` — `data.get("project")` and
  `data.get("tool", {}).get("poetry")`.
- `core/generator.py` — `data.get("project", {}).get("scripts", {})`.
- `core/version_manager.py` — `data["tool"]["poetry"]["version"]` and
  `data["project"]["version"]`, each behind an `in` chain.
- `linter/linting/detection.py` — `data.get("project", {})`, behind an
  `import tomli` fallback that cannot run on a Python this project
  supports.

Six spellings of the same two tables, and a key renamed upstream would
have had to be found six times. The file is a boundary — arbitrary TOML
written by someone else — so it is parsed once, here, into a model that
declares the slice this codebase actually reads.

A pyproject that is absent, unreadable or not valid TOML yields None,
because a project without one is a valid input. An identity table that is
present but malformed is dropped with its reason recorded in `malformed`,
so one bad table does not cost the other.

`[tool.miri]` is the one table that raises (`MiriTableError`). Dropping a
value from it would write the open-source defaults its producer meant to
replace, so a value of the wrong type stops the run and names its key.
"""

from __future__ import annotations

import tomllib
from collections.abc import Mapping
from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict, Field, JsonValue, ValidationError

from miri_framework.foreign import Foreign, as_object

from ..constants.files import FILE_PYPROJECT_TOML
from .json_types import JsonObject
from .miri_table import (
    ChangelogTable,
    LifecycleTable,
    MiriTable,
    MiriTableError,
    UnknownKey,
)

#: The `[tool.miri]` models live in `miri_table`; they keep their old
#: import path here.
__all__ = [
    "ChangelogTable",
    "DeclaredVersion",
    "LifecycleTable",
    "MiriTable",
    "MiriTableError",
    "ProjectTable",
    "PyprojectDocument",
    "UnknownKey",
]

# [project.urls] keys that name a repository or a security policy.
REPOSITORY_URL_KEYS: Final[tuple[str, ...]] = ("repository", "source", "code")
SECURITY_URL_KEYS: Final[tuple[str, ...]] = ("security",)

#: The trove classifier a distribution carries when no index may accept
#: it. Compared lower-cased, because a classifier is matched exactly by
#: PyPI but written by hand here.
CLASSIFIER_PRIVATE: Final[str] = "private :: do not upload"

# Where each identity table sits in the file, for a report that has to
# say where it read a version from.
PROJECT_TABLE_PATH: Final[str] = "project"
POETRY_TABLE_PATH: Final[str] = "tool.poetry"
VERSION_KEY: Final[str] = "version"

# The two table names this module knows how to reach.
_PROJECT: Final[str] = "project"
_TOOL: Final[str] = "tool"
_POETRY: Final[str] = "poetry"
_MIRI: Final[str] = "miri"
_SETUPTOOLS: Final[str] = "setuptools"
_PACKAGE_DATA: Final[str] = "package-data"


def _url_named(urls: Mapping[str, str], wanted: tuple[str, ...]) -> str | None:
    """The first [project.urls] entry whose key names one of `wanted`.

    Args:
        urls: The project's URL table.
        wanted: Lowercase substrings to look for in the keys.

    Returns:
        The URL, or None when no key matches. Keys are considered in
        sorted order so two runs over the same table agree on which
        entry wins when several match.
    """
    for key in sorted(urls):
        if any(term in key.lower() for term in wanted):
            return urls[key]
    return None


class ProjectTable(BaseModel):
    """One declaration table — `[project]` or `[tool.poetry]`.

    The slice of it this codebase reads. Unknown keys are ignored rather
    than allowed through: nothing downstream reads them, and
    `model_fields_set` is used to tell "not declared" from "declared
    empty", which only works when the field set is the declaration.

    Attributes:
        name: The distribution name.
        version: The declared version.
        description: One-line summary.
        urls: The table's URL entries. A URL table maps a name to a
            URL, so it is typed that way; a pyproject that puts a
            non-string here fails validation at the boundary, which is
            where a malformed file should be caught rather than being
            carried as `object` and re-checked at every read.
        repository: Poetry's own key for the repository, which it keeps
            outside `urls`.
        scripts: `[project.scripts]`, mapping a console-script name to
            its `module:function` target.
        classifiers: The declared trove classifiers. Read for one of
            them: `Private :: Do Not Upload` is how a distribution says
            an index must refuse it, and it is the only machine-readable
            statement of that a project makes without adopting anything
            of ours.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    name: str = Field(default="")
    version: str = Field(default="")
    description: str | None = Field(default=None)
    urls: dict[str, str] = Field(default_factory=dict)
    repository: str = Field(default="")
    scripts: dict[str, str] = Field(default_factory=dict)
    classifiers: tuple[str, ...] = Field(default=())

    def declares_identity(self) -> bool:
        """Whether this table names both a package and a version.

        Returns:
            True when no later table could add anything to identity —
            the point the original loop broke at.
        """
        return bool(self.name and self.version)

    def forbids_upload(self) -> bool:
        """Whether this table says no index may accept the distribution.

        Returns:
            True when the classifiers carry `Private :: Do Not Upload`.
        """
        return any(
            classifier.strip().lower() == CLASSIFIER_PRIVATE
            for classifier in self.classifiers
        )

    def repository_url(self) -> str | None:
        """The repository this table points at.

        Poetry's `repository` key comes first: it says exactly what it
        is, and an entry in `urls` is only matched by its name.

        Returns:
            The URL, or None when the table names none.
        """
        return self.repository or _url_named(self.urls, REPOSITORY_URL_KEYS)

    def security_url(self) -> str | None:
        """The security policy this table points at.

        Returns:
            The URL, or None when the table names none.
        """
        return _url_named(self.urls, SECURITY_URL_KEYS)


class DeclaredVersion(BaseModel):
    """One version a pyproject states, and where it states it.

    Attributes:
        version: The version string.
        location: The dotted path it was read from, which is what a
            consistency report shows a reader.
    """

    model_config = ConfigDict(frozen=True)

    version: str = Field(default="")
    location: str = Field(default="")


class PyprojectDocument(BaseModel):
    """What one `pyproject.toml` declares.

    The two identity tables are flattened onto the document: this models
    what the file says, not how TOML nests it, and every reader wanted
    one of the two rather than the `tool` table itself.

    Attributes:
        project: The PEP 621 `[project]` table.
        poetry: The `[tool.poetry]` table.
        miri: The `[tool.miri]` table, or None when the file has none.
        package_data: `[tool.setuptools.package-data]`, mapping a
            package to its glob patterns. Entries whose value is not a
            list of patterns are dropped rather than failing the file,
            which is what the reader's `isinstance` guard did.
        malformed: One message per table that was present but did not
            validate. A malformed table is dropped rather than failing
            the file — the other table may still name the package.
    """

    model_config = ConfigDict(frozen=True)

    project: ProjectTable | None = Field(default=None)
    poetry: ProjectTable | None = Field(default=None)
    miri: MiriTable | None = Field(default=None)

    package_data: dict[str, tuple[str, ...]] = Field(default_factory=dict)
    malformed: tuple[str, ...] = Field(default=())

    @classmethod
    def read(cls, project_path: Path) -> PyprojectDocument | None:
        """The pyproject in a project directory.

        Args:
            project_path: The project root.

        Returns:
            The document, or None when the file is absent, unreadable,
            or not valid TOML.

        Raises:
            MiriTableError: When a `[tool.miri]` value has the wrong type.
        """
        path = project_path / FILE_PYPROJECT_TOML
        try:
            with path.open("rb") as handle:
                return cls._of(tomllib.load(handle))
        except (OSError, tomllib.TOMLDecodeError):
            return None

    @classmethod
    def parse(cls, content: str) -> PyprojectDocument | None:
        """A pyproject already read into memory.

        Args:
            content: The file's text.

        Returns:
            The document, or None when the text is not valid TOML.

        Raises:
            MiriTableError: When a `[tool.miri]` value has the wrong type.
        """
        try:
            return cls._of(tomllib.loads(content))
        except tomllib.TOMLDecodeError:
            return None

    @classmethod
    def _of(cls, data: JsonObject) -> PyprojectDocument:
        """Build the document from parsed TOML.

        Args:
            data: Whatever the file contained.

        Returns:
            The document. Each identity table is validated on its own so
            that one malformed table does not cost the other.

        Raises:
            MiriTableError: When a `[tool.miri]` value has the wrong type.
        """
        tool = as_object(data.get(_TOOL)) or {}
        miri = as_object(tool.get(_MIRI))

        project, project_error = _validated(data.get(_PROJECT), PROJECT_TABLE_PATH)
        poetry, poetry_error = _validated(tool.get(_POETRY), POETRY_TABLE_PATH)

        return cls(
            project=project,
            poetry=poetry,
            miri=MiriTable.parse(miri) if miri is not None else None,
            package_data=_package_data(tool.get(_SETUPTOOLS)),
            malformed=tuple(
                message for message in (project_error, poetry_error) if message
            ),
        )

    def identity_tables(self) -> tuple[ProjectTable, ...]:
        """The tables that can name the package, in precedence order.

        PEP 621 `[project]` first, then Poetry's `[tool.poetry]`.

        Returns:
            The tables the file actually declares.
        """
        return tuple(
            table for table in (self.project, self.poetry) if table is not None
        )

    def declared_name(self) -> str:
        """The distribution name this file declares.

        Returns:
            The name, or "" when neither table names one.
        """
        for table in self.identity_tables():
            if table.name:
                return table.name
        return ""

    def project_version(self) -> str:
        """The version `[project]` declares.

        Returns:
            The version, or "" when the file has no such table or it
            names none.
        """
        return self.project.version if self.project is not None else ""

    def forbids_upload(self) -> bool:
        """Whether the project says no public index may carry it.

        Returns:
            True when an identity table carries the
            `Private :: Do Not Upload` classifier, or
            `[tool.miri.lifecycle]` says the distribution is private.
        """
        if any(table.forbids_upload() for table in self.identity_tables()):
            return True
        return self.miri_settings().lifecycle_settings().is_private()

    def miri_settings(self) -> MiriTable:
        """What `[tool.miri]` declares.

        Returns:
            The table, or an empty one when the file has none.
            `declares_miri` tells the two apart.
        """
        return self.miri or MiriTable()

    def declared_versions(self) -> tuple[DeclaredVersion, ...]:
        """Every version this file states, with where it states it.

        Returns:
            One entry per table that declares a version.
        """
        return tuple(
            DeclaredVersion(version=table.version, location=f"{path}.{VERSION_KEY}")
            for table, path in (
                (self.project, PROJECT_TABLE_PATH),
                (self.poetry, POETRY_TABLE_PATH),
            )
            if table is not None and table.version
        )

    def console_scripts(self) -> Mapping[str, str]:
        """The `[project.scripts]` entry points.

        Returns:
            Script name to `module:function` target; empty when the file
            declares none.
        """
        return self.project.scripts if self.project is not None else {}

    def declares_miri(self) -> bool:
        """Whether the file carries a `[tool.miri]` section.

        Returns:
            True when the section is present, even if it is empty.
        """
        return self.miri is not None

    def missing_miri_fields(self, required: tuple[str, ...]) -> list[str]:
        """Which required `[tool.miri]` fields the file does not declare.

        Args:
            required: The field names the standard requires.

        Returns:
            The missing ones, in the order given. Every field is missing
            when the section itself is absent.
        """
        declared = self.miri
        if declared is None:
            return list(required)
        return [field for field in required if not declared.declares(field)]


class _SetuptoolsTable(Foreign):
    """The slice of `[tool.setuptools]` read here.

    Attributes:
        package_data: Package name to what it lists; an entry that is not
            a list is left out.
    """

    package_data: dict[str, tuple[JsonValue, ...]] = Field(
        default_factory=dict, alias=_PACKAGE_DATA
    )


def _package_data(setuptools: JsonValue) -> dict[str, tuple[str, ...]]:
    """The `[tool.setuptools.package-data]` table.

    Args:
        setuptools: Whatever the file put at `[tool.setuptools]`.

    Returns:
        Package name to its glob patterns, dropping any entry that is
        not a list of strings.
    """
    table = _SetuptoolsTable.read(setuptools)
    if table is None:
        return {}
    return {
        package: tuple(item for item in patterns if isinstance(item, str))
        for package, patterns in table.package_data.items()
    }


def _validated(value: JsonValue, path: str) -> tuple[ProjectTable | None, str]:
    """One identity table, validated on its own.

    Args:
        value: Whatever the file put at that path.
        path: The dotted path, for the message.

    Returns:
        (table, "") when it validates, (None, message) when it is
        present but malformed, and (None, "") when it is simply absent.
    """
    table = as_object(value)
    if table is None:
        return None, ""
    try:
        return ProjectTable.model_validate(table), ""
    except ValidationError as error:
        return None, f"[{path}]: {error}"
