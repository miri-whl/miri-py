"""Writing the five documents that make up agent-metadata.

The SDK manifest, usage patterns, lifecycle, API graph, discovery module
and agent README. Each reads the analyzed source, hands it to a builder,
and writes the result atomically; together they were 337 lines of a
915-line class whose other work is planning and orchestration.

A mixin rather than a collaborator: every method here reads state
MetadataGenerator owns — the output directory, the
parsers and the four builders — and splitting that ownership is a larger
change than this move. The dependencies are named in the class docstring
instead of left implicit.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Final

from miri_framework.foreign import Foreign

from .....constants.files import FILE_EXT_PY, FILE_PACKAGE_INIT, ProjectDirectory
from .....constants.metadata import (
    FIELD_PATTERNS,
    MIRI_CHANGELOG_FILE,
    MIRI_MANIFEST_FILE,
)
from .....core.json_types import JsonObject
from .....core.lifecycle import SupportBlock
from .....core.pyproject import LifecycleTable, PyprojectDocument
from ..api_index import ApiIndexEntry
from ..builders.api_graph_builder import ApiGraphBuilder
from ..builders.manifest_builder import collect_source_evidence
from ..parsers.analysis import ClassAnalysis, FileAnalysis, FunctionAnalysis
from ..types import ExampleMetadata
from .atomic import atomic_write_json, atomic_write_text
from .index_assembly import ModuleContribution, assemble
from .package_facts import read_package_info
from .summaries import ManifestSummary as ManifestSummary
from .summaries import PatternsSummary as PatternsSummary
from .templates import ArtifactTemplate, discovery_marker

# A leading underscore marks a name as not part of the public API.
PRIVATE_PREFIX: Final[str] = "_"

if TYPE_CHECKING:
    from ..builders.lifecycle_builder import LifecycleBuilder
    from ..builders.manifest_builder import ManifestBuilder
    from ..builders.patterns_builder import PatternsBuilder
    from ..parsers.ast_parser import MiriASTParser
    from ..parsers.example_extractor import ExampleExtractor
    from .entries import ApiEntryBuilder
    from .source_selection import SourceSelection


def _with_import_block(source: str, block: str) -> str:
    """Insert the discovery imports where an import belongs.

    The block used to be appended to the end of the file, which left it
    below other statements and therefore in breach of E402. It carried
    `# noqa: F401,E402` to silence that, and a project whose CI forbids
    new suppressions could not take the generated file at all.

    F401 is handled by the template, which re-exports explicitly with
    `name as name`. E402 is handled here, by placing the block after the
    last top-level import instead of after everything. A file with no
    imports gets it after the module docstring.

    Args:
        source: The existing `__init__.py` text.
        block: The import block to insert.

    Returns:
        The new file contents.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        # Not parseable: appending is the only safe thing left, and the
        # producer has a bigger problem than lint placement.
        return source.rstrip("\n") + "\n" + block

    anchors = [
        node
        for node in tree.body
        if isinstance(node, ast.Import | ast.ImportFrom)
        or (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant))
    ]
    if not anchors:
        return block.lstrip("\n") + "\n" + source.lstrip("\n")

    lines = source.splitlines(keepends=True)
    after = max(node.end_lineno or node.lineno for node in anchors)
    head, tail = lines[:after], lines[after:]
    return "".join(head) + block + "".join(tail)


class DocumentGeneration:
    """Generating and writing the agent-metadata documents.

    A mixin. MetadataGenerator supplies every attribute below; they are
    annotated rather than left implicit so this half's contract is stated
    where it is used. Annotations only — an assignment would shadow what
    __init__ sets.

    Attributes:
        project_path: Root of the project being described.
        package_dir: The package directory the documents describe.
        output_dir: Where the documents are written.
        unreadable_sources: Parse failures collected during this run.
        entries: Builds one API index entry from one AST analysis.
        sources: Answers which files the metadata describes.
        ast_parser: Reads source into analysis dicts.
        example_extractor: Pulls usage examples out of docstrings.
        manifest_builder: Assembles the SDK manifest.
        patterns_builder: Assembles the usage patterns document.
        lifecycle_builder: Assembles the lifecycle document.
    """

    project_path: Path
    package_dir: Path
    output_dir: Path
    #: Files the AST walk could not read this run, newest first. A
    #: generated manifest that silently omits a module is a manifest
    #: that lies about its own coverage, so the generator refuses to
    #: finish rather than writing one.
    unreadable_sources: list[str]
    entries: ApiEntryBuilder
    sources: SourceSelection
    ast_parser: MiriASTParser
    example_extractor: ExampleExtractor
    manifest_builder: ManifestBuilder
    patterns_builder: PatternsBuilder
    lifecycle_builder: LifecycleBuilder

    def generate_discovery_module(self) -> None:
        """Generate the package's MIRI discovery APIs (spec §6.1).

        Writes ``_miri.py`` with the seven required functions, all graceful
        under stripped metadata (MIRI-PY-040). The package ``__init__.py``
        imports them through :meth:`add_discovery_import`, its own entry in
        the plan, so a plan lists that file whenever a run would change it.
        """
        if not self.package_dir:
            raise ValueError("Package directory not found")
        module_path = self.package_dir / "_miri.py"
        atomic_write_text(module_path, ArtifactTemplate.DISCOVERY_MODULE.read())

    def needs_discovery_import(self) -> bool:
        """Whether the package ``__init__.py`` lacks the discovery imports.

        Returns:
            True when :meth:`add_discovery_import` would change the file.
        """
        if not self.package_dir:
            return False
        init_path = self.package_dir / "__init__.py"
        init_text = init_path.read_text() if init_path.exists() else ""
        return discovery_marker() not in init_text

    def add_discovery_import(self) -> None:
        """Import the discovery APIs at package level (MIRI-PY-036).

        Inserts the marked import block into the package ``__init__.py``,
        once: a file that has the marker is left as it is.
        """
        if not self.package_dir:
            raise ValueError("Package directory not found")
        if not self.needs_discovery_import():
            return
        init_path = self.package_dir / "__init__.py"
        init_text = init_path.read_text() if init_path.exists() else ""
        import_block = ArtifactTemplate.DISCOVERY_IMPORT_BLOCK.read()
        atomic_write_text(init_path, _with_import_block(init_text, import_block))

    def generate_lifecycle(self) -> None:
        """Generate agent-metadata/lifecycle.json (lifecycle-v1).

        Identity, advisory sources, update check, and support status per the
        Lifecycle and Security Metadata specification, with open-source
        defaults derived from pyproject.toml. The document is schema-validated
        by the builder before it is written.
        """
        package_info = read_package_info(self.package_dir, self.project_path)
        # A declared security policy is where an agent — or a human —
        # is told to report a vulnerability. Omitting the key entirely is
        # better than pointing at a dead URL, so it is passed only when
        # the project actually names one (MIRI-PY-027).
        support = SupportBlock(security_policy=package_info.security_policy)
        # Everything below `support` used to be left to the builder's
        # open-source defaults, so a wheel that is never published to
        # PyPI still claimed a PyPI registry, public OSV as an
        # authoritative advisory source, and the PyPI JSON API as its
        # update check. The lifecycle MUSTs passed on those claims.
        # `[tool.miri.lifecycle]` is where a producer states the truth;
        # the builder has always accepted every one of these.
        # Imported here rather than at module scope: lifecycle_builder
        # imports this package, so a top-level import closes a cycle.
        from ..builders.lifecycle_builder import DISTRIBUTION_OPEN_SOURCE

        lifecycle = self._lifecycle_config()
        # A key either table does not define is accepted and ignored, so
        # a producer who misspelled `purl` — or the `lifecycle` table
        # itself — gets the PyPI defaults written back at them in
        # silence. Said here as well as at validation because this is
        # the moment the false claim reaches the file, and `miri build`
        # does not have to have validated first.
        for unknown in self._lifecycle_misspellings():
            print(f"Warning: {unknown}", file=sys.stderr)
        document = self.lifecycle_builder.build(
            package_name=package_info.name,
            version=package_info.version,
            source_repository=package_info.repository,
            support=support.to_wire(),
            distribution=lifecycle.distribution or DISTRIBUTION_OPEN_SOURCE,
            purl=lifecycle.purl,
            registry=lifecycle.registry,
            advisory_sources=lifecycle.advisory_sources,
            update_check=lifecycle.update_check,
            vex=lifecycle.vex,
            artifact_kind=lifecycle.artifact_kind,
        )
        self.output_dir.mkdir(parents=True, exist_ok=True)
        output_path = self.output_dir / "lifecycle.json"
        atomic_write_json(output_path, document)

    def _lifecycle_misspellings(self) -> tuple[str, ...]:
        """Keys the lifecycle tables accepted but will not read.

        Returns:
            One message per key, empty when every key is recognised.
        """
        document = PyprojectDocument.read(self.project_path)
        if document is None or document.miri is None:
            return ()
        lifecycle = document.miri.lifecycle
        return tuple(
            key.message()
            for key in document.miri.unknown_keys()
            + (lifecycle.unknown_keys() if lifecycle is not None else ())
        )

    def _lifecycle_config(self) -> LifecycleTable:
        """What `[tool.miri.lifecycle]` declares.

        Every field defaults to None, and the builder reads None as "not
        declared", so a project that says nothing behaves exactly as it
        did before this table existed.

        Returns:
            The declared table, or an empty one.
        """
        document = PyprojectDocument.read(self.project_path)
        if document is None or document.miri is None:
            return LifecycleTable()
        return document.miri.lifecycle or LifecycleTable()

    def generate_sdk_manifest(self, include_complexity: bool = True) -> None:
        """Generate SDK manifest from source code.

        Args:
            include_complexity: Include complexity analysis

        Raises:
            ValueError: If the package directory could not be found.
        """
        self.output_dir.mkdir(parents=True, exist_ok=True)
        manifest_path = self.output_dir / MIRI_MANIFEST_FILE

        print("Analyzing source code for SDK manifest...", file=sys.stderr)

        if not self.package_dir:
            raise ValueError("Package directory not found")

        package_info = read_package_info(self.package_dir, self.project_path)
        source_files = self.sources.describable_sources()

        # A bare-name key keeps one definition per name, so until 0.8.0
        # a name defined in two modules lost one and the document said
        # nothing. We reported the count and could do no more, because
        # the key space had nowhere to put the loser. It has now:
        # `assemble` adds a module entry carrying `members` wherever a
        # name collides, and every bare key a consumer already reads
        # stays exactly where it was.
        assembled = assemble(
            [
                self._contribution_of(source_file, include_complexity)
                for source_file in source_files
            ],
            self.package_dir.name,
        )
        api_index = assembled.index
        note = assembled.describe_collisions()
        if note:
            print(note, file=sys.stderr)

        # Build manifest; configuration/error sections come only from
        # AST-evidenced facts in the same source files.
        quickstart = self.package_dir / ProjectDirectory.EXAMPLES / "quickstart.py"
        manifest = self.manifest_builder.build_manifest(
            package_info=package_info.model_dump(),
            api_index=api_index,
            include_complexity=include_complexity,
            evidence=collect_source_evidence(source_files, root=self.package_dir),
            import_name=self.package_dir.name,
            quickstart_source=(
                quickstart.read_text(encoding="utf-8") if quickstart.is_file() else ""
            ),
            exclude=self.sources.narrowing_patterns(),
        )

        # Refused, not warned. `surface_coverage` is absent from this
        # document, which 0.8.0 reads as "describes the whole
        # importable surface" — a claim this run cannot support, and
        # the standard offers no value meaning "could not read it all".
        # Writing the manifest anyway shipped that false claim with a
        # stderr warning as its only trace, and the reporter asked for
        # exactly this: "fail, or at least list the skipped files".
        if self.unreadable_sources:
            raise ValueError(
                "cannot describe the whole surface: "
                f"{len(self.unreadable_sources)} source file(s) did not parse "
                f"({'; '.join(self.unreadable_sources)}). The usual cause is "
                "an interpreter older than the source — PEP 695 `type` "
                "aliases need 3.12. Install miri on an interpreter that can "
                "read your package, or scope the files out with "
                "[tool.miri] exclude so the manifest declares what it covers."
            )

        atomic_write_json(manifest_path, manifest)
        print(f"✓ SDK manifest generated: {manifest_path}", file=sys.stderr)

    def _contribution_of(
        self, source_file: Path, include_complexity: bool
    ) -> ModuleContribution:
        """One module's definitions, with the module's own identity.

        `_entries_in` answers what a file defines; this answers where,
        which is what a `module`-typed entry needs to exist at all.

        Args:
            source_file: The file to analyse.
            include_complexity: Include complexity analysis.

        Returns:
            Its contribution to the index.
        """
        return ModuleContribution(
            dotted=self._dotted_module(source_file),
            purpose=self._module_purpose(source_file),
            entries=self._entries_in(source_file, include_complexity),
        )

    def _dotted_module(self, source_file: Path) -> str:
        """The module path a source file installs as.

        Args:
            source_file: A file under the package directory.

        Returns:
            `builders.manifest_builder`, and the empty string for the
            package's own `__init__.py`.
        """
        relative = source_file.relative_to(self.package_dir)
        parts = list(relative.parts)
        if parts[-1] == FILE_PACKAGE_INIT:
            parts.pop()
        else:
            parts[-1] = parts[-1].removesuffix(FILE_EXT_PY)
        return ".".join(parts)

    def _module_purpose(self, source_file: Path) -> str:
        """A module's docstring first line, or empty.

        Args:
            source_file: The file to read.

        Returns:
            The summary line, empty when the module states none or
            cannot be parsed. Never invented: a module entry with no
            stated purpose says so.
        """
        try:
            tree = ast.parse(source_file.read_text(encoding="utf-8"))
        except (OSError, SyntaxError, ValueError):
            return ""
        docstring = ast.get_docstring(tree)
        return docstring.strip().splitlines()[0] if docstring else ""

    def _entries_in(
        self, source_file: Path, include_complexity: bool
    ) -> dict[str, ApiIndexEntry]:
        """The api_index entries one source file contributes.

        Args:
            source_file: The file to analyse.
            include_complexity: Include complexity analysis.

        Returns:
            Its entries, or none when the file could not be analysed.
        """
        try:
            file_analysis = self.ast_parser.analyze_file(source_file)
        except Exception as error:
            # A source file can fail to analyse in any number of ways,
            # and one bad file must not stop the sweep.
            print(f"Warning: Could not analyze {source_file}: {error}", file=sys.stderr)
            return {}

        # A file that would not parse used to be handled by probing for
        # a key; now the two outcomes are different types and the
        # failure has to be answered.
        if not isinstance(file_analysis, FileAnalysis):
            # Recorded, not just printed. A file this interpreter cannot
            # parse is dropped from `api_index`, and the manifest then
            # omits `surface_coverage`, which 0.8.0 reads as a claim to
            # describe the WHOLE importable surface. So a warning on
            # stderr was the only trace of a document asserting
            # completeness over a package it could not read
            # (miri-py #30). The usual cause is an interpreter older
            # than the source: PEP 695 `type` aliases need 3.12.
            self.unreadable_sources.append(file_analysis.error)
            print(f"Warning: {file_analysis.error}", file=sys.stderr)
            return {}

        entries: dict[str, ApiIndexEntry] = {
            name: self.entries.build_class(name, info, source_file, include_complexity)
            for name, info in file_analysis.classes.items()
        }

        for name, info in file_analysis.functions.items():
            if name.startswith(PRIVATE_PREFIX):
                continue
            if self.entries.is_cli_surface(info):
                # click decorators wrap the function into a Command
                # object whose real signature is not the declared
                # parameters; the CLI surface belongs to --describe, not
                # the library api_index (MIRI-PY-036 verifies entries
                # against inspect.signature).
                continue
            entries[name] = self.entries.build_function(
                name, info, source_file, include_complexity
            )

        return entries

    def generate_usage_patterns(
        self, from_tests: bool = False, include_complexity: bool = True
    ) -> None:
        """Generate usage patterns from examples and optionally tests.

        Args:
            from_tests: Extract patterns from test files
            include_complexity: Include complexity analysis
        """
        # Ensure output directory exists
        self.output_dir.mkdir(parents=True, exist_ok=True)

        patterns_path = self.output_dir / "usage-patterns.json"

        print("Extracting usage patterns...", file=sys.stderr)

        patterns = []

        # Extract from examples
        if not self.package_dir:
            raise ValueError("Package directory not found")
        examples_dir = self.package_dir / ProjectDirectory.EXAMPLES
        if examples_dir.exists():
            # `include_complexity` was passed positionally into this
            # call's second parameter, which is `include_tests` — the
            # protocol declares `(directory, include_complexity)` and
            # the implementation declares
            # `(directory, include_tests, include_docs)`. Both are
            # bools, so it bound silently and meant something else:
            # generating with complexity off skipped test examples.
            # Complexity is a `build_patterns` concern, applied below.
            example_patterns = self.example_extractor.extract_from_directory(
                examples_dir
            )
            patterns.extend(example_patterns)

        # Extract from tests if requested
        if from_tests:
            tests_dir = self.project_path / ProjectDirectory.TESTS
            if tests_dir.exists():
                test_patterns = self.example_extractor.extract_from_tests(
                    tests_dir, include_complexity
                )
                patterns.extend(test_patterns)

        # Build usage patterns document. The extractor's list is mixed:
        # pattern records for source files, `ExampleMetadata` for
        # documentation. The second is flattened here rather than in the
        # builder, so the document keeps the shape it had when that
        # model was a `TypedDict` and arrived as a bare dict.
        usage_patterns = self.patterns_builder.build_patterns(
            patterns=[
                entry.as_pattern_record()
                if isinstance(entry, ExampleMetadata)
                else entry
                for entry in patterns
            ],
            include_complexity=include_complexity,
        )

        # A generator must not manufacture the artifact its own linter
        # rejects. MIRI-PY-008 fires on `patterns: []` — the vacuous
        # shape this project proposed to the committee and which the
        # standard adopted — so writing one here produced a document
        # that looked generated and failed on the next `miri score`.
        # Refusing is the honest answer: an empty extraction means there
        # was nothing to extract FROM, and only a human can fix that.
        # Reported by the standards team, who could not use the
        # generator at all and authored the document by hand.
        if not usage_patterns.get(FIELD_PATTERNS):
            raise ValueError(
                "no usage patterns could be extracted from "
                f"{self.package_dir}: writing an empty `patterns` array "
                "would produce a document the usage-patterns check fails. "
                "Add runnable "
                f"files under {ProjectDirectory.EXAMPLES}/, or author "
                f"{patterns_path.name} by hand — a pattern needs id, name, "
                "description, complexity, category and code."
            )

        # Write patterns
        atomic_write_json(patterns_path, usage_patterns)

        print(f"✓ Usage patterns generated: {patterns_path}", file=sys.stderr)

    def generate_api_graph(self) -> None:
        """Generate the API relationship graph from AST analysis.

        Nodes are the package's public classes and functions; edges are
        the relationships the source declares (in-package inheritance and
        annotated return types). Raises when no package directory exists.
        """
        self.output_dir.mkdir(parents=True, exist_ok=True)
        graph_path = self.output_dir / "api-graph.json"

        print("Generating API relationship graph...", file=sys.stderr)

        if not self.package_dir:
            raise ValueError("Package directory not found")

        classes: dict[str, ClassAnalysis] = {}
        functions: dict[str, FunctionAnalysis] = {}
        for source_file in self.sources.describable_sources():
            try:
                file_analysis = self.ast_parser.analyze_file(source_file)
                # A file that would not parse used to be handled by
                # probing for a key; now the two outcomes are
                # different types and the failure has to be answered.
                if not isinstance(file_analysis, FileAnalysis):
                    print(f"Warning: {file_analysis.error}", file=sys.stderr)
                    continue
            except Exception as e:
                print(f"Warning: Could not analyze {source_file}: {e}", file=sys.stderr)
                continue
            classes.update(file_analysis.classes)
            functions.update(
                {
                    name: info
                    for name, info in file_analysis.functions.items()
                    if info.is_public()
                }
            )

        api_graph = ApiGraphBuilder().build(classes, functions)

        atomic_write_json(graph_path, api_graph.as_document())

        print(
            f"✓ API graph generated: {graph_path} "
            f"({len(api_graph.nodes)} nodes, {len(api_graph.edges)} edges)",
            file=sys.stderr,
        )

    def generate_agent_readme(self) -> None:
        """Generate the agent-metadata README describing the real files.

        The README documents only files that exist on disk, with structures
        matching the generated documents and the vendored schemas. It makes
        no capability claims the metadata does not evidence, and contains
        no prompt text for agents to ingest.
        """
        self.output_dir.mkdir(parents=True, exist_ok=True)

        readme_path = self.output_dir / "README.md"

        print("Generating agent README...", file=sys.stderr)

        manifest = self._load_metadata_json("sdk-manifest.json")
        patterns = self._load_metadata_json("usage-patterns.json")

        # The DISTRIBUTION name, not the directory's. A build that
        # generates into `.generated/client-sdk-miri` titled the shipped
        # README `# client-sdk-miri agent metadata`, naming a build
        # directory the reader has never seen instead of the package
        # they installed (reported against 0.8.5, true of 0.8.4 too).
        # The directory name remains the fallback: a tree with no
        # pyproject still has to produce a README.
        document = PyprojectDocument.read(self.project_path)
        declared = document.project.name if document and document.project else ""
        if not declared and document and document.poetry:
            declared = document.poetry.name or ""
        package_name = declared or self.project_path.name
        # The import name is NOT the distribution name. The template
        # writes `files("${import_name}")`, and a hyphenated
        # distribution is never importable: giving the title its proper
        # name and then reusing that variable here turned a working
        # `files("my_package")` into `files("my-package")`, which
        # raises. The directory remains the fallback, as it was.
        import_name = (
            self.package_dir.name if self.package_dir else self.project_path.name
        )
        # These come off disk, so their shape is a claim rather than a
        # guarantee — a hand-edited manifest can put anything under any
        # key. The two slices absorb that: a key of the wrong type reads
        # as absent, which is what the `isinstance` guards here did one
        # key at a time.
        summary = ManifestSummary.of(manifest)
        patterns_summary = PatternsSummary.of(patterns)

        version = summary.version
        num_classes = summary.class_count()
        num_functions = summary.function_count()
        num_patterns = patterns_summary.count()

        # Inventory only the files actually present in the directory.
        inventory_rows = []
        if manifest is not None:
            inventory_rows.append(
                f"| `sdk-manifest.json` | API index: {num_classes} classes, "
                f"{num_functions} functions, plus a quick reference |"
            )
        if patterns is not None:
            inventory_rows.append(
                f"| `usage-patterns.json` | {num_patterns} usage pattern(s) "
                "extracted from the package's examples |"
            )
        for basename, description in (
            ("lifecycle.json", "Support status, advisory sources, update check"),
            ("migration-guide.json", "Changes from the prior release line"),
            (MIRI_CHANGELOG_FILE, "What each release changed, newest first"),
            # Only rendered when the file is present, which after 0.7.3
            # means someone asked for it explicitly: the document is
            # withdrawn and the row should not read as current.
            (
                "api-graph.json",
                "Declared API relationships — WITHDRAWN in standard 0.7.3; "
                "the Discovery Contract reads the declared code index instead",
            ),
        ):
            if (self.output_dir / basename).exists():
                inventory_rows.append(f"| `{basename}` | {description} |")
        inventory = "\n".join(inventory_rows) if inventory_rows else "_(none yet)_"

        readme_content = ArtifactTemplate.AGENT_README.render(
            package_name=package_name,
            version=version,
            inventory=inventory,
            import_name=import_name,
        )

        atomic_write_text(readme_path, readme_content)

        print(f"✓ Agent README generated: {readme_path}", file=sys.stderr)

    def _load_metadata_json(self, basename: str) -> JsonObject | None:
        """Load one generated metadata document from the output directory.

        Args:
            basename: The metadata file name (e.g. "sdk-manifest.json").

        Returns:
            The parsed document, or None when absent or unparsable.
        """
        try:
            text = (self.output_dir / basename).read_text()
        except (OSError, ValueError):
            return None
        document = Foreign.parse(text)
        return None if document is None else document.as_written()
