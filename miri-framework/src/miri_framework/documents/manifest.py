"""`sdk-manifest.json` as a wheel ships it, read field by field.

The score engine judges this document, and it used to re-check its shape
at every read: is the document an object, is `api_index` an object, is
each entry an object, is `methods` a map or a list. This model does that
once. An entry or child that doesn't read is left out of its map and kept
by key (`Foreign`), and still counts as a name: a release that ships
`"Client": 3` still claims a `Client`.

The generator has its own model of this document (`SdkManifest`), and it
isn't reused here: its defaults fill what an author left out, and a check
has to see that it was left out.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Final

from pydantic import Field, JsonValue, StrictStr, field_validator

from ..constants import SURFACE_COVERAGE_DECLARED
from ..foreign import Foreign
from ..json_types import JsonObject

#: What joins a nested name to the name that reaches it.
QUALIFIED_NAME_SEPARATOR: Final[str] = "."
#: The key a list-form `methods` item carries its name under.
FIELD_NAME: Final[str] = "name"
#: The manifest's index, by its name in the document.
FIELD_API_INDEX: Final[str] = "api_index"


class Nesting(StrEnum):
    """The keys an api_index entry nests other entries under.

    All three are live. `key_methods` is the schema's name; `methods` is
    what generators wrote before 0.8.0 and what documents in the field
    still carry; `members` is 0.8.0's module entry, whose values are
    entries in their own right.
    """

    KEY_METHODS = "key_methods"
    METHODS = "methods"
    MEMBERS = "members"


#: Every nesting: the names a changelog or a previous release may refer to.
EVERY_NESTING: Final[tuple[Nesting, ...]] = tuple(Nesting)
#: The walk Agent Metadata §5.4 prescribes for what the index can address.
ADDRESSING: Final[tuple[Nesting, ...]] = (Nesting.MEMBERS, Nesting.KEY_METHODS)


class ApiEntry(Foreign):
    """One api_index entry, or an entry nested under one.

    Attributes:
        purpose: What it is for.
        file: The source file that defines it, relative to the package.
        key_methods: Its methods, by name.
        methods: Its methods under the pre-0.8.0 key, by name.
        members: A module entry's public names, by name.

    Some generators wrote a nesting as a list of objects carrying `name`;
    that reads as the same map.
    """

    purpose: StrictStr | None = None
    file: StrictStr | None = None
    key_methods: dict[str, ApiEntry] = Field(default_factory=dict)
    methods: dict[str, ApiEntry] = Field(default_factory=dict)
    members: dict[str, ApiEntry] = Field(default_factory=dict)

    @field_validator(*Nesting, mode="before")
    @classmethod
    def _nested_by_name(cls, value: JsonValue) -> JsonValue:
        """Read a list of named objects as a map by name.

        An item that isn't an object, or names itself with anything but a
        string, has no name to file it under and is passed over, as every
        reader of this form did.

        Args:
            value: The nesting as written.

        Returns:
            The map, or the value unchanged when it isn't a list.
        """
        if not isinstance(value, list):
            return value
        return {
            name: item
            for item in value
            if isinstance(item, dict) and isinstance(name := item.get(FIELD_NAME), str)
        }

    def nested(self, nesting: Nesting) -> dict[str, ApiEntry]:
        """The entries that read under one nesting.

        Args:
            nesting: Which key.

        Returns:
            Each one by name.
        """
        match nesting:
            case Nesting.KEY_METHODS:
                return self.key_methods
            case Nesting.METHODS:
                return self.methods
            case Nesting.MEMBERS:
                return self.members

    def children(self, nesting: Nesting) -> list[tuple[str, ApiEntry | None]]:
        """Every name under one nesting, with its entry when it read.

        Args:
            nesting: Which key.

        Returns:
            Each name with its entry, or None for one that didn't read.
        """
        read: list[tuple[str, ApiEntry | None]] = list(self.nested(nesting).items())
        return read + [(name, None) for name in self.dropped_keys(nesting)]

    def names_below(self, prefix: str, nestings: tuple[Nesting, ...]) -> set[str]:
        """Every name nested under this entry, qualified by `prefix`.

        Args:
            prefix: The qualified name reaching this entry.
            nestings: The keys to walk.

        Returns:
            Each nested name, at every depth the walk reaches.
        """
        names: set[str] = set()
        for nesting in nestings:
            for name, child in self.children(nesting):
                qualified = f"{prefix}{QUALIFIED_NAME_SEPARATOR}{name}"
                names.add(qualified)
                if child is not None:
                    names |= child.names_below(qualified, nestings)
        return names


class ShippedQuickReference(Foreign):
    """`quick_reference`: the names a consumer should meet first.

    Attributes:
        primary_classes: The main classes.
        key_methods: The most important methods.
        common_imports: Import lines, as written.
    """

    primary_classes: tuple[StrictStr, ...] = ()
    key_methods: tuple[StrictStr, ...] = ()
    common_imports: tuple[StrictStr, ...] = ()

    def headline_symbols(self) -> tuple[str, ...]:
        """The names an example should show first.

        Returns:
            The primary classes, then the key methods.
        """
        return self.primary_classes + self.key_methods


class ShippedSurfaceScope(Foreign):
    """`surface_scope`: what a declared surface leaves out.

    Attributes:
        exclude: fnmatch patterns, relative to the installed package.
    """

    exclude: tuple[StrictStr, ...] = ()


class CodeIndexPointer(Foreign):
    """`code_index`: where a precomputed code index ships.

    Attributes:
        path: The archive member.
        format: Its format, as written; the check judges it against the
            standard's closed set.
    """

    path: StrictStr | None = None
    format: StrictStr | None = None


class ShippedManifest(Foreign):
    """An `sdk-manifest.json`, as read out of a wheel.

    Attributes:
        api_index: The entries that read, by key.
        quick_reference: The names to meet first.
        error_handling: Common errors, by exception name.
        code_index: Where a precomputed code index ships.
        surface_coverage: `complete` or `declared`, as written; absent
            means complete.
        surface_scope: What a declared surface leaves out.
    """

    api_index: dict[str, ApiEntry] = Field(default_factory=dict)
    quick_reference: ShippedQuickReference | None = None
    error_handling: JsonObject = Field(default_factory=dict)
    code_index: CodeIndexPointer | None = None
    surface_coverage: StrictStr | None = None
    surface_scope: ShippedSurfaceScope | None = None

    def has_index(self) -> bool:
        """Whether `api_index` is there and is an object.

        Returns:
            False when it is absent, or written as something else.
        """
        return self.gave(FIELD_API_INDEX) and not self.misread(FIELD_API_INDEX)

    def declares_a_subset(self) -> bool:
        """Whether the index covers only a part the producer chose.

        Returns:
            True when `surface_coverage` is `declared`. Absent means
            `complete`, so every manifest written before 0.8.0 keeps its
            meaning.
        """
        return self.surface_coverage == SURFACE_COVERAGE_DECLARED

    def excluded_patterns(self) -> tuple[str, ...]:
        """What a declared narrower surface leaves out.

        Returns:
            The exclude patterns; empty unless the index declares a
            subset.
        """
        if self.surface_scope is None or not self.declares_a_subset():
            return ()
        return self.surface_scope.exclude

    def first_names(self) -> ShippedQuickReference:
        """The names a consumer should meet first.

        Returns:
            The `quick_reference`, or an empty one where none reads.
        """
        return self.quick_reference or ShippedQuickReference()

    def entries(self) -> list[tuple[str, ApiEntry | None]]:
        """Every api_index key, with its entry when it read.

        Returns:
            Each key with its entry, or None for one that didn't read.
        """
        read: list[tuple[str, ApiEntry | None]] = list(self.api_index.items())
        return read + [(key, None) for key in self.dropped_keys(FIELD_API_INDEX)]

    def index_names(self) -> list[str]:
        """Every api_index key, read or not.

        Returns:
            The keys.
        """
        return [key for key, _entry in self.entries()]

    def qualified_names(self) -> set[str]:
        """Every public name the index gives, nested ones qualified.

        Reading the top level alone lets a release delete
        `Client.from_env` and have both previous-release checks report
        `condition_not_applicable`. All three nestings, because reading
        one is not a smaller version of reading three: when this read
        `methods` alone and the generator moved to `key_methods`, every
        method left the surface at once, and the only symptom was a
        removal going unreported.

        Returns:
            Each key, and each name under `key_methods`, `methods` and
            `members` at any depth, joined to the key that reaches it.
        """
        return self._names(EVERY_NESTING)

    def addressable_names(self) -> frozenset[str]:
        """Every name the index can take a consumer to (§5.4).

        Returns:
            Each key, and each name under `members` and `key_methods` at
            any depth, joined to the key that reaches it.
        """
        return frozenset(self._names(ADDRESSING))

    def _names(self, nestings: tuple[Nesting, ...]) -> set[str]:
        """Each key and the names below it along some nestings.

        Args:
            nestings: The keys to walk.

        Returns:
            The names.
        """
        names: set[str] = set()
        for key, entry in self.entries():
            names.add(key)
            if entry is not None:
                names |= entry.names_below(key, nestings)
        return names
