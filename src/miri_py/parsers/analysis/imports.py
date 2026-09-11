"""Classifying an import: standard library, third party, or local.

Three methods on MiriASTParser that touched no parser state at all,
so none of them was ever a method. What an import *is* depends only
on the import.
"""

from __future__ import annotations

import ast
import sys
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from .nodes import AnalysisDocument


class ImportCategory(StrEnum):
    """Where an imported module comes from."""

    RELATIVE = "relative"
    STANDARD_LIBRARY = "standard_library"
    LOCAL = "local"
    THIRD_PARTY = "third_party"


class ImportKind(StrEnum):
    """Which import statement produced a record."""

    IMPORT = "import"
    FROM_IMPORT = "from_import"


class ImportRecord(BaseModel):
    """One parsed import, as far as classifying it needs.

    The slice of the parser's import dict that this module reads.
    Modelled rather than reached into with `.get`, so a missing key
    is a validation error at the boundary instead of a silent
    reclassification here.

    Attributes:
        type: Which statement form this came from.
        module: The module named after `from`. None for a plain
            `import`, and also for `from . import x`, which names
            no module at all.
        names: The imported names.
        level: Leading-dot count; above zero means relative.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    type: ImportKind = Field(default=ImportKind.IMPORT)
    module: str | None = Field(default=None)
    names: list[str] = Field(default_factory=list)
    level: int = Field(default=0, ge=0)

    @classmethod
    def of(cls, node: ast.Import | ast.ImportFrom) -> ImportRecord:
        """The record for one import statement.

        Args:
            node: The import statement.

        Returns:
            Its record.
        """
        if isinstance(node, ast.Import):
            return cls(
                type=ImportKind.IMPORT,
                names=[alias.name for alias in node.names],
            )
        return cls(
            type=ImportKind.FROM_IMPORT,
            module=node.module,
            names=[alias.name for alias in node.names],
            level=node.level,
        )

    def is_relative(self) -> bool:
        """Whether this is a relative import.

        Returns:
            True when the statement carries leading dots.
        """
        return self.type is ImportKind.FROM_IMPORT and self.level > 0

    def imported_module(self) -> str:
        """The module this import is about.

        Returns:
            The `from` module, else the first imported name, else
            "" when the statement names nothing.
        """
        if self.module:
            return self.module
        return self.names[0] if self.names else ""


def categorize_import(import_info: ImportRecord, current_module: str) -> ImportCategory:
    """Categorize an import as standard library, third party, local, or relative.

    Args:
        import_info: The parsed import.
        current_module: Dotted name of the module being analyzed. An
            import that starts with it is local, not third party. It
            was read off the parser as `self._current_module`, which
            is the one piece of state this classification needs — so
            it is an argument rather than a reason to keep three
            stateless functions bound to a parser object.

    Returns:
        Which of the four categories the import falls into.
    """
    if import_info.is_relative():
        return ImportCategory.RELATIVE

    module = import_info.imported_module()
    if not module:
        return ImportCategory.LOCAL

    if is_standard_library(module):
        return ImportCategory.STANDARD_LIBRARY

    if current_module and (module.startswith(current_module) or module.startswith(".")):
        return ImportCategory.LOCAL

    return ImportCategory.THIRD_PARTY


def is_standard_library(module_name: str) -> bool:
    """Whether a module is part of the Python standard library.

    Uses `sys.stdlib_module_names`, the interpreter's own list, rather
    than a hand-maintained set. The set this replaced named 95 modules
    where the running interpreter knows 290, so 100 standard-library
    modules — `asyncio`, `importlib`, `ctypes`, `contextvars`, `gzip`,
    `locale`, `mmap` among them — were being reported as third-party
    dependencies in generated metadata. It also still listed `cgi`,
    `symbol` and `uu`, which have been removed from the standard library.

    Being the interpreter's own list, it is also correct per version
    rather than correct for whichever version the set was typed against.

    Args:
        module_name: Dotted module name, e.g. "os.path".

    Returns:
        True when the top-level module ships with Python.
    """
    return module_name.split(".")[0] in sys.stdlib_module_names


def analyze_import(node: ast.Import | ast.ImportFrom) -> AnalysisDocument:
    """Analyze an import statement.

    Built two dict literals with overlapping keys — `type` and `names`
    for a plain import, plus `module` and `level` for a from-import —
    beside `ImportRecord`, which is the same four fields, in the same
    module, constructed from the same node. The record was already what
    every other reader in this package parsed the dict back into.

    Args:
        node: The parsed import statement.

    Returns:
        The entry as the analysis document carries it: the keys the
        statement's form earns, and no others.
    """
    return ImportRecord.of(node).model_dump(exclude_unset=True, mode="json")
