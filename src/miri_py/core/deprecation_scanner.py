"""AST scanner for PEP 702 ``@deprecated`` markers.

Per the Lifecycle and Security Metadata specification §6, the decorators are
the single source of truth for interface deprecation; the migration guide's
``deprecations`` array is *derived* from them at build time, never
hand-written. This scanner finds the markers without importing the code.

Recognized decorator spellings: ``@deprecated(...)`` (from
``warnings.deprecated`` on Python ≥3.13 or ``typing_extensions.deprecated``),
``@warnings.deprecated(...)``, and ``@typing_extensions.deprecated(...)``.
Replacement and removal-version hints are parsed from the message text, which
the spec says SHOULD name both.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from .json_types import JsonObject

DECORATOR_NAME: Final[str] = "deprecated"
DECORATOR_MODULES: Final[frozenset[str]] = frozenset({"warnings", "typing_extensions"})

# "Use X instead", "use X()", "replaced by X", "prefer X".
_REPLACEMENT_PATTERN: Final[re.Pattern[str]] = re.compile(
    r"(?:use|replaced by|prefer)\s+`?([A-Za-z_][\w.]*)`?", re.IGNORECASE
)
# "removed in 3.0", "removal in v2.5", "will be removed in 3.0.0".
_REMOVAL_PATTERN: Final[re.Pattern[str]] = re.compile(
    r"remov(?:ed|al)\s+in\s+v?([\w.]+)", re.IGNORECASE
)


# migration-guide-v1 caps a deprecation entry id at this length.
ENTRY_ID_MAX_LENGTH: Final[int] = 64

# What an id may contain; everything else in a dotted name is folded to
# an underscore.
_ID_UNSAFE: Final[re.Pattern[str]] = re.compile(r"[^a-z0-9_]")


class MigrationDeprecation(BaseModel):
    """One `deprecations` entry of a migration-guide-v1 document.

    Built as a four-key dict literal with a fifth key assigned
    afterwards when a removal version was known — so which keys the
    entry carries was a branch rather than a shape, and the schema this
    has to match was three files away.

    Attributes:
        id: A unique, length-capped identifier for the entry.
        deprecated: The dotted path of the deprecated interface.
        replacement: What to use instead, or "" when the message names
            none — exactly the gap MIRI-PY-028 flags.
        migration: The deprecation message, verbatim.
        removal_version: When it goes away, when the message says.
            Absent rather than null when it does not.
    """

    model_config = ConfigDict(frozen=True)

    id: str = Field(default="")
    deprecated: str = Field(default="")
    replacement: str = Field(default="")
    migration: str = Field(default="")
    removal_version: str | None = Field(default=None)

    @classmethod
    def of(cls, marker: DeprecationMarker, index: int) -> MigrationDeprecation:
        """The entry one scanned marker becomes.

        Args:
            marker: The deprecation found in the source.
            index: Position, used to keep the entry id unique.

        Returns:
            The entry.
        """
        identifier = _ID_UNSAFE.sub("_", marker.qualified_name.lower())
        entry_id = f"deprecation_{index}_{identifier}"[:ENTRY_ID_MAX_LENGTH]
        if not marker.removal_version:
            return cls(
                id=entry_id,
                deprecated=marker.qualified_name,
                replacement=marker.replacement or "",
                migration=marker.message,
            )
        return cls(
            id=entry_id,
            deprecated=marker.qualified_name,
            replacement=marker.replacement or "",
            migration=marker.message,
            removal_version=marker.removal_version,
        )

    def as_document(self) -> JsonObject:
        """This entry as the migration guide carries it.

        Returns:
            The entry, omitting `removal_version` when the message
            named none.
        """
        document: JsonObject = self.model_dump(exclude_unset=True)
        return document


class DeprecationMarker(BaseModel):
    """One PEP 702 marker found in source.

    Attributes:
        qualified_name: Dotted path of the deprecated interface, relative to
            the scanned package (module.Class.method or module.function).
        message: The decorator's message argument, empty when absent.
        replacement: Replacement interface parsed from the message, if named.
        removal_version: Planned removal version parsed from the message.
        file: Source file the marker was found in, relative to the scan root.
        line: 1-indexed line of the decorated definition.
    """

    model_config = ConfigDict(frozen=True)

    qualified_name: str
    message: str
    replacement: str | None = None
    removal_version: str | None = None
    file: str
    line: int

    def to_migration_entry(self, index: int) -> JsonObject:
        """Shape this marker as a migration-guide ``deprecations`` entry.

        Args:
            index: Position used to build the unique entry id.

        Returns:
            A dict matching migration-guide-v1's deprecation definition;
            ``replacement`` is an empty string when the message names none —
            exactly the gap conformance check MIRI-PY-028 flags.
        """
        return MigrationDeprecation.of(self, index).as_document()


def _is_deprecated_decorator(node: ast.expr) -> ast.expr | None:
    """Identify a PEP 702 decorator expression.

    Args:
        node: One decorator expression from a definition's decorator list.

    Returns:
        The decorator's call node when it is a recognized ``deprecated``
        spelling, else None.
    """
    target = node.func if isinstance(node, ast.Call) else node
    if isinstance(target, ast.Name) and target.id == DECORATOR_NAME:
        return node
    if (
        isinstance(target, ast.Attribute)
        and target.attr == DECORATOR_NAME
        and isinstance(target.value, ast.Name)
        and target.value.id in DECORATOR_MODULES
    ):
        return node
    return None


def _decorator_message(node: ast.expr) -> str:
    """Extract the decorator's message argument.

    Args:
        node: A recognized deprecated-decorator expression.

    Returns:
        The first string literal argument, or an empty string.
    """
    if isinstance(node, ast.Call) and node.args:
        first = node.args[0]
        if isinstance(first, ast.Constant) and isinstance(first.value, str):
            return first.value
    return ""


class DeprecationScanner:
    """Finds PEP 702 markers across a package's source tree."""

    def scan_file(self, path: Path, module_name: str) -> list[DeprecationMarker]:
        """Scan one source file for deprecated definitions.

        Args:
            path: The .py file to parse.
            module_name: Dotted module name used in qualified names.

        Returns:
            Markers for every decorated function, method, and class;
            empty when the file cannot be parsed.
        """
        try:
            source = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            return []
        return self.scan_source(source, module_name, path.name)

    def scan_source(
        self, source: str, module_name: str, file_label: str
    ) -> list[DeprecationMarker]:
        """Scan source text for deprecated definitions.

        Args:
            source: Python source code.
            module_name: Dotted module name used in qualified names.
            file_label: Label recorded on markers (file name or member path).

        Returns:
            Markers for every decorated function, method, and class;
            empty when the source cannot be parsed.
        """
        try:
            tree = ast.parse(source)
        except SyntaxError:
            return []
        markers: list[DeprecationMarker] = []

        def visit(node: ast.AST, prefix: str) -> None:
            """Walk definitions, carrying the enclosing qualified prefix."""
            for child in ast.iter_child_nodes(node):
                if not isinstance(
                    child, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef
                ):
                    continue

                qualified = f"{prefix}.{child.name}" if prefix else child.name
                marker = _marker_for(child, qualified, file_label)
                if marker is not None:
                    markers.append(marker)
                if isinstance(child, ast.ClassDef):
                    visit(child, qualified)

        visit(tree, module_name)
        return markers

    def scan_package(self, package_dir: Path) -> list[DeprecationMarker]:
        """Scan every .py file under a package directory.

        Args:
            package_dir: Root of the package source tree.

        Returns:
            All markers found, ordered by file then line.
        """
        markers: list[DeprecationMarker] = []
        for path in sorted(package_dir.rglob("*.py")):
            relative = path.relative_to(package_dir)
            module_name = ".".join(
                [package_dir.name, *relative.parts[:-1], relative.stem]
            ).removesuffix(".__init__")
            markers.extend(self.scan_file(path, module_name))
        return sorted(markers, key=lambda marker: (marker.file, marker.line))


def deprecations_for_migration_guide(package_dir: Path) -> list[JsonObject]:
    """Derive migration-guide ``deprecations`` entries from source markers.

    Args:
        package_dir: Root of the package source tree.

    Returns:
        Schema-shaped entries, one per PEP 702 marker (spec §6.2: the
        decorators are the source of truth; this list is the derived
        inventory).
    """
    scanner = DeprecationScanner()
    return [
        marker.to_migration_entry(index)
        for index, marker in enumerate(scanner.scan_package(package_dir))
    ]


def _marker_for(
    node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef,
    qualified: str,
    file_label: str,
) -> DeprecationMarker | None:
    """The deprecation one definition declares, if it declares one.

    Args:
        node: The definition.
        qualified: Its dotted name within the module.
        file_label: The module path, for the marker.

    Returns:
        Its marker, or None when no decorator deprecates it. The first
        deprecating decorator wins, which is what the `break` said.
    """
    for decorator in node.decorator_list:
        found = _is_deprecated_decorator(decorator)
        if found is None:
            continue

        message = _decorator_message(found)
        replacement = _REPLACEMENT_PATTERN.search(message)
        removal = _REMOVAL_PATTERN.search(message)

        return DeprecationMarker(
            qualified_name=qualified,
            message=message,
            replacement=replacement.group(1) if replacement else None,
            removal_version=removal.group(1) if removal else None,
            file=file_label,
            line=node.lineno,
        )

    return None
