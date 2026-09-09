"""What analysing a Python file produces.

The parser used to return `dict[str, Any]` — ten top-level keys, three of
them nested dicts of dicts, one slot holding two different shapes
depending on which branch wrote it. Callers reached into that with
`.get("classes", {})` and hoped.

These are those shapes, written down. Each model carries exactly the
fields the parser actually sets, so a reader is checked against the
writer instead of agreeing with it by convention.

The models are mutable, unlike most in this codebase: the parser fills
one in as it walks the tree, appending to the collections as it goes.
They are converted to plain data only at the point a document is written.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Final

from pydantic import AliasChoices, BaseModel, ConfigDict, Field

from ...core.models import CodeComplexity
from .imports import ImportCategory, ImportRecord
from .nodes import AnalyzedParameter, AnalyzedValue

DEFAULT_ENCODING: Final[str] = "utf-8"


class MethodType(StrEnum):
    """What role a method plays on its class."""

    CONSTRUCTOR = "constructor"
    DUNDER = "dunder"
    PRIVATE = "private"
    PUBLIC = "public"


class AnnotatedVariable(BaseModel):
    """A module-level name declared with an annotation.

    A plain assignment records an `AnalyzedValue`; an annotated one
    records this instead. The two shapes shared a slot, which is why
    `ModuleVariable` below is a union rather than one model — collapsing
    them would change what every generated document contains.

    Attributes:
        type_annotation: The declared type, rendered to text.
        value: The assigned value, or None for a bare declaration.
    """

    model_config = ConfigDict(frozen=True)

    type_annotation: str = Field(default="")
    value: AnalyzedValue | None = Field(default=None)


# A module-level name: annotated declaration, or plain assigned value.
ModuleVariable = AnnotatedVariable | AnalyzedValue


class FunctionAnalysis(BaseModel):
    """One analyzed function, method or property.

    Attributes:
        name: The callable's name.
        docstring: Its docstring, or None when undocumented.
        line_number: Where it is defined.
        return_type: The return annotation as text, or None.
        decorators: Dotted decorator names applied to it.
        is_async: Whether it is a coroutine function.
        is_generator: Whether its body yields.
        is_property: Whether `@property` is applied.
        is_staticmethod: Whether `@staticmethod` is applied.
        is_classmethod: Whether `@classmethod` is applied.
        complexity: Cyclomatic complexity of the body.
        parameters: Its parameters, in signature order.
        is_method: Whether it was found inside a class.
        method_type: Its role on the class, for methods only.
    """

    model_config = ConfigDict(extra="allow")

    name: str = Field(default="")
    docstring: str | None = Field(default=None)
    line_number: int = Field(default=0, ge=0)
    return_type: str | None = Field(default=None)
    decorators: list[str] = Field(default_factory=list)
    is_async: bool = Field(default=False)
    is_generator: bool = Field(default=False)
    is_property: bool = Field(default=False)
    is_staticmethod: bool = Field(default=False)
    is_classmethod: bool = Field(default=False)
    complexity: int = Field(default=1, ge=0)
    parameters: list[AnalyzedParameter] = Field(default_factory=list)
    is_method: bool = Field(default=False)
    method_type: MethodType | None = Field(default=None)

    def is_public(self) -> bool:
        """Whether this belongs on the module's public surface.

        Returns:
            True when the name does not start with an underscore.
        """
        return not self.name.startswith("_")


class ClassAnalysis(BaseModel):
    """One analyzed class.

    Attributes:
        name: The class name.
        docstring: Its docstring, or None when undocumented.
        line_number: Where it is defined.
        methods: Its methods by name.
        class_variables: Names assigned in the class body.
        instance_variables: Names assigned on instances. Always empty —
            nothing populates it, and it is kept because it is a key in
            every document already published.
        properties: The subset of methods carrying `@property`.
        bases: Dotted names of its base classes.
        decorators: Dotted decorator names applied to it.
        is_abstract: Whether it declares abstract methods or ABCMeta.
        is_dataclass: Whether `@dataclass` is applied.
        metaclass: The declared metaclass, or None.
        type_parameters: PEP 695 type parameters.
        method_resolution_order: Resolution order, as far as it can be
            read statically. Serialized as `mro`, which is the key every
            published document uses; the field cannot be named that
            because `mro` is a method on every Python class and would
            shadow `BaseModel.mro`.
    """

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    name: str = Field(default="")
    docstring: str | None = Field(default=None)
    line_number: int = Field(default=0, ge=0)
    methods: dict[str, FunctionAnalysis] = Field(default_factory=dict)
    class_variables: dict[str, ModuleVariable] = Field(default_factory=dict)
    instance_variables: dict[str, ModuleVariable] = Field(default_factory=dict)
    properties: dict[str, FunctionAnalysis] = Field(default_factory=dict)
    bases: list[str] = Field(default_factory=list)
    decorators: list[str] = Field(default_factory=list)
    is_abstract: bool = Field(default=False)
    is_dataclass: bool = Field(default=False)
    metaclass: str | None = Field(default=None)
    type_parameters: list[str] = Field(default_factory=list)
    method_resolution_order: list[str] = Field(
        default_factory=list,
        validation_alias=AliasChoices("method_resolution_order", "mro"),
        serialization_alias="mro",
    )

    def is_public(self) -> bool:
        """Whether this belongs on the module's public surface.

        Returns:
            True when the name does not start with an underscore.
        """
        return not self.name.startswith("_")


class FileInfo(BaseModel):
    """Where an analysis came from.

    Attributes:
        path: The file's path as given.
        module: Its dotted module name.
        lines_of_code: Physical line count.
        encoding: The encoding it was read with.
    """

    model_config = ConfigDict(frozen=True)

    path: str = Field(default="")
    module: str = Field(default="")
    lines_of_code: int = Field(default=0, ge=0)
    encoding: str = Field(default=DEFAULT_ENCODING)


class ImportsByCategory(BaseModel):
    """A module's imports, grouped by where they come from.

    Attributes:
        standard_library: Imports of modules that ship with Python.
        third_party: Imports of installed dependencies.
        local: Imports from within the package being analyzed.
        relative: Imports written with leading dots.
    """

    model_config = ConfigDict(extra="allow")

    standard_library: list[ImportRecord] = Field(default_factory=list)
    third_party: list[ImportRecord] = Field(default_factory=list)
    local: list[ImportRecord] = Field(default_factory=list)
    relative: list[ImportRecord] = Field(default_factory=list)

    def record(self, category: ImportCategory, entry: ImportRecord) -> None:
        """File one import under its category.

        The parser used to index this structure by a bare string, so a
        category that did not match a key raised KeyError deep inside the
        walk — where the surrounding `except` turned it into a file that
        simply produced no analysis.

        Args:
            category: Which group the import belongs to.
            entry: The import to record.
        """
        getattr(self, str(category)).append(entry)

    def all_records(self) -> list[ImportRecord]:
        """Every import, regardless of category.

        Returns:
            All four groups concatenated.
        """
        return [
            *self.standard_library,
            *self.third_party,
            *self.local,
            *self.relative,
        ]


class ApiSurface(BaseModel):
    """The names a module offers to callers.

    Attributes:
        public_classes: Classes not starting with an underscore.
        public_functions: Functions not starting with an underscore.
        exported_names: Names listed in `__all__`.
    """

    model_config = ConfigDict(extra="allow")

    public_classes: list[str] = Field(default_factory=list)
    public_functions: list[str] = Field(default_factory=list)
    exported_names: list[str] = Field(default_factory=list)


class FileAnalysis(BaseModel):
    """Everything reading one Python file produced.

    Attributes:
        file_info: Where the analysis came from.
        module_docstring: The module's docstring, or None.
        classes: Its classes by name.
        functions: Its module-level functions by name.
        imports: Its imports, grouped by origin.
        constants: Upper-case module-level names.
        global_variables: Other module-level names.
        decorators_used: Every decorator seen anywhere in the file.
        complexity: Whole-file complexity, when measured.
        api_surface: What the module offers callers.
    """

    model_config = ConfigDict(extra="allow")

    file_info: FileInfo = Field(default_factory=FileInfo)
    module_docstring: str | None = Field(default=None)
    classes: dict[str, ClassAnalysis] = Field(default_factory=dict)
    functions: dict[str, FunctionAnalysis] = Field(default_factory=dict)
    imports: ImportsByCategory = Field(default_factory=ImportsByCategory)
    constants: dict[str, ModuleVariable] = Field(default_factory=dict)
    global_variables: dict[str, ModuleVariable] = Field(default_factory=dict)
    decorators_used: list[str] = Field(default_factory=list)
    complexity: CodeComplexity | None = Field(default=None)
    api_surface: ApiSurface = Field(default_factory=ApiSurface)

    def record_variable(self, name: str, value: ModuleVariable) -> None:
        """File a module-level name under constants or variables.

        Upper-case names are constants. The rule lived at two call sites
        that each re-derived it.

        Args:
            name: The name assigned.
            value: What is known about it.
        """
        target = self.constants if name.isupper() else self.global_variables
        target[name] = value

    def public_classes(self) -> list[str]:
        """Class names on the public surface.

        Returns:
            The names, in definition order.
        """
        return [name for name, entry in self.classes.items() if entry.is_public()]

    def public_functions(self) -> list[str]:
        """Function names on the public surface.

        Returns:
            The names, in definition order.
        """
        return [name for name, entry in self.functions.items() if entry.is_public()]


class FailedAnalysis(BaseModel):
    """A file that could not be analyzed.

    The parser returned `{"error": ..., "error_type": ...}` for this,
    indistinguishable by type from a successful analysis — so every
    caller either checked for the key or silently treated a failure as a
    module with no classes and no functions. Most chose the latter.

    Attributes:
        error: What went wrong, including the file path.
        error_type: The exception class name.
        path: The file that could not be read.
        line: Line the syntax error was reported at, 0 when unknown.
            The parser passed this and the model did not declare it, so
            pydantic dropped it — every syntax error was reported
            without the position that makes it actionable.
        column: Column the syntax error was reported at, 0 when unknown.
    """

    model_config = ConfigDict(frozen=True)

    error: str = Field(default="")
    error_type: str = Field(default="")
    path: str = Field(default="")
    line: int = Field(default=0, ge=0)
    column: int = Field(default=0, ge=0)

    def location(self) -> str:
        """Where the failure was, for a human-facing message.

        Returns:
            "line:column" when known, else "".
        """
        return f"{self.line}:{self.column}" if self.line else ""
