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

import difflib
import reprlib
import tomllib
from collections.abc import Mapping
from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict, Field, JsonValue, ValidationError
from pydantic_core import ErrorDetails

from miri_framework.foreign import (
    ERROR_INPUT,
    ERROR_LOCATION,
    ERROR_MESSAGE,
    ERROR_TYPE,
)

from ..constants.files import FILE_PYPROJECT_TOML
from .json_types import JsonObject

# [project.urls] keys that name a repository or a security policy.
REPOSITORY_URL_KEYS: Final[tuple[str, ...]] = ("repository", "source", "code")
SECURITY_URL_KEYS: Final[tuple[str, ...]] = ("security",)

#: The trove classifier a distribution carries when no index may accept
#: it. Compared lower-cased, because a classifier is matched exactly by
#: PyPI but written by hand here.
CLASSIFIER_PRIVATE: Final[str] = "private :: do not upload"

#: How alike an unknown key and a real one must be before we name the
#: real one as the likely intent. `difflib`'s own default is 0.6, which
#: pairs `vex` with `registry`; at this ratio a near miss is a
#: transposition, a case change or a character or two, which is what a
#: typo looks like, and anything further apart is reported as simply
#: unrecognised rather than guessed at.
NEAR_MISS_RATIO: Final[float] = 0.72

#: Suggest one correction, not a ranked list. A key is misspelled in one
#: way, and offering three candidates reads as a tool that does not know
#: either.
NEAR_MISS_LIMIT: Final[int] = 1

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
_LIFECYCLE: Final[str] = "lifecycle"
_CHANGELOG: Final[str] = "changelog"
_SETUPTOOLS: Final[str] = "setuptools"
_PACKAGE_DATA: Final[str] = "package-data"

#: What a `[tool.miri]` key must hold, by the type of pydantic's error. An
#: error of any other type is reported in pydantic's own sentence.
_EXPECTED: Final[Mapping[str, str]] = {
    "string_type": "text",
    "bool_type": "true or false",
    "bool_parsing": "true or false",
    "tuple_type": "a list",
    "dict_type": "a table",
    "model_type": "a table",
}


class MiriTableError(ValueError):
    """A `[tool.miri]` value has the wrong type, and the message names it."""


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

        Returns:
            The URL, or None when the table names none.
        """
        return _url_named(self.urls, REPOSITORY_URL_KEYS)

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


class UnknownKey(BaseModel):
    """A key one of our tables accepted but does not read.

    Both tables accept unknown keys, and nothing read them, so a
    producer who wrote `Purl` got silence and a `pkg:pypi/...` purl in
    their `lifecycle.json`. That is `[tool.miri.lifecycle]`'s own
    failure mode arriving one keystroke over: it exists so a producer
    can stop asserting PyPI defaults nobody declared, and a swallowed
    key reinstates exactly those defaults while the producer believes
    they have said otherwise. Misspelling the table name — `lifecyle` —
    is the same defect one level up and strictly worse, because the
    whole table goes missing rather than one field of it.

    Reported rather than refused. A key the standard adds before we
    support it is also unknown here, and failing the build of a producer
    who declared it early would punish the same honesty this table is
    for. See `standards-contribution/lifecycle-outside-a-registry.md`.

    Attributes:
        table: The dotted table the key was written in, for the message.
        name: The key as the file spelled it.
        did_you_mean: The defined key it most likely meant, or empty
            when nothing is close enough to guess at.
    """

    model_config = ConfigDict(frozen=True)

    table: str = Field(default="")
    name: str = Field(default="")
    did_you_mean: str = Field(default="")

    def message(self) -> str:
        """What to tell the person who wrote it.

        Returns:
            One sentence naming the key, and the correction when there
            is one worth offering.
        """
        where = f"[{self.table}] {self.name} is not a key miri reads"
        if not self.did_you_mean:
            return f"{where} and was ignored"
        return f"{where} and was ignored: did you mean {self.did_you_mean}?"


def _unknown_keys(
    model: BaseModel, table: str, *, near_misses_only: bool
) -> tuple[UnknownKey, ...]:
    """The keys a table accepted without defining them.

    Args:
        model: The parsed table.
        table: Its dotted path, for the message.
        near_misses_only: True to report only keys that look like a
            misspelling of a defined one. `[tool.miri]` is a user's
            config table where a foreign key is legitimate, so only a
            near miss there is evidence of a mistake; every key of
            `[tool.miri.lifecycle]` is fixed by the lifecycle spec, so
            anything unrecognised in it is worth saying.

    Returns:
        One record per reportable key, in the order the file wrote them.
    """
    defined = list(type(model).model_fields)
    found = []
    for written in model.model_extra or {}:
        near = difflib.get_close_matches(
            written.lower(), defined, n=NEAR_MISS_LIMIT, cutoff=NEAR_MISS_RATIO
        )
        if near_misses_only and not near:
            continue
        found.append(
            UnknownKey(
                table=table,
                name=written,
                did_you_mean=next(iter(near), ""),
            )
        )
    return tuple(found)


class LifecycleTable(BaseModel):
    """The `[tool.miri.lifecycle]` table.

    `lifecycle.json` used to be written entirely from open-source
    defaults: a PyPI purl, `distribution: "open-source"`, the public
    PyPI index as the registry, public OSV as an authoritative advisory
    source, and the PyPI JSON API as the update check. Nothing in the
    project said any of that, and for a wheel that is never published to
    PyPI every one of those claims is false. The lifecycle MUSTs then
    passed on them, which is the worst direction for a conformance tool
    to be wrong in: it rewarded a statement nobody made.

    miri-py's own wheel claimed `pkg:pypi/miri-py` with a PyPI update
    check while not being on PyPI, so this was not a defect only other
    projects could hit.

    The builder already took every one of these as a parameter. The
    generator simply never passed them, so this table is the missing
    half rather than a new mechanism.

    Attributes:
        distribution: "open-source" or "private". Private suppresses
            the public defaults instead of asserting them.
        purl: The package URL to declare. The builder hard-coded
            `pkg:pypi/` for every artifact, so the one field this table
            exists to stop overclaiming in was the one it could not
            reach: a package shipped as release assets still asserted a
            PyPI purl. Left unset, the PyPI default still applies.
        registry: The index the artifact is actually published to.
        advisory_sources: Where vulnerabilities for it are published.
        update_check: How a consumer learns a newer version exists.
        vex: URL of a VEX document, when one exists.
        artifact_kind: `library` or `tool` (lifecycle-v1, 0.10.0). A tool
            is excluded from the five checks that judge an import API.
    """

    # `extra="allow"` is load-bearing rather than lax: `ignore` drops an
    # unknown key before `model_extra` sees it, and `unknown_keys` could
    # then not report the misspelling that `forbid` would have refused
    # outright. Accepting the key and naming it is what lets a typo be
    # caught without failing a producer who declared a standard key we
    # do not support yet.
    model_config = ConfigDict(frozen=True, extra="allow")

    distribution: str | None = Field(default=None)
    purl: str | None = Field(default=None)
    registry: str | None = Field(default=None)
    advisory_sources: tuple[JsonObject, ...] | None = Field(default=None)
    update_check: JsonObject | None = Field(default=None)
    vex: str | None = Field(default=None)
    artifact_kind: str | None = Field(default=None)

    def unknown_keys(self) -> tuple[UnknownKey, ...]:
        """The keys this table accepted but does not define.

        Every key here is fixed by the Lifecycle and Security Metadata
        specification, so anything unrecognised is reported whether or
        not it resembles one of ours.

        Returns:
            One record per unrecognised key, in the order the file wrote
            them, each carrying the defined key it most likely meant.
        """
        return _unknown_keys(self, f"tool.{_MIRI}.{_LIFECYCLE}", near_misses_only=False)


class ChangelogTable(BaseModel):
    """The `[tool.miri.changelog]` table.

    Attributes:
        source: The changelog-v1 file the project keeps, relative to its
            root. Required, so a misspelled key is an error.
    """

    model_config = ConfigDict(frozen=True)

    source: str


class MiriTable(BaseModel):
    """The `[tool.miri]` table, as this codebase reads it.

    Was `JsonObject | None`, justified as "left as raw JSON
    because its required fields are declared elsewhere and checked by
    name" — but those fields are `REQUIRED_MIRI_FIELDS`, a fixed pair
    this package declares, so the shape was known here too and stated
    nowhere.

    `extra="allow"` because `[tool.miri]` is a user's config table and a
    key we do not read must not be a reason to drop their file.
    `model_fields_set` tells declared from defaulted, the same way
    `ProjectTable` does — a field left out is missing, and a field set
    to a falsey value is not.

    Attributes:
        enabled: Whether the project opts in.
        version: Which MIRI version it declares.
    """

    model_config = ConfigDict(frozen=True, extra="allow")

    enabled: bool | None = Field(default=None)
    version: str | None = Field(default=None)
    lifecycle: LifecycleTable | None = Field(default=None)
    changelog: ChangelogTable | None = Field(default=None)
    #: Source paths the generated metadata does not describe, as globs
    #: relative to the package directory. A generated client layer is
    #: source, is not tests and is not the CLI, so every built-in rule
    #: admits it; without a way to say otherwise its hundreds of modules
    #: flood `api_index` and a schema rename reads as a removed public
    #: interface.
    exclude: tuple[str, ...] = Field(default=())

    def unknown_keys(self) -> tuple[UnknownKey, ...]:
        """Keys here that look like a misspelling of one we read.

        Only near misses, because `extra="allow"` on this table is
        deliberate — a key we do not read must not cost a producer their
        file — so an unrecognised key is not by itself evidence of
        anything. `lifecyle` is: it silently drops the whole lifecycle
        table and reinstates every PyPI default the producer wrote it to
        replace.

        Returns:
            One record per near miss, in the order the file wrote them.
        """
        return _unknown_keys(self, f"tool.{_MIRI}", near_misses_only=True)

    def declares(self, field: str) -> bool:
        """Whether the file actually wrote this field.

        Args:
            field: The field name, declared or not.

        Returns:
            True when the table set it. A declared field holding a
            falsey value counts; a defaulted one does not.
        """
        if field in self.model_fields_set:
            return True
        return field in (self.model_extra or {})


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
        tool = _table(data.get(_TOOL)) or {}

        project, project_error = _validated(data.get(_PROJECT), PROJECT_TABLE_PATH)
        poetry, poetry_error = _validated(tool.get(_POETRY), POETRY_TABLE_PATH)

        return cls(
            project=project,
            poetry=poetry,
            miri=_miri_table(tool.get(_MIRI)),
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


def _table(value: JsonValue) -> JsonObject | None:
    """The table at one key, for every key a file may put anything under.

    Args:
        value: Whatever the file put there.

    Returns:
        The table, or None when the key is absent or holds something else.
        An empty table is a table.
    """
    return value if isinstance(value, dict) else None


def _package_data(setuptools: JsonValue) -> dict[str, tuple[str, ...]]:
    """The `[tool.setuptools.package-data]` table.

    Args:
        setuptools: Whatever the file put at `[tool.setuptools]`.

    Returns:
        Package name to its glob patterns, dropping any entry that is
        not a list of strings.
    """
    declared = _table((_table(setuptools) or {}).get(_PACKAGE_DATA)) or {}
    return {
        package: tuple(item for item in patterns if isinstance(item, str))
        for package, patterns in declared.items()
        if isinstance(patterns, list)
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
    table = _table(value)
    if table is None:
        return None, ""
    try:
        return ProjectTable.model_validate(table), ""
    except ValidationError as error:
        return None, f"[{path}]: {error}"


def _miri_table(value: JsonValue) -> MiriTable | None:
    """The `[tool.miri]` table.

    Args:
        value: Whatever the file put there.

    Returns:
        The table, or None when the file has none.

    Raises:
        MiriTableError: When a value in it has the wrong type.
    """
    table = _table(value)
    if table is None:
        return None
    try:
        return MiriTable.model_validate(table)
    except ValidationError as error:
        problems = "; ".join(_wrong_type(detail) for detail in error.errors())
        raise MiriTableError(f"{FILE_PYPROJECT_TOML}: {problems}") from error


def _wrong_type(detail: ErrorDetails) -> str:
    """One `[tool.miri]` value of the wrong type, in plain words.

    Args:
        detail: What pydantic found.

    Returns:
        The table, the key, what it must hold and what it holds.
    """
    parts = [str(part) for part in detail[ERROR_LOCATION]]
    table = f"tool.{_MIRI}"
    if parts[0] in (_LIFECYCLE, _CHANGELOG) and len(parts) > 1:
        table = f"{table}.{parts.pop(0)}"
    where = f"[{table}] {'.'.join(parts)}"
    expected = _EXPECTED.get(detail[ERROR_TYPE])
    if expected is None:
        return f"{where}: {detail[ERROR_MESSAGE]}"
    return f"{where} must be {expected}, not {reprlib.repr(detail[ERROR_INPUT])}"
