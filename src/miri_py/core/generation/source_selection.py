"""Deciding which source files the generated metadata describes.

Two documents walk the package looking for describable source, and each
asked the question its own way:

    if not self._should_skip_file(f) and not self._is_cli_path(f)   # manifest
    if self._should_skip_file(f) or self._is_cli_path(f): continue  # api graph

Same rule, two spellings, two places to change — the shape where one copy
gets a fix and the other does not. It is one question, so it is one
method here, and the walk that applies it lives with it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

# Directory names that never hold describable source.
NON_SOURCE_DIRECTORY_MARKERS: Final[tuple[str, ...]] = (
    "__pycache__",
    ".git",
    ".pytest_cache",
)

# Test-file naming conventions. Tests document how the package is used,
# not what it offers, so they are never part of the described surface.
TEST_FILE_PREFIX: Final[str] = "test_"
TEST_FILE_SUFFIX: Final[str] = "_test.py"
PYTEST_CONFTEST: Final[str] = "conftest.py"
TEST_DIRECTORY_MARKERS: Final[tuple[str, ...]] = ("tests/", "/test/")

SOURCE_GLOB: Final[str] = "*.py"


class SourceSelection(BaseModel):
    """Which files under a package directory the metadata describes.

    Attributes:
        package_dir: Root of the package being described.
        cli_prefixes: First-level subtrees hosting the CLI surface. Per
            §5.4 these are shell-consumed and never appear in api_index.
    """

    model_config = ConfigDict(frozen=True)

    package_dir: Path = Field(default=Path())
    cli_prefixes: frozenset[str] = Field(default_factory=frozenset)

    def is_non_source(self, file_path: Path) -> bool:
        """Whether a path is cache, VCS, or test material.

        Args:
            file_path: The candidate file.

        Returns:
            True when the file is not describable source.
        """
        as_text = str(file_path)
        if any(marker in as_text for marker in NON_SOURCE_DIRECTORY_MARKERS):
            return True
        name = file_path.name
        if (
            name.startswith(TEST_FILE_PREFIX)
            or name.endswith(TEST_FILE_SUFFIX)
            or name == PYTEST_CONFTEST
        ):
            return True
        return any(marker in as_text for marker in TEST_DIRECTORY_MARKERS)

    def is_cli_path(self, source_file: Path) -> bool:
        """Whether a source file belongs to the excluded CLI surface.

        Args:
            source_file: A file under the package directory.

        Returns:
            True when the file's first path component under the package
            is a CLI subtree (§5.4: shell-consumed, never in api_index).
        """
        try:
            relative = source_file.relative_to(self.package_dir)
        except ValueError:
            return False
        return bool(relative.parts) and relative.parts[0] in self.cli_prefixes

    def describes(self, source_file: Path) -> bool:
        """Whether the generated metadata should describe this file.

        Args:
            source_file: The candidate file.

        Returns:
            True when the file is describable source outside the CLI
            surface.
        """
        return not self.is_non_source(source_file) and not self.is_cli_path(source_file)

    def describable_sources(self) -> list[Path]:
        """Every file under the package that the metadata describes.

        Deliberately unsorted: `rglob` order is what the two callers used
        before this method existed, and sorting here would change the
        order entries appear in every generated document. That is very
        likely a fix worth making — `rglob` guarantees no ordering, so
        regenerating can reshuffle a document that nothing in the source
        changed — but it is a behaviour change, and making one inside a
        structural move is how a refactor stops being verifiable. Filed,
        not fixed here.

        Returns:
            The describable source files, in filesystem walk order.
        """
        return [
            source_file
            for source_file in self.package_dir.rglob(SOURCE_GLOB)
            if self.describes(source_file)
        ]
