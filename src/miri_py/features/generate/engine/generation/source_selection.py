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

from fnmatch import fnmatchcase
from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from .....constants.metadata import RESERVED_DATA_DIRS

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

#: The test conventions above, written as the fnmatch patterns
#: `surface_scope.exclude` takes. Two spellings per name convention
#: because a pattern is matched against the whole path relative to the
#: package: `test_*.py` reaches a module at the top of the package and
#: `*/test_*.py` one further down. `*_test.py` needs only one, since
#: fnmatch's `*` crosses directory separators.
#:
#: They are DECLARED rather than quietly applied because the heuristic
#: is not always right about us: `linter/analyzers/findings/
#: test_coverage.py` is production code named after what it measures,
#: and it was the last thing missing from our own index when
#: MIRI-PY-036 gained its reverse direction. A producer reading
#: `surface_scope` can now see why a symbol is absent.
TEST_EXCLUSION_PATTERNS: Final[tuple[str, ...]] = (
    f"{TEST_FILE_PREFIX}*.py",
    f"*/{TEST_FILE_PREFIX}*.py",
    f"*{TEST_FILE_SUFFIX}",
    PYTEST_CONFTEST,
    f"*/{PYTEST_CONFTEST}",
    "tests/*",
    "*/tests/*",
    "*/test/*",
)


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
    exclude: tuple[str, ...] = Field(default=())

    def narrowing_patterns(self) -> tuple[str, ...]:
        """Every pattern that keeps a source file out of `api_index`.

        What the manifest has to declare. Agent Metadata §5.4: "A
        producer MAY declare a narrower surface, and MUST say so when
        it does", and a scoped index that does not declare itself is
        non-conforming. Both narrowings belong here.

        `[tool.miri] exclude` is plainly the producer's own choice. The
        CLI subtrees are the less obvious half: §5.4 obliges a producer
        to keep console-script ENTRY POINTS out of the index, and we
        keep out the whole subtree hosting them, which is more than
        obliged and therefore ours to declare. Of the 96 definitions
        our own index failed to reach when MIRI-PY-036 gained its
        reverse direction, 86 were in `cli/`. The test conventions are
        the third: `is_non_source` has always applied them, and a file
        it is wrong about ships in the wheel and is importable, so the
        omission has to be visible.

        The reserved data directories are NOT here, and the reason is
        worth stating because declaring them was the first thing we
        tried. §5.4 makes `api_index` "the importable Python surface
        only", and the same document obliges a package to ship
        `examples/`, `docs/`, `templates/` and `agent-metadata/` as
        package data. They are not the surface, so leaving them out is
        not narrowing it. Declaring them anyway reads as a safe
        over-statement and is not one: `MIRI-PY-043` forfeits on an
        empty delta over a DECLARED surface, so every project this
        generator serves would have lost the check that catches an
        unrecorded API change, permanently, to say something about
        files that were never in scope.

        Only patterns that actually kept a file out are returned. The
        rules this generator applies are the same for every project,
        and most of them match nothing in any one of them: a package
        with no CLI and no tests would otherwise declare `cli/*` and
        six test globs, which states that something was left out when
        nothing was. `surface_scope.exclude` describes THIS document,
        so it says what this walk excluded.

        Returns:
            fnmatch patterns relative to the package directory, POSIX-
            spelled, sorted so regenerating reshuffles nothing. Empty
            when the walk describes the whole package.
        """
        candidates = {f"{prefix}/*" for prefix in self.cli_prefixes}
        candidates.update(TEST_EXCLUSION_PATTERNS)
        candidates.update(self.exclude)
        present = [
            path.relative_to(self.package_dir).as_posix()
            for path in self.package_dir.rglob(SOURCE_GLOB)
        ]
        return tuple(
            sorted(
                pattern
                for pattern in candidates
                if any(fnmatchcase(name, pattern) for name in present)
            )
        )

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
        return (
            not self.is_non_source(source_file)
            and not self.is_cli_path(source_file)
            and not self.is_reserved_data(source_file)
            and not self.is_excluded(source_file)
        )

    def is_reserved_data(self, source_file: Path) -> bool:
        """Whether a file sits in a directory the package ships as data.

        `examples/`, `docs/`, `templates/` and `agent-metadata/` are
        what MIRI-PY-036's remediation tells a producer to declare as
        package data. Only `examples/` holds Python, and describing it
        put `main`, `gate`, `score_wheel` and `demo_wheel` into our own
        `api_index` as top-level keys routing to demonstration scripts.

        Args:
            source_file: A file under the package directory.

        Returns:
            True when its first component under the package is one of
            them.
        """
        try:
            relative = source_file.relative_to(self.package_dir)
        except ValueError:
            return False
        return len(relative.parts) > 1 and relative.parts[0] in RESERVED_DATA_DIRS

    def is_excluded(self, source_file: Path) -> bool:
        """Whether the producer declared this path out of the surface.

        A generated client layer is source, is not test material, and is
        not the CLI, so every existing rule admits it. One reporter ships
        439 endpoint modules from `openapi-python-client` beside a small
        hand-written layer: the generated half floods `api_index`, and an
        OpenAPI schema rename then reads as a removed public interface
        and fails `MIRI-PY-030`, a MUST, on a surface nobody supported.

        Patterns are matched against the path relative to the package
        directory, POSIX-spelled, so a pattern means the same thing on
        every platform.

        `fnmatch`, not `PurePath.full_match`, which arrived in 3.13 and
        would crash the 3.11 this package supports and CI runs. The
        difference that matters: `fnmatch`'s `*` crosses directory
        separators, so `api/*` and `api/**` both match `api/a/b.py`. For
        excluding a subtree that is the intent either way.

        Args:
            source_file: A file under the package directory.

        Returns:
            True when a declared pattern matches it.
        """
        if not self.exclude:
            return False
        try:
            relative = source_file.relative_to(self.package_dir)
        except ValueError:
            return False
        posix = relative.as_posix()
        return any(fnmatchcase(posix, pattern) for pattern in self.exclude)

    def describable_sources(self) -> list[Path]:
        """Every file under the package that the metadata describes.

        Sorted. `rglob` guarantees no ordering, so regenerating could
        reshuffle a document that nothing in the source changed, and a
        diff of two manifests showed moves nobody made. The previous
        docstring recorded this as filed and deliberately not fixed
        inside a structural move; this is that fix, on its own.

        Order also decides a question it should not. `api_index` is keyed
        by bare symbol name, so when two modules define the same name one
        entry overwrites the other, and which one survived was whatever
        the filesystem happened to yield first. One reporter has 439
        modules each defining `sync`. Sorting does not reduce that loss by
        a single symbol, and the real question is with the committee
        (`standards-contribution/api-index-qualified-keys.md`), but an
        arbitrary winner and a reproducible one are different defects and
        only one of them is ours to leave standing.

        Returns:
            The describable source files, in path order.
        """
        return sorted(
            source_file
            for source_file in self.package_dir.rglob(SOURCE_GLOB)
            if self.describes(source_file)
        )
