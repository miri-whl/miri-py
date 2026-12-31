"""Turning one analyzed class or function into its API index entry.

The AST parser hands back a plain dict per item; the SDK manifest wants a
typed `ApiIndexEntry`. That translation was eight methods on
`MetadataGenerator`, none of which touched the generator's state except
for one path calculation — so it was never really the generator's work,
and holding it there is what let a 915-line class grow.

Everything here reads an analysis dict and returns typed data. The only
state is the package directory, which entries record paths relative to.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Final, TypeAlias

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from miri_framework.mcp.signatures import type_parameter_list
from miri_framework.mcp.source import _scan_source

from ..api_index import (
    ApiComponentType,
    ApiIndexEntry,
    ApiMethodEntry,
    ApiParameter,
    LearnerLevel,
    render_signature,
)
from ..parsers.analysis.nodes import UNANNOTATED_TYPE
from ..parsers.analysis.results import ClassAnalysis, FunctionAnalysis

# Complexity heuristic thresholds (methods for classes, params for
# functions). Annotated Final per the constants convention; they were bare
# assignments before the move.
ADVANCED_METHOD_COUNT: Final[int] = 10
INTERMEDIATE_METHOD_COUNT: Final[int] = 5
ADVANCED_PARAMETER_COUNT: Final[int] = 5
INTERMEDIATE_PARAMETER_COUNT: Final[int] = 2

# Decorators that mark a callable as a CLI command rather than library API.
CLI_DECORATOR_SUFFIXES: Final[tuple[str, ...]] = (
    ".command",
    ".group",
    ".pass_context",
)
CLI_DECORATOR_NAMES: Final[frozenset[str]] = frozenset(
    {"command", "group", "pass_context"}
)

# Dunder methods that are part of a class's caller-facing surface.
PUBLIC_DUNDERS: Final[frozenset[str]] = frozenset({"__init__", "__call__"})

# Binding parameters: implementation detail, not part of the callable
# surface. `inspect.signature` on a bound object excludes them and the
# manifest must agree with that surface (MIRI-PY-036's manifest↔surface
# clause).
BINDING_PARAMETERS: Final[frozenset[str]] = frozenset({"self", "cls"})
#: The method whose parameters a class signature is built from.
CONSTRUCTOR: Final[str] = "__init__"

#: The tail the consumer's reader puts on a constructor it rebuilt from
#: a field-constructed class. The index's own signatures are written
#: without it, so it is stripped rather than letting one field carry
#: two spellings (C14).
CONSTRUCTOR_RETURN: Final[str] = " -> None"

# No package directory was located. The generator's field is `Path |
# None` and its guard was `if self.package_dir:` — which, since every
# Path is truthy (`bool(Path()) is True`), only ever meant "is it
# None". This sentinel carries that meaning without the None: it
# cannot collide with a real value, because the search returns a
# directory containing __init__.py or nothing, and never `.`.
PACKAGE_DIR_UNKNOWN: Final[Path] = Path()


class AnalyzedDefinition(BaseModel):
    """The part of one AST analysis that building an entry reads.

    `MiriASTParser.analyze_file` returns `dict[str, Any]` — legitimately,
    since it is the metadata boundary. This is the slice the entry
    builder actually looks at, so it is modelled and validated here
    rather than reached into with `.get` six times and hoped about.

    `extra="allow"`: an analysis carries more than this (line numbers,
    bases, decorTators on methods), and `ApiParameter` passes unknown keys
    through to the JSON output. Dropping them here would change what the
    manifest contains.

    Attributes:
        docstring: The item's docstring, or None when undocumented.
        decorators: Dotted decorator names applied to it.
        bases: For a class, the base names it declares. Modelled rather
            than left to `extra` because the builder now reads it, and
            an unmodelled extra is untyped on one arm of `ClassLike`
            and typed on the other.
        is_dataclass: Whether `@dataclass` built its constructor.
        parameters: Its parameters, in declaration order.
        return_type: The return annotation as text, or None.
        type_parameters: The PEP 695 type parameters it declares.
        methods: For a class, its methods by name — each analyzed the
            same way, which is why this model refers to itself.
    """

    model_config = ConfigDict(frozen=True, extra="allow")

    docstring: str | None = Field(default=None)
    decorators: list[str] = Field(default_factory=list)
    bases: list[str] = Field(default_factory=list)
    is_dataclass: bool = Field(default=False)
    parameters: list[ApiParameter] = Field(default_factory=list)
    return_type: str | None = Field(default=None)
    type_parameters: list[str] = Field(default_factory=list)
    methods: dict[str, AnalyzedDefinition] = Field(default_factory=dict)

    def returns(self) -> str:
        """What the callable returns, as an index entry states it.

        Returns:
            The return annotation, or `Any` where the source is silent.
        """
        return self.return_type or UNANNOTATED_TYPE

    @classmethod
    def of(cls, analysis: Mapping[str, JsonValue]) -> AnalyzedDefinition:
        """Validate one raw analysis into the slice this module reads.

        Args:
            analysis: A raw analysis dict from the AST parser.

        Returns:
            The validated slice.
        """
        return cls.model_validate(analysis)


def _by_thresholds(count: int, *, advanced: int, intermediate: int) -> LearnerLevel:
    """A complexity label for a count, against two floors.

    The same three-step ladder was written twice, once per measure.

    Args:
        count: What was measured.
        advanced: Above this, advanced.
        intermediate: Above this, intermediate.

    Returns:
        The label.
    """
    if count > advanced:
        return LearnerLevel.ADVANCED
    if count > intermediate:
        return LearnerLevel.INTERMEDIATE
    return LearnerLevel.BEGINNER


# What the builders read, whichever model carries it. `AnalyzedDefinition`
# slices a raw mapping and is the shape the tests still supply; the
# parser hands production `ClassAnalysis` and `FunctionAnalysis`. The
# builders were annotated for the first alone, so every production call
# was an argument-type error — inside an `except Exception` that would
# have reported it as "Could not analyze <file>".
ClassLike: TypeAlias = ClassAnalysis | AnalyzedDefinition
CallableLike: TypeAlias = FunctionAnalysis | AnalyzedDefinition
DefinitionLike: TypeAlias = ClassLike | CallableLike


class ApiEntryBuilder(BaseModel):
    """Builds API index entries from AST analyses.

    Attributes:
        package_dir: Directory entry paths are recorded relative to.
            PACKAGE_DIR_UNKNOWN means paths are recorded as given.
    """

    model_config = ConfigDict(frozen=True)

    package_dir: Path = Field(default=PACKAGE_DIR_UNKNOWN)

    def is_cli_surface(self, info: CallableLike) -> bool:
        """Whether an analyzed function is a CLI command, not library API.

        Args:
            info: AST analysis of the function (decorator dotted names).

        Returns:
            True when a click command/group/context decorator is present.
        """
        return any(
            decorator.endswith(CLI_DECORATOR_SUFFIXES)
            or decorator in CLI_DECORATOR_NAMES
            for decorator in info.decorators
        )

    def caller_parameters(
        self, info: CallableLike, *, bound: bool = True
    ) -> list[ApiParameter]:
        """An item's parameters as a caller sees them.

        The binding parameter is dropped by POSITION, and only for a
        method. This matched the NAME anywhere in the list, so a
        module-level function whose first argument happens to be
        called `cls` lost a real, required argument:
        `attach_generated_interop(cls: Any)` was published as taking
        nothing.

        That is the same defect as N1, which was fixed in the consumer
        half and left here, so the two halves of this tool disagreed
        about one function in the package they were both reading
        (reported as W5).

        Args:
            info: AST analysis of a function or method.
            bound: Whether the callable is invoked on an instance or a
                class. False for a module-level function, which has no
                implicit first argument however it names one.

        Returns:
            The parameter entries a caller passes.
        """
        parameters = list(info.parameters)
        if bound and parameters and parameters[0].name in BINDING_PARAMETERS:
            return parameters[1:]
        return parameters

    def constructor_signature(
        self, name: str, class_info: ClassLike, source_file: Path | None = None
    ) -> str | None:
        """A class's call signature: how a caller constructs it.

        The schema's own example for this field is a class —
        `Greeter(language: str = 'en')` — so a class signature is its
        constructor's, which is what a caller actually writes.

        A class with no declared `__init__` used to render `Name()`, on
        the reasoning that taking nothing is a fact rather than an
        absence of information. That is true of a plain class and false
        of every Pydantic model and dataclass, which build a
        constructor out of their annotated fields: `ValidationResult()`
        raises ValidationError on seven missing arguments, and this
        package shipped that claim for most of its own surface. A
        consumer reading the manifest wrote the call the manifest
        described and it did not run.

        So the consumer's own reader answers for those. The analysis
        records a field's default as a parsed node, so
        `Field(default_factory=list)` cannot be rendered back into a
        default faithfully from it, and a signature listing the fields
        WITHOUT their defaults says every optional parameter is
        required — a second false claim in place of the first.
        `miri consume` reconstructs the call from the same installed
        source, defaults intact, and this now asks it.

        Declining left 90 of one SDK's 1,288 class entries carrying a
        signature while `consume` printed the constructor for all of
        them from the same tree, so a reader of `sdk-manifest.json`
        without miri got nothing the tool beside it already knew
        (reported as C14). Producer and consumer reading one fact by
        two rules is the defect this codebase has now paid for six
        times; the fix each time is the shared reader, not a second
        implementation.

        `__init__` is read from the raw analysis rather than the entry's
        `methods`, because `is_public_method` filters dunders out of the
        public surface — correctly, and it means the one method needed
        here is the one the entry does not carry.

        Args:
            name: The class's name.
            class_info: AST analysis of the class.
            source_file: The file it was found in, which tells the
                consumer's reader WHICH class of that name to settle.
                None skips the fallback, which is what a caller with no
                file to offer gets.

        Returns:
            The constructor signature, with no return annotation — a
            constructor's `-> None` is noise to a caller — or None
            where neither reader settles one.
        """
        if _declares_an_enum_base(class_info):
            # An enum's `__init__` defines its MEMBERS; the class is
            # called to look a value up. We published
            # `LearningPathKind(key, title, description)` and calling
            # it that way raises ValueError, which is the W1 defect in
            # the one shape nobody checked. The consumer's reader
            # declines these too; both halves have to, because this
            # one renders `__init__` directly and never reaches the
            # reader (reported by our own index-versus-object check).
            return None
        constructor = class_info.methods.get(CONSTRUCTOR)
        if constructor is None and _constructor_is_not_ours_to_write(class_info):
            return self._reconstructed(name, source_file)
        parameters = self.caller_parameters(constructor) if constructor else []
        declared = self.declared_name(name, class_info)
        return render_signature(declared, parameters) or self._reconstructed(
            name, source_file
        )

    def declared_name(self, name: str, info: DefinitionLike) -> str:
        """A definition's name as its declaration writes it.

        Args:
            name: The bare name, which is the entry's key.
            info: AST analysis of the class or function.

        Returns:
            The name with the type parameters it declares, `Box[T: int]`.
            Without them a signature uses a `T` that nothing introduces.
        """
        return f"{name}{type_parameter_list(info.type_parameters)}"

    def _reconstructed(self, name: str, source_file: Path | None) -> str | None:
        """The constructor as the consumer's reader rebuilds it.

        The one reader, used by both halves. `miri consume` resolves a
        class to its full call including inherited and field-built
        constructors, which is the half the producer could not render
        from its own analysis (reported as C14).

        Args:
            name: The class's name.
            source_file: The file declaring it, used to pick between
                same-named classes in different modules.

        Returns:
            The signature, or None where the reader settles none. A
            `-> None` tail is dropped, because the index's other
            signatures are constructors without one and two spellings
            of one fact is how they come to disagree.
        """
        if source_file is None or self.package_dir == PACKAGE_DIR_UNKNOWN:
            return None
        resolved = _scan_source(self.package_dir).resolve(
            name, self.source_path(source_file)
        )
        return resolved.known_signature().removesuffix(CONSTRUCTOR_RETURN) or None

    def purpose_of(self, info: DefinitionLike) -> str:
        """The first line of an analyzed item's docstring.

        Args:
            info: AST analysis of a class, function, or method.

        Returns:
            The first docstring line, or "" when undocumented.
        """
        return info.docstring.split("\n")[0] if info.docstring else ""

    def source_path(self, source_file: Path) -> str:
        """The source path as recorded in API index entries.

        Args:
            source_file: The analyzed file.

        Returns:
            The path relative to the package directory when known.
        """
        if self.package_dir != PACKAGE_DIR_UNKNOWN:
            return str(source_file.relative_to(self.package_dir))
        return str(source_file)

    def is_public_method(self, name: str) -> bool:
        """Whether a method name belongs on the class's public surface.

        Args:
            name: The method name.

        Returns:
            True for non-underscore names and the public dunders.
        """
        return not name.startswith("_") or name in PUBLIC_DUNDERS

    def complexity_of(
        self, item_info: DefinitionLike, component_type: ApiComponentType
    ) -> LearnerLevel:
        """Classify a code item's complexity from its analyzed surface.

        The component type is passed explicitly: raw AST analyses carry no
        "type" key, so a key-based branch would silently classify every
        class by the function heuristic.

        Args:
            item_info: AST analysis of the item.
            component_type: Whether the item is a class or a function.

        Returns:
            The complexity label.
        """
        if component_type is ApiComponentType.CLASS:
            return _by_thresholds(
                self._method_count(item_info),
                advanced=ADVANCED_METHOD_COUNT,
                intermediate=INTERMEDIATE_METHOD_COUNT,
            )
        return _by_thresholds(
            self._parameter_count(item_info),
            advanced=ADVANCED_PARAMETER_COUNT,
            intermediate=INTERMEDIATE_PARAMETER_COUNT,
        )

    @staticmethod
    def _method_count(item_info: DefinitionLike) -> int:
        """How many methods a definition declares.

        Args:
            item_info: The analyzed definition.

        Returns:
            Its method count; zero for a callable, which has none.
        """
        if isinstance(item_info, FunctionAnalysis):
            return 0
        return len(item_info.methods)

    @staticmethod
    def _parameter_count(item_info: DefinitionLike) -> int:
        """How many parameters a definition declares.

        Args:
            item_info: The analyzed definition.

        Returns:
            Its parameter count; zero for a class, which has none.
        """
        if isinstance(item_info, ClassAnalysis):
            return 0
        return len(item_info.parameters)

    def build_class(
        self,
        name: str,
        class_info: ClassLike,
        source_file: Path,
        include_complexity: bool,
    ) -> ApiIndexEntry:
        """Build the API index entry for a class.

        Args:
            name: The class's name, needed for the rendered signature —
                the index carries it as the entry's key, so the entry
                itself has never known what it is called.
            class_info: AST analysis of the class.
            source_file: File the class was found in.
            include_complexity: Whether to attach the complexity label.

        Returns:
            The typed entry with its public methods.
        """
        methods: dict[str, ApiMethodEntry] = {
            name: ApiMethodEntry(
                purpose=self.purpose_of(info),
                parameters=self.caller_parameters(info),
                returns=info.returns(),
            )
            for name, info in class_info.methods.items()
            if self.is_public_method(name)
        }
        return ApiIndexEntry(
            type=ApiComponentType.CLASS,
            purpose=self.purpose_of(class_info),
            file=self.source_path(source_file),
            methods=methods,
            signature=self.constructor_signature(name, class_info, source_file),
            complexity=(
                self.complexity_of(class_info, ApiComponentType.CLASS)
                if include_complexity
                else None
            ),
        )

    def build_function(
        self,
        name: str,
        func_info: CallableLike,
        source_file: Path,
        include_complexity: bool,
    ) -> ApiIndexEntry:
        """Build the API index entry for a function.

        Args:
            name: The function's name, needed for the rendered signature.
            func_info: AST analysis of the function.
            source_file: File the function was found in.
            include_complexity: Whether to attach the complexity label.

        Returns:
            The typed entry with parameters and return type.
        """
        return ApiIndexEntry(
            type=ApiComponentType.FUNCTION,
            purpose=self.purpose_of(func_info),
            file=self.source_path(source_file),
            parameters=self.caller_parameters(func_info, bound=False),
            returns=func_info.returns(),
            # The RAW return annotation, not the defaulted one: `returns`
            # reads `Any` where the source is silent, and a signature
            # claiming `-> Any` would be an invention rather than a fact.
            signature=render_signature(
                self.declared_name(name, func_info),
                self.caller_parameters(func_info, bound=False),
                func_info.return_type,
            ),
            complexity=(
                self.complexity_of(func_info, ApiComponentType.FUNCTION)
                if include_complexity
                else None
            ),
        )


def _declares_an_enum_base(class_info: ClassLike) -> bool:
    """Whether a class is an enum, so its `__init__` is not its call.

    Args:
        class_info: AST analysis of the class.

    Returns:
        True when any declared base names an enum type.
    """
    from miri_framework.mcp.construction import NOT_CONSTRUCTED_BASES

    return any(
        text.rsplit(".", 1)[-1].split("(")[0] in NOT_CONSTRUCTED_BASES
        for text in class_info.bases
    )


def _constructor_is_not_ours_to_write(class_info: ClassLike) -> bool:
    """Whether `Name()` would be a claim this analysis cannot support.

    Three kinds of class reach here with no `__init__` and are not
    called with no arguments: one that builds a constructor from its
    annotated fields, one that is never constructed at all, and one
    that simply inherits a constructor from a base.

    The last is the general case and it subsumes the other two, but
    they are tested first and by name because they are what the field
    reports were about, and because a reader of this code should see
    why `Model()` and `NodeType()` are wrong answers rather than infer
    it. Any declared base is then enough on its own: this analysis is
    one file, the base may be declared in another, and a constructor
    inherited from a class we cannot see is not a constructor we can
    describe.

    A class with no base and no `__init__` really is called with no
    arguments, and still renders `Name()`.

    The names are read from `miri_framework.mcp.construction`, which is
    where the consumer side answers the same question. Two copies of
    one fact that drifted apart is the defect this release spent most
    of its effort on; this one stays single.

    Args:
        class_info: AST analysis of the class.

    Returns:
        True unless `Name()` is a call that was actually checked.
    """
    from miri_framework.mcp.construction import (
        FIELD_CONSTRUCTED_DECORATORS,
        KEYWORD_CONSTRUCTED_BASES,
        NOT_CONSTRUCTED_BASES,
    )

    if class_info.is_dataclass:
        return True
    named = [
        text.rsplit(".", 1)[-1].split("(")[0].lstrip("@")
        for text in [*class_info.bases, *class_info.decorators]
    ]
    unwritable = (
        KEYWORD_CONSTRUCTED_BASES | FIELD_CONSTRUCTED_DECORATORS | NOT_CONSTRUCTED_BASES
    )
    if any(name in unwritable for name in named):
        return True
    return bool(class_info.bases)
