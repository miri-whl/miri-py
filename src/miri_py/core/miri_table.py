"""The `[tool.miri]` table of a `pyproject.toml`, and what it says.

`core.pyproject` reads the file and hands this module the table. The
questions a reader asks of it are methods here: which keys are
misspelled, whether the distribution is private, where the changelog is
kept.

Every value is checked when the table is read. A value of the wrong type
raises `MiriTableError`: dropping it would write the open-source defaults
its producer meant to replace.
"""

from __future__ import annotations

import difflib
import reprlib
from collections.abc import Mapping
from typing import Final

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from pydantic_core import ErrorDetails

from miri_framework.foreign import (
    ERROR_INPUT,
    ERROR_LOCATION,
    ERROR_MESSAGE,
    ERROR_TYPE,
)

from ..constants.files import FILE_PYPROJECT_TOML
from .json_types import JsonObject

#: What `[tool.miri.lifecycle] distribution` says when the artifact is
#: not published to a public index.
PRIVATE_DISTRIBUTION: Final[str] = "private"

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

# The tables this module names in its messages.
_MIRI: Final[str] = "miri"
_LIFECYCLE: Final[str] = "lifecycle"
_CHANGELOG: Final[str] = "changelog"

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

    def is_private(self) -> bool:
        """Whether the project says it is not on a public index.

        Returns:
            True when `distribution` is "private".
        """
        return self.distribution == PRIVATE_DISTRIBUTION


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

    @classmethod
    def parse(cls, table: JsonObject) -> MiriTable:
        """Check a `[tool.miri]` table and read it.

        Args:
            table: The table, as the file wrote it.

        Returns:
            The table.

        Raises:
            MiriTableError: When a value in it has the wrong type.
        """
        try:
            return cls.model_validate(table)
        except ValidationError as error:
            problems = "; ".join(_wrong_type(detail) for detail in error.errors())
            raise MiriTableError(f"{FILE_PYPROJECT_TOML}: {problems}") from error

    def lifecycle_settings(self) -> LifecycleTable:
        """What `[tool.miri.lifecycle]` declares.

        Returns:
            The declared table, or an empty one, whose every field says
            "not declared".
        """
        return self.lifecycle or LifecycleTable()

    def changelog_source(self) -> str | None:
        """The changelog file the project keeps.

        Returns:
            Its path relative to the project root, or None when the
            project declares none.
        """
        return self.changelog.source if self.changelog is not None else None

    def misspellings(self) -> tuple[str, ...]:
        """Keys this table and its lifecycle table accepted but won't read.

        Returns:
            One message per key, this table's first; empty when every key
            is recognised.
        """
        ignored = self.unknown_keys() + self.lifecycle_settings().unknown_keys()
        return tuple(key.message() for key in ignored)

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
