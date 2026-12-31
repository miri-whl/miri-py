"""
Metadata generator for MIRI Standard

Generates agent-friendly metadata from source code including:
- SDK manifest with API signatures
- Usage patterns from examples and tests
- Migration guides for version changes
- API relationship graphs
"""

import json
import sys
from collections.abc import Callable
from enum import StrEnum
from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from ....constants.mappings import DocumentsWritten
from ....constants.metadata import (
    AGENT_METADATA_DIR,
    DIST_INFO_SUFFIX,
    MIRI_CHANGELOG_FILE,
    SITE_PACKAGES_DIR,
)
from ....core.deprecation_scanner import deprecations_for_migration_guide
from ....core.json_types import JsonObject
from ....core.lifecycle import DocumentIdentity
from ....core.package_layout import find_package_directory
from ....core.pyproject import PyprojectDocument
from .builders.changelog_builder import ChangelogForWheel, ChangelogSource
from .builders.lifecycle_builder import LifecycleBuilder
from .builders.manifest_builder import ManifestBuilder
from .builders.migration_builder import (
    ChangeSets,
    Deprecation,
    GuideOnDisk,
    MigrationBuilder,
    previous_release_line,
)
from .builders.patterns_builder import PatternsBuilder
from .generation import (
    ApiEntryBuilder,
    DocumentGeneration,
    SourceSelection,
    atomic_write_json,
    read_package_info,
)
from .parsers.ast_parser import MiriASTParser
from .parsers.docstring_parser import DocstringParser
from .parsers.example_extractor import ExampleExtractor

# §5.4: the CLI surface MUST be excluded from api_index — it is consumed
# by a shell, not by importing code. The conventional subpackage name is
# excluded always; console-script targets from pyproject add theirs.
CLI_SURFACE_DIR_NAME = "cli"


# [project.urls] keys that conventionally name a repository or a security
# policy. Matched case-insensitively as substrings because the table is
# free-form: PEP 621 fixes no key names, so projects write "Repository",
# "Source", "Source Code", "Security", "Security Policy", and more.


# A purl pins its version after an "@": `pkg:pypi/name@1.2.3`.
PURL_VERSION_SEPARATOR: Final[str] = "@"


#: The discovery module generation writes into the package (§6.1).
DISCOVERY_MODULE: Final[str] = "_miri.py"
#: The package's own module, which generation adds the discovery imports to.
PACKAGE_INIT: Final[str] = "__init__.py"
#: The planned files that land in the package, not the metadata folder.
PACKAGE_FILES: Final[frozenset[str]] = frozenset({DISCOVERY_MODULE, PACKAGE_INIT})


class PlannedAction(StrEnum):
    """What a generation run would do to one document."""

    WRITE = "write"
    # Rewrites the parts generation owns and keeps the rest: the
    # migration guide, whose deprecations are derived and whose other
    # content is the producer's.
    UPDATE = "update"
    REMOVE = "remove"


class PlannedDocument(BaseModel):
    """One document a generation run would touch.

    Attributes:
        reason: Why this document is in the plan. Present because two of
            them are conditional, and a caller reading a dry run needs to
            know whether api-graph.json appears because they asked for it
            or because the project already ships one.
    """

    model_config = ConfigDict(frozen=True)

    name: str = Field(default="")
    path: str = Field(default="")
    action: PlannedAction = Field(default=PlannedAction.WRITE)
    reason: str = Field(default="")
    exists: bool = Field(default=False)

    def is_overwrite(self) -> bool:
        """Whether this would replace a file already on disk.

        Returns:
            True when the target exists and would be written.
        """
        return self.exists and self.action is PlannedAction.WRITE

    def is_removal(self) -> bool:
        """Whether this would delete the document instead of writing it.

        Returns:
            True for a document the project no longer needs.
        """
        return self.action is PlannedAction.REMOVE


class MetadataGenerator(DocumentGeneration):
    """Generate agent metadata from source code."""

    def __init__(self, project_path: Path, output_dir: Path | None = None) -> None:
        """Initialize metadata generator.

        `force` used to sit here. Four document writers consulted it as
        `if path.exists() and not self.force: return`, and `miri generate`
        had no `--force` flag, so it could only ever be False — three of
        six documents were silently skipped while the run printed each
        one as generated and exited 0. Worse, the plan says
        `sdk-manifest.json (always regenerated)`, and the run reads that
        same plan, so the preview described work the run did not do.

        The skip also drifted the output toward failing one of our own
        MUST checks: a plain run moved only `lifecycle.json`, leaving
        three different `generated_at` stamps in one metadata set, which
        is the cross-file spread MIRI-PY-011 rejects beyond its
        twenty-four hour tolerance.

        The plan is now the only decision point. It already separates
        regenerate (`WRITE`) from keep-what-the-producer-wrote (`UPDATE`,
        for the migration guide), so a second flag deciding the same
        thing was both redundant and wrong.

        Args:
            project_path: Path to project directory
            output_dir: Custom output directory for metadata
        """
        # Coerce at the boundary: CLI layers may hand in strings, and a
        # str output_dir crashes every `self.output_dir / name` join.
        self.project_path = Path(project_path)

        # Narrowed before the attribute is bound, so `package_dir` is a
        # Path rather than `Path | None` for every later reader.
        package_dir = self._find_package_directory()
        if package_dir is None:
            raise ValueError("Could not find package directory")
        self.package_dir = package_dir

        # Built after the guard, so it never has to carry the
        # unknown-directory sentinel: past this line the directory is
        # known, and the collaborator's type says so.
        self.entries = ApiEntryBuilder(package_dir=self.package_dir)

        # Set output directory
        if output_dir:
            self.output_dir = Path(output_dir)
        else:
            self.output_dir = self._determine_metadata_directory()

        # CLI subtrees excluded from importable-surface collections (§5.4).
        self._cli_prefixes = self._cli_module_prefixes()
        self.sources = SourceSelection(
            package_dir=self.package_dir,
            cli_prefixes=self._cli_prefixes,
            exclude=self._declared_exclusions(),
        )

        # Initialize parsers and builders
        self.ast_parser = MiriASTParser()
        self.docstring_parser = DocstringParser()
        self.example_extractor = ExampleExtractor()
        self.manifest_builder = ManifestBuilder()
        self.patterns_builder = PatternsBuilder()
        self.lifecycle_builder = LifecycleBuilder()
        # Files the AST walk could not read, filled as it goes. A
        # manifest built from a partial read must not claim to cover
        # the whole surface (miri-py #30).
        self.unreadable_sources: list[str] = []

    def recorded_version(self) -> str:
        """The package version the metadata on disk was generated for.

        Args:
            None.

        Returns:
            The version from the existing `lifecycle.json` purl, or an
            empty string when no readable lifecycle document is present.
            An empty result means "nothing to conflict with" — a first
            run is never a conflict.
        """
        path = self.output_dir / "lifecycle.json"
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return ""
        purl = DocumentIdentity.claimed_purl(document)
        if PURL_VERSION_SEPARATOR not in purl:
            return ""
        return purl.rsplit(PURL_VERSION_SEPARATOR, 1)[-1]

    def plan_metadata(
        self,
        from_tests: bool = False,
        include_api_graph: bool = False,
        include_complexity: bool = True,
    ) -> tuple[PlannedDocument, ...]:
        """Every document this run would touch, in the order it would.

        This is the single place the decision lives. `generate_all_metadata`
        executes exactly this plan and a dry run reports exactly this plan,
        so the two cannot describe different work — the divergence
        MIRI-CLI-039 fires on when a preview is implemented separately
        from the thing it previews.

        Args:
            from_tests: Extract patterns from test files.
            include_api_graph: Generate the API relationship graph.
            include_complexity: Include complexity analysis.

        Returns:
            The planned documents.

        Raises:
            ChangelogSourceError: When the project names a changelog that
                can't ship, so nothing is written first.
        """
        planned: list[PlannedDocument] = []

        def add(name: str, action: PlannedAction, reason: str) -> None:
            """Record one planned document.

            Args:
                name: The file name.
                action: What would happen to it.
                reason: Why it is in the plan.
            """
            target = self._planned_path(name)
            planned.append(
                PlannedDocument(
                    name=name,
                    path=str(target),
                    action=action,
                    reason=reason,
                    exists=target.exists(),
                )
            )

        add(DISCOVERY_MODULE, PlannedAction.WRITE, "package discovery APIs (§6.1)")
        if self.needs_discovery_import():
            add(
                PACKAGE_INIT,
                PlannedAction.UPDATE,
                "imports the discovery APIs at package level",
            )
        add("sdk-manifest.json", PlannedAction.WRITE, "always regenerated")
        add("usage-patterns.json", PlannedAction.WRITE, "always regenerated")

        # Standard 0.7.3 WITHDREW api-graph.json: MIRI-PY-010 is a
        # tombstone and the Discovery Contract's `graph` operation reads
        # the declared code index instead, reporting `present: false`
        # where there is none. The schema stays published and frozen, so
        # an existing document is still readable — it is simply no longer
        # part of the metadata set.
        #
        # Leaving one in place is the worst of the three options: its
        # `generated_at` goes stale while the rest of the set refreshes,
        # which is the cross-file stamp spread MIRI-PY-011 rejects. So a
        # shipped graph is removed rather than kept fresh.
        if include_api_graph:
            add("api-graph.json", PlannedAction.WRITE, "requested (withdrawn in 0.7.3)")
        elif (self.output_dir / "api-graph.json").exists():
            add(
                "api-graph.json",
                PlannedAction.REMOVE,
                "withdrawn in 0.7.3; removed so its stamp cannot go stale",
            )

        add("lifecycle.json", PlannedAction.WRITE, "always regenerated")

        # Most of a migration guide is NOT derivable from one version's
        # source, so a shipped guide is updated rather than rewritten.
        # Its deprecations are the exception: Lifecycle and Security
        # Metadata §6 makes the PEP 702 markers their source of truth,
        # and a marker the guide does not list fails MIRI-PY-029 as a
        # MUST. They are derived on every run, and a project with markers
        # and no guide gets one. The stamp moves either way (MIRI-PY-011).
        markers = len(self.derived_deprecations())
        if (self.output_dir / "migration-guide.json").exists():
            add(
                "migration-guide.json",
                PlannedAction.UPDATE,
                "hand-written content kept; deprecations derived from "
                f"the @deprecated markers ({markers})",
            )
        elif markers:
            add(
                "migration-guide.json",
                PlannedAction.WRITE,
                f"derived from the @deprecated markers ({markers})",
            )

        changelog = self.declared_changelog()
        if changelog is not None:
            add(MIRI_CHANGELOG_FILE, PlannedAction.WRITE, changelog.reason())

        add("README.md", PlannedAction.WRITE, "always regenerated")
        return tuple(planned)

    def _planned_path(self, name: str) -> Path:
        """Where one planned document lands.

        Args:
            name: The file name from the plan.

        Returns:
            Its absolute path. `_miri.py` and `__init__.py` are the
            exceptions: they are in the package directory itself, not the
            metadata directory — which is exactly the kind of detail a dry
            run has to get right to be worth reading.
        """
        if name in PACKAGE_FILES:
            base = self.package_dir or self.project_path
            return base / name
        return self.output_dir / name

    def generate_all_metadata(
        self,
        from_tests: bool = False,
        include_api_graph: bool = False,
        include_complexity: bool = True,
    ) -> DocumentsWritten:
        """Generate all metadata files.

        Executes the plan from :meth:`plan_metadata` and nothing else, so
        a dry run of the same arguments names exactly this work.

        Args:
            from_tests: Extract patterns from test files
            include_api_graph: Generate API relationship graph
            include_complexity: Include complexity analysis

        Returns:
            Dict mapping file types to success status
        """
        plan = self.plan_metadata(
            from_tests=from_tests,
            include_api_graph=include_api_graph,
            include_complexity=include_complexity,
        )
        return self.execute_plan(
            plan, from_tests=from_tests, include_complexity=include_complexity
        )

    def execute_plan(
        self,
        plan: tuple[PlannedDocument, ...],
        *,
        from_tests: bool = False,
        include_complexity: bool = True,
    ) -> DocumentsWritten:
        """Carry out a plan this generator made, and nothing else.

        Split from `generate_all_metadata` so a caller that showed a plan
        can execute that plan rather than a fresh one: the confirmation an
        agent gives binds the plan it was shown.

        Args:
            plan: The documents to write, from `plan_metadata`.
            from_tests: Extract patterns from test files.
            include_complexity: Include complexity analysis.

        Returns:
            Each planned document's name and whether it succeeded.
        """
        # Ensure output directory exists
        self.output_dir.mkdir(parents=True, exist_ok=True)

        # Every value here is a zero-argument writer. `dict[str, Any]`
        # meant the type checker could not say so, and the lookup below
        # is `executors[entry.name]()` — an entry the plan names with no
        # writer raises KeyError inside the `except Exception` and is
        # reported as "Failed to generate", which reads like the writer
        # ran and failed rather than like it does not exist.
        executors: dict[str, Callable[[], None]] = {
            "sdk-manifest.json": lambda: self.generate_sdk_manifest(
                include_complexity=include_complexity
            ),
            "usage-patterns.json": lambda: self.generate_usage_patterns(
                from_tests=from_tests, include_complexity=include_complexity
            ),
            "api-graph.json": self.generate_api_graph,
            "lifecycle.json": self.generate_lifecycle,
            "migration-guide.json": self.generate_migration_guide,
            MIRI_CHANGELOG_FILE: self.generate_changelog,
            DISCOVERY_MODULE: self.generate_discovery_module,
            PACKAGE_INIT: self.add_discovery_import,
            "README.md": self.generate_agent_readme,
        }

        results: dict[str, bool] = {}
        for entry in plan:
            # A withdrawn document is deleted, not written, so it has no
            # entry in `executors` and must be handled before the lookup
            # or it reads as a missing writer.
            if entry.is_removal():
                target = self._planned_path(entry.name)
                target.unlink(missing_ok=True)
                results[entry.name] = True
                continue
            writer = executors.get(entry.name)
            if writer is None:
                # The plan named a document with no writer. That is a
                # bug here, not a failure of the document, and saying
                # so is the difference between "this run went wrong"
                # and "this build is broken".
                print(
                    f"No writer for planned document {entry.name}",
                    file=sys.stderr,
                )
                results[entry.name] = False
                continue
            try:
                writer()
                results[entry.name] = True
            except Exception as e:
                print(f"Failed to generate {entry.name}: {e}", file=sys.stderr)
                results[entry.name] = False
        return results

    def generate_migration_guide(self) -> None:
        """Write migration-guide.json with deprecations derived from the markers.

        A shipped guide keeps everything but its deprecations, their
        summary count and its stamp. Without one, a guide is started from
        the release line before this one to this release, listing only
        what the markers declare; the producer adds the rest, and later
        runs keep it.

        Raises:
            ValueError: When the shipped guide is not a JSON object, or
                the declared version is not PEP 440.
        """
        path = self.output_dir / "migration-guide.json"
        deprecations = self.derived_deprecations()
        if path.exists():
            shipped = GuideOnDisk.read(json.loads(path.read_text(encoding="utf-8")))
            if shipped is None:
                raise ValueError(f"{path.name} is not a JSON object")
            atomic_write_json(path, shipped.with_deprecations(deprecations))
            return
        version = read_package_info(self.package_dir, self.project_path).version
        guide = MigrationBuilder().build_migration_guide(
            from_version=previous_release_line(version),
            to_version=version,
            changes=ChangeSets(
                deprecations=[
                    Deprecation.model_validate(entry) for entry in deprecations
                ]
            ),
        )
        atomic_write_json(path, guide)

    def declared_changelog(self) -> ChangelogForWheel | None:
        """What this version ships of the changelog the project declares.

        Returns:
            It, or None when `[tool.miri.changelog]` isn't there.

        Raises:
            ChangelogSourceError: When the changelog can't ship.
        """
        source = ChangelogSource.declared_in(
            self.project_path, self.output_dir / MIRI_CHANGELOG_FILE
        )
        if source is None:
            return None
        version = read_package_info(self.package_dir, self.project_path).version
        return source.for_version(version)

    def generate_changelog(self) -> None:
        """Write the project's own changelog.json, stamped with this build.

        Raises:
            ChangelogSourceError: When the changelog can't ship.
        """
        changelog = self.declared_changelog()
        if changelog is None:
            return
        atomic_write_json(self.output_dir / MIRI_CHANGELOG_FILE, changelog.document())

    def derived_deprecations(self) -> list[JsonObject]:
        """The guide's deprecations, as the package's markers declare them.

        Returns:
            One migration-guide entry per PEP 702 marker in the package,
            ordered by file and line.
        """
        return deprecations_for_migration_guide(self.package_dir)

    def _declared_exclusions(self) -> tuple[str, ...]:
        """Source globs `[tool.miri] exclude` keeps out of the metadata.

        Returns:
            The declared patterns, empty when the project declares none.
        """
        document = PyprojectDocument.read(self.project_path)
        return document.miri_settings().exclude if document is not None else ()

    def _cli_module_prefixes(self) -> frozenset[str]:
        """First-level package subtrees hosting the CLI surface (§5.4).

        The conventional ``cli`` subpackage is always excluded; the
        modules behind ``[project.scripts]`` console-script targets add
        their first-level subtree (e.g. ``miri = miri_py.app.cli:main``
        adds ``app``).

        Returns:
            First-level directory/module names to exclude from the
            importable-surface collections.
        """
        prefixes = {CLI_SURFACE_DIR_NAME}
        package = self.package_dir.name if self.package_dir else ""
        document = PyprojectDocument.read(self.project_path)
        if document is None:
            return frozenset(prefixes)
        for target in document.console_scripts().values():
            module_path = str(target).split(":", 1)[0]
            parts = module_path.split(".")
            if len(parts) > 1 and parts[0] == package:
                prefixes.add(parts[1])
        return frozenset(prefixes)

    def _find_package_directory(self) -> Path | None:
        """The package directory this project contains.

        Delegates to the shared search. The policy it used to hold — a
        candidate must contain `__init__.py`, and an existing `src/` is
        authoritative — lives there now, so `MiriValidator` gets it too
        rather than keeping the version without the fix.

        Returns:
            The package directory, or None when no importable candidate
            exists.
        """
        return find_package_directory(self.project_path)

    def _determine_metadata_directory(self) -> Path:
        """Determine the appropriate directory for MIRI metadata.

        For source projects: package/agent-metadata (the MIRI Standard's
        required location — checks MIRI-PY-006…013 look here)
        For installed packages: the .dist-info directory

        Returns:
            Path where MIRI metadata should be written
        """

        # A build-context branch stood here: it computed build/ and dist/
        # paths, tested them, and did nothing (`pass`) with a comment
        # about future enhancement. Removed rather than kept with named
        # constants — dressing dead code in constants makes it look
        # deliberate. `ProjectDirectory.is_build_output` names those two
        # directories if a real branch ever needs them.

        # Check if this is an installed package with .dist-info
        if self.package_dir and self.package_dir.parent.name == SITE_PACKAGES_DIR:
            # This is an installed package - look for .dist-info directory
            site_packages = self.package_dir.parent
            package_name = self.package_dir.name

            # Find corresponding .dist-info directory
            dist_info_dirs = list(
                site_packages.glob(f"{package_name}-*{DIST_INFO_SUFFIX}")
            )
            if not dist_info_dirs:
                # Try with underscores replaced with hyphens
                alt_name = package_name.replace("_", "-")
                dist_info_dirs = list(
                    site_packages.glob(f"{alt_name}-*{DIST_INFO_SUFFIX}")
                )

            if dist_info_dirs:
                # Use the .dist-info directory for installed packages
                return dist_info_dirs[0]

        # Default: package/agent-metadata — the standard's required location.
        return self.package_dir / AGENT_METADATA_DIR
