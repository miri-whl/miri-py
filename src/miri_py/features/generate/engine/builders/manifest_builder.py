"""SDK manifest builder for the MIRI Standard.

Builds sdk-manifest.json files from analyzed source code. Every emitted
value is evidenced: the API index comes from the AST analyzer, environment
variables are the ones the source actually reads, and error entries name
exceptions the source actually raises. Nothing is inferred from the package
name alone; sections without evidence are omitted rather than invented.
"""

from __future__ import annotations

import ast
import builtins
import contextlib
from collections.abc import Iterable
from pathlib import Path
from typing import Final, TypeAlias

from pydantic import BaseModel, ConfigDict, Field

from .....constants.metadata import SurfaceCoverage
from .....core.json_types import JsonObject
from .....core.models import PackageInfo
from .....core.timestamps import utc_stamp
from ..api_index import ApiIndexEntry, parse_api_index
from ..parsers.analysis.nodes import dotted_name

SDK_MANIFEST_SCHEMA_URL: Final[str] = (
    "https://miri-whl.github.io/schemas/sdk-manifest-v1.json"
)
MIRI_VERSION: Final[str] = "1.0"
DEFAULT_SDK_VERSION: Final[str] = "unknown"

# How much of the API surface the quick reference samples.
PRIMARY_CLASS_COUNT: Final[int] = 3
KEY_METHODS_PER_CLASS: Final[int] = 3
#: typical_workflow stays a headline, not a listing.
WORKFLOW_LINE_CAP: Final[int] = 8
WORKFLOW_IMPORT_CAP: Final[int] = 3

# Environment-variable names the sdk-manifest schema accepts.
_ENV_NAME_PATTERN: Final[str] = r"^[A-Z_][A-Z0-9_]*$"


# Everything an `ast.Constant` can hold. typeshed types that attribute
# as `Any`, but the grammar admits exactly these.
ConstantValue: TypeAlias = str | int | float | complex | bool | bytes | None

#: The two call spellings that read an environment variable, and the
#: subscript form. Each was an `isinstance`/attribute chain six to eight
#: operands wide; the source the manifest records is now the key itself.
_OS_ENVIRON: Final[str] = "os.environ"
_ENV_SUBSCRIPT: Final[str] = "os.environ[]"
_ENV_READERS: Final[frozenset[str]] = frozenset({"os.getenv", "os.environ.get"})


def _literal_first_arg(node: ast.Call) -> ConstantValue | None:
    """The call's first argument when it is a literal.

    Args:
        node: The call expression.

    Returns:
        The literal value, or None when the call takes no arguments or
        its first is computed. A computed name cannot be recorded,
        because the manifest states what the source reads by name.
    """
    if not node.args or not isinstance(node.args[0], ast.Constant):
        return None
    value: ConstantValue = node.args[0].value
    return value


class QuickReference(BaseModel):
    """The manifest's quick_reference section."""

    model_config = ConfigDict(frozen=True)

    primary_classes: list[str] = Field(default_factory=list)
    key_methods: list[str] = Field(default_factory=list)
    common_imports: list[str] = Field(default_factory=list)
    typical_workflow: list[str] = Field(default_factory=list)


class ErrorInfo(BaseModel):
    """One error_handling entry (schema definition error_info)."""

    model_config = ConfigDict(frozen=True)

    when: str = Field(default="")
    common_causes: list[str] = Field(default_factory=list)
    solutions: list[str] | None = Field(default=None)


class SdkConfiguration(BaseModel):
    """The manifest's configuration section."""

    model_config = ConfigDict(frozen=True)

    environment_variables: dict[str, str] = Field(default_factory=dict)
    config_files: dict[str, str] | None = Field(default=None)


class SourceEvidence(BaseModel):
    """Facts extracted from the package source by AST inspection.

    The builder emits configuration and error-handling sections only from
    this evidence — never from naming conventions.
    """

    model_config = ConfigDict(frozen=True)

    environment_variables: dict[str, str] = Field(default_factory=dict)
    raised_exceptions: dict[str, list[str]] = Field(default_factory=dict)


class SurfaceScope(BaseModel):
    """What a declared surface left out (schema definition surface_scope).

    Attributes:
        exclude: The patterns kept out of `api_index`, relative to the
            installed package directory and POSIX-spelled. The schema
            fixes the dialect as fnmatch rather than pathlib, so a `*`
            crosses directory separators; the generator matches with
            `fnmatchcase` for the same reason.
    """

    model_config = ConfigDict(frozen=True)

    exclude: list[str] = Field(default_factory=list, min_length=1)


class SdkManifest(BaseModel):
    """The full sdk-manifest-v1 document."""

    model_config = ConfigDict(frozen=True, populate_by_name=True)

    schema_url: str = Field(default=SDK_MANIFEST_SCHEMA_URL, alias="$schema")
    sdk_version: str = Field(default=DEFAULT_SDK_VERSION)
    generated_at: str = Field(default="")
    miri_version: str = Field(default=MIRI_VERSION)
    quick_reference: QuickReference = Field(default_factory=QuickReference)
    api_index: dict[str, ApiIndexEntry] = Field(default_factory=dict)
    surface_coverage: SurfaceCoverage | None = Field(default=None)
    surface_scope: SurfaceScope | None = Field(default=None)
    error_handling: dict[str, ErrorInfo] | None = Field(default=None)
    configuration: SdkConfiguration | None = Field(default=None)


class _EvidenceVisitor(ast.NodeVisitor):
    """Collect env-var reads and raised exceptions from one module.

    Records `os.environ[...]`, `os.environ.get(...)`, and `os.getenv(...)`
    reads, plus every `raise X(...)` site with its enclosing scope.
    """

    def __init__(self, file_label: str) -> None:
        """Bind the visitor to one source file.

        Args:
            file_label: Display label for the file (relative path).
        """
        self.file_label = file_label
        self.environment_variables: dict[str, str] = {}
        self.raised_exceptions: dict[str, list[str]] = {}
        #: What this file defines, so a raised name can be told from a
        #: caught variable and from a factory function.
        self.class_names: set[str] = set()
        self.function_names: set[str] = set()
        #: Names raised in CONSTRUCTED form, `raise Thing(...)`. A bare
        #: `raise thing` re-raises something already in hand.
        self.constructed: set[str] = set()
        self._scope: list[str] = []

    def _location(self) -> str:
        """The current source location label.

        Returns:
            file label plus the enclosing function/class path, if any.
        """
        if self._scope:
            return f"{self.file_label}:{'.'.join(self._scope)}"
        return self.file_label

    def _record_env(self, name: ConstantValue, how: str) -> None:
        """Record one evidenced environment-variable read.

        Args:
            name: The literal an `ast.Constant` held. Kept only for
                str values matching the schema's env-name pattern —
                `os.getenv(1)` parses, so the type admits what the
                grammar admits and the guard does the narrowing.
            how: The access spelling, e.g. "os.getenv".
        """
        import re

        if isinstance(name, str) and re.match(_ENV_NAME_PATTERN, name):
            self.environment_variables.setdefault(
                name, f"Read via {how} in {self._location()}"
            )

    def _visit_named_scope(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef
    ) -> None:
        """Visit a body with its owner's name on the scope stack.

        The three visitors were two aliases of one method, which
        `NodeVisitor` types with different node parameters — so the
        aliases needed an `assignment` ignore to exist at all.

        Args:
            node: The definition being entered.
        """
        if isinstance(node, ast.ClassDef):
            self.class_names.add(node.name)
        else:
            self.function_names.add(node.name)
        self._scope.append(node.name)
        self.generic_visit(node)
        self._scope.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        """Track the enclosing function name while visiting its body.

        Args:
            node: The function definition being entered.
        """
        self._visit_named_scope(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        """Track the enclosing async function name while visiting its body.

        Args:
            node: The async function definition being entered.
        """
        self._visit_named_scope(node)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        """Track the enclosing class name while visiting its body.

        Args:
            node: The class definition being entered.
        """
        self._visit_named_scope(node)

    def visit_Call(self, node: ast.Call) -> None:
        """Record os.getenv / os.environ.get calls.

        Args:
            node: The call expression being visited.
        """
        # Six and eight boolean operands spelled `os.getenv` and
        # `os.environ.get` a letter at a time. `dotted_name` already
        # answers "what does this expression spell", for decorators, so
        # the two readings of one question now share it.
        spelled = dotted_name(node.func)
        if spelled in _ENV_READERS and (name := _literal_first_arg(node)) is not None:
            self._record_env(name, spelled)
        self.generic_visit(node)

    def visit_Subscript(self, node: ast.Subscript) -> None:
        """Record os.environ["NAME"] subscript reads.

        Args:
            node: The subscript expression being visited.
        """
        if dotted_name(node.value) == _OS_ENVIRON and isinstance(
            node.slice, ast.Constant
        ):
            self._record_env(node.slice.value, _ENV_SUBSCRIPT)
        self.generic_visit(node)

    def visit_Raise(self, node: ast.Raise) -> None:
        """Record explicitly raised exception names.

        Args:
            node: The raise statement being visited.
        """
        exception = node.exc
        name: str | None = None
        if isinstance(exception, ast.Call):
            if isinstance(exception.func, ast.Name):
                name = exception.func.id
            elif isinstance(exception.func, ast.Attribute):
                name = exception.func.attr
        elif isinstance(exception, ast.Name):
            name = exception.id
        if name:
            self.raised_exceptions.setdefault(name, []).append(self._location())
            if isinstance(exception, ast.Call):
                self.constructed.add(name)
        self.generic_visit(node)


#: Exception names too general to be worth an `error_handling` entry.
#: "Raised when something went wrong" is not a diagnosis.
VAGUE_EXCEPTIONS: Final[frozenset[str]] = frozenset({"Exception", "BaseException"})
#: What a conventional exception class is called, for a type this
#: package does not define and Python does not ship.
EXCEPTION_SUFFIXES: Final[tuple[str, ...]] = ("Error", "Exception", "Warning")


def collect_source_evidence(
    source_files: Iterable[Path], root: Path | None = None
) -> SourceEvidence:
    """Extract manifest evidence from the package's source files.

    Args:
        source_files: The .py files to inspect.
        root: Base directory for display labels; file names are used when
            a file is not under it.

    Returns:
        The evidenced environment variables and raised exceptions.
    """
    environment_variables: dict[str, str] = {}
    raised_exceptions: dict[str, list[str]] = {}
    defined_classes: set[str] = set()
    defined_functions: set[str] = set()
    constructed: set[str] = set()
    for path in source_files:
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (OSError, SyntaxError, UnicodeDecodeError, ValueError):
            continue
        label = path.name
        if root is not None:
            with contextlib.suppress(ValueError):
                label = str(path.relative_to(root))
        visitor = _EvidenceVisitor(label)
        visitor.visit(tree)
        for name, description in visitor.environment_variables.items():
            environment_variables.setdefault(name, description)
        defined_classes |= visitor.class_names
        defined_functions |= visitor.function_names
        constructed |= visitor.constructed
        for name, locations in visitor.raised_exceptions.items():
            raised_exceptions.setdefault(name, []).extend(locations)
    return SourceEvidence(
        environment_variables=environment_variables,
        raised_exceptions={
            name: locations
            for name, locations in raised_exceptions.items()
            if _is_an_exception_class(
                name, defined_classes, defined_functions, constructed
            )
        },
    )


def _is_an_exception_class(
    name: str,
    defined_classes: set[str],
    defined_functions: set[str],
    constructed: set[str],
) -> bool:
    """Whether a raised name denotes an exception type.

    `raise exc` and `raise MyError(...)` reduce to the same recorded
    name, so every re-raise of a caught exception was published as
    though the package defined a class by that name. One consumer's
    `error_handling` held twenty keys of which seven were real; the
    rest were `exc`, `error`, `refusal`, `converted`, `last_exception`,
    `parse_error`, `enhanced_error` and `_error_for_status`. They
    reported it against their own SDK's metadata, reasonably, because
    nothing said it came from here.

    Four rules, most specific first:

    * A class this package defines is one, whatever the raise looks
      like.
    * A FUNCTION this package defines is not, which is what removes a
      factory like `_error_for_status`.
    * A name that is only ever raised bare is a variable already
      holding an exception, not a type.
    * Otherwise the name has to look like a type: a builtin exception
      or a conventional exception name. `Exception` and `BaseException`
      are excluded because they name no specific failure, and an entry
      saying "raised when something went wrong" is not worth a key.

    A class imported from a dependency is kept, because
    `raise httpx.HTTPError(...)` is a real part of a caller's
    contract even though this package does not define it.

    Args:
        name: The raised name.
        defined_classes: Classes the package defines.
        defined_functions: Functions the package defines.
        constructed: Names raised as `raise Name(...)` somewhere.

    Returns:
        True when the name denotes an exception type.
    """
    if name in defined_classes:
        return True
    if name in defined_functions:
        return False
    if name not in constructed:
        return False
    if name in VAGUE_EXCEPTIONS:
        return False
    candidate = getattr(builtins, name, None)
    if isinstance(candidate, type) and issubclass(candidate, BaseException):
        return True
    return name.endswith(EXCEPTION_SUFFIXES)


class ManifestBuilder:
    """Build the SDK manifest from analyzed source code and evidence."""

    def build_manifest(
        self,
        package_info: PackageInfo | JsonObject,
        api_index: dict[str, ApiIndexEntry] | JsonObject,
        include_complexity: bool = True,
        evidence: SourceEvidence | None = None,
        import_name: str = "",
        quickstart_source: str = "",
        exclude: Iterable[str] = (),
    ) -> JsonObject:
        """Build the complete SDK manifest document.

        Args:
            package_info: Package information (name, version, etc.).
            api_index: The generated API index; raw dicts are parsed into
                typed entries at this boundary.
            include_complexity: Kept for caller compatibility; complexity
                data arrives already embedded in api_index entries.
            evidence: AST-extracted source facts; without it the
                configuration and error_handling sections are omitted
                entirely rather than fabricated.
            import_name: The package's IMPORT name, from the generator's
                resolved package directory. Every common_imports line is
                rooted here; without it none are emitted — an absent
                import teaches nothing, but an invented one lies
                (MIRI-PY-007 T1 exists because a generated
                `from _version.py import X` shipped in our own wheel).
            quickstart_source: The shipped quickstart's text, when the
                package has one. typical_workflow is drawn from it
                verbatim-by-AST, so the headline workflow is code that
                demonstrably runs — or absent, never boilerplate.
            exclude: The patterns `[tool.miri] exclude` kept out of the
                walk. A producer MAY describe a narrower surface and
                MUST declare it when it does, so a scoped index emits
                `surface_coverage: declared` alongside the patterns
                that scoped it. Empty leaves both keys off, which the
                schema reads as the complete surface.

        Returns:
            The manifest as a JSON-ready dict (boundary output).
        """
        # Dumped the whole model to read one declared field back out of
        # it by name — so the only thing standing between a renamed
        # `version` and every manifest shipping DEFAULT_SDK_VERSION was
        # that nobody had renamed it.
        if isinstance(package_info, PackageInfo):
            sdk_version = package_info.version
        else:
            sdk_version = str(package_info.get("version", DEFAULT_SDK_VERSION))

        entries = parse_api_index(api_index)
        # Declaring a narrower surface is what separates "this package
        # has no such symbol" from "the producer did not describe it",
        # and MIRI-PY-043 reads the same key to tell an empty delta
        # from a delta it could not measure. Silence here is the
        # stronger claim, so it is only left silent when nothing was
        # scoped out.
        patterns = list(exclude)
        coverage = SurfaceCoverage.DECLARED if patterns else None
        scope = SurfaceScope(exclude=patterns) if patterns else None
        manifest = SdkManifest(
            sdk_version=sdk_version,
            generated_at=utc_stamp(),
            quick_reference=self._build_quick_reference(
                entries, import_name, quickstart_source
            ),
            api_index=entries,
            surface_coverage=coverage,
            surface_scope=scope,
            error_handling=self._build_error_handling(evidence),
            configuration=self._build_configuration(evidence),
        )
        return manifest.model_dump(by_alias=True, exclude_none=True, mode="json")

    def _build_quick_reference(
        self,
        api_index: dict[str, ApiIndexEntry],
        import_name: str,
        quickstart_source: str,
    ) -> QuickReference:
        """Build the quick reference from the analyzed API surface.

        Every line here must be TRUE of the wheel (MIRI-PY-007 T1):
        primary_classes and key_methods name api_index keys, each
        common_imports line names the module the class was actually
        analyzed in, and typical_workflow is lifted from the shipped
        quickstart by AST — real statements or none. The boilerplate
        this replaces put `client = WheelContext()` and an unparsable
        import line on our own wheel's front page.

        Args:
            api_index: The typed API index entries.
            import_name: The package's import name; empty suppresses
                common_imports rather than inventing a root.
            quickstart_source: The shipped quickstart's text, or empty.

        Returns:
            The quick_reference section.
        """
        class_items = [
            (name, entry) for name, entry in api_index.items() if entry.is_class
        ]
        class_items.sort(key=lambda item: len(item[1].methods), reverse=True)
        primary = class_items[:PRIMARY_CLASS_COUNT]
        primary_classes = [name for name, _ in primary]

        # key_methods must each name an api_index KEY (007 T1). Method
        # names are not keys in this index, so the honest list is the
        # top public top-level callables: function entries, by name.
        key_methods = sorted(
            name
            for name, entry in api_index.items()
            if not entry.is_class and not name.startswith("_")
        )[: PRIMARY_CLASS_COUNT * KEY_METHODS_PER_CLASS]

        common_imports = [
            f"from {module} import {class_name}"
            for class_name, entry in primary
            if import_name and (module := self._module_of(import_name, entry.file))
        ]

        return QuickReference(
            primary_classes=primary_classes,
            key_methods=key_methods,
            common_imports=common_imports,
            typical_workflow=_workflow_from_quickstart(quickstart_source),
        )

    @staticmethod
    def _module_of(import_name: str, file_label: str) -> str:
        """The dotted module a package-relative file corresponds to.

        Args:
            import_name: The package's import name.
            file_label: The analyzed file, relative to the package dir.

        Returns:
            The importable dotted path, or "" when the label is not a
            package-relative Python file.
        """
        if not file_label.endswith(".py"):
            return ""
        stem = file_label[: -len(".py")].replace("/", ".")
        if stem.endswith("__init__"):
            stem = stem[: -len("__init__")].rstrip(".")
        return f"{import_name}.{stem}" if stem else import_name

    def _build_error_handling(
        self, evidence: SourceEvidence | None
    ) -> dict[str, ErrorInfo] | None:
        """Build error entries from exceptions the source actually raises.

        Args:
            evidence: AST-extracted source facts, when available.

        Returns:
            One entry per evidenced exception, or None (section omitted)
            when there is no evidence to report.
        """
        if evidence is None or not evidence.raised_exceptions:
            return None
        entries: dict[str, ErrorInfo] = {}
        for name, locations in sorted(evidence.raised_exceptions.items()):
            unique_locations = sorted(set(locations))
            entries[name] = ErrorInfo(
                when=f"Raised explicitly by {', '.join(unique_locations[:3])}",
                common_causes=[
                    f"raise {name} in {location}" for location in unique_locations
                ],
            )
        return entries

    def _build_configuration(
        self, evidence: SourceEvidence | None
    ) -> SdkConfiguration | None:
        """Build the configuration section from evidenced env-var reads.

        Args:
            evidence: AST-extracted source facts, when available.

        Returns:
            The configuration section, or None (section omitted) when the
            source reads no environment variables.
        """
        if evidence is None or not evidence.environment_variables:
            return None
        return SdkConfiguration(
            environment_variables=dict(sorted(evidence.environment_variables.items()))
        )


def _workflow_from_quickstart(source: str) -> list[str]:
    """The typical workflow, lifted verbatim-by-AST from the quickstart.

    Imports first, then the executable statements of ``main`` (or of the
    module body when there is no ``main``), unparsed back to canonical
    source. Everything returned is code that ships and runs; an absent
    or unparsable quickstart yields an empty workflow, because an absent
    headline teaches nothing but an invented one lies.

    Args:
        source: The quickstart's text, or empty.

    Returns:
        Up to eight real lines, or none.
    """
    if not source:
        return []
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    imports = [
        node for node in tree.body if isinstance(node, ast.Import | ast.ImportFrom)
    ]
    main = next(
        (
            node
            for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "main"
        ),
        None,
    )
    body = main.body if main is not None else tree.body
    statements = [
        node
        for node in body
        if isinstance(node, ast.Assign | ast.AugAssign | ast.Expr | ast.With)
        and not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant))
    ]
    # A workflow that is all imports teaches importing. Cap the
    # imports so the statements that DO something make the cut.
    lines = [ast.unparse(node) for node in imports[:WORKFLOW_IMPORT_CAP]]
    lines += [ast.unparse(node) for node in statements]
    return [line for line in lines if "\n" not in line][:WORKFLOW_LINE_CAP]
