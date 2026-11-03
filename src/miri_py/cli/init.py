"""
Init command implementation for miri-py CLI

Handles project initialization and MIRI Standard setup using Rich for output.
"""

from enum import StrEnum
from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict, Field
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

from ..constants.cli import InitTemplate
from ..constants.files import ProjectDirectory
from ..core.generation.templates import ArtifactTemplate, discovery_marker
from ..core.package_layout import (
    detect_package_name,
    has_miri_config,
    locate_named_package,
)
from ..core.templates import ProjectTemplates


class InitEntryKind(StrEnum):
    """What an init plan entry creates."""

    DIRECTORY = "directory"
    FILE = "file"


class InitPlan(BaseModel):
    """One thing `miri init` would create.

    Attributes:
        skipped_if_present: True for entries init leaves alone when they
            already exist. A preview that showed these as unconditional
            writes would overstate what the run does to a project that is
            already partly set up.
    """

    model_config = ConfigDict(frozen=True)

    path: str = Field(default="")
    kind: InitEntryKind = Field(default=InitEntryKind.FILE)
    exists: bool = Field(default=False)
    skipped_if_present: bool = Field(default=False)

    def action(self) -> str:
        """What would happen to this entry.

        Returns:
            A short verb for a reader of the preview.
        """
        if self.exists and self.skipped_if_present:
            return "keep"
        if self.exists:
            return "overwrite"
        return "create"


console = Console()


def init_command(
    template: str = "basic",
    force: bool = False,
    package_name: str | None = None,
    compliance_level: str = "partial",
    verbose: bool = False,
    project_path: Path | None = None,
    quiet: bool = False,
    failure_reasons: list | None = None,
) -> int:
    """Initialize MIRI Standard in existing project.

    Args:
        template: Project template to use
        force: Overwrite existing MIRI configuration
        package_name: Package name (auto-detected if not provided)
        compliance_level: Target compliance level
        verbose: Enable verbose output
        project_path: Project directory; current directory when None
        quiet: Suppress console output (machine-output callers)
        failure_reasons: When given, failure explanations are appended so a
            quiet caller can still report why initialization failed

    Returns:
        Exit code (0 for success, 1 for failure)
    """
    project_path = project_path or Path.cwd()

    def _fail(reason: str) -> None:
        if failure_reasons is not None:
            failure_reasons.append(reason)

    try:
        # Detect or get package name
        detected_name = _detect_package_name(project_path)
        final_package_name = package_name or detected_name

        if not final_package_name:
            _fail("Could not detect package name; specify with --package-name")
            if not quiet:
                console.print("[red]❌ Could not detect package name.[/red]")
                console.print(
                    "Please specify with: [bold]--package-name your_package[/bold]"
                )
            return 1

        # Show initialization info
        if not quiet:
            console.print(
                Panel(
                    f"Package: [bold]{final_package_name}[/bold]\n"
                    f"Template: [bold]{template}[/bold]\n"
                    f"Compliance: [bold]{compliance_level}[/bold]",
                    title="[bold]🚀 MIRI Initialization[/bold]",
                    border_style="green",
                )
            )

        # Check for existing MIRI configuration
        if has_miri_config(project_path) and not force:
            _fail("MIRI configuration already exists; use --force to overwrite")
            if not quiet:
                console.print("[yellow]⚠ MIRI configuration already exists.[/yellow]")
                console.print("Use [bold]--force[/bold] to overwrite.")
            return 1

        # Initialize MIRI structure with progress
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console,
            disable=quiet,
        ) as progress:
            task1 = progress.add_task("Creating directory structure...", total=None)
            _create_directory_structure(project_path, final_package_name, template)
            progress.update(task1, description="✅ Directory structure created")

            task2 = progress.add_task("Updating pyproject.toml...", total=None)
            _update_pyproject_toml(project_path, final_package_name)
            progress.update(task2, description="✅ Configuration updated")

            task3 = progress.add_task("Creating initial files...", total=None)
            skipped = _create_initial_files(
                project_path, final_package_name, template, force=force
            )
            progress.update(task3, description="✅ Initial files created")

        # Show success message with next steps
        if not quiet:
            console.print("\n[green]🎉 MIRI Standard initialized successfully![/green]")

            # Create next steps table
            table = Table(show_header=False, box=None, padding=(0, 1))
            table.add_row("1.", "Review generated files in your package directory")
            # Both commands take a PACKAGE_PATH and exit 2 without one,
            # so the panel prints the argument rather than a command a
            # reader has to repair before it runs.
            table.add_row("2.", "[bold]miri validate .[/bold] - Check compliance")
            table.add_row("3.", "[bold]miri generate .[/bold] - Create agent metadata")
            table.add_row("4.", "Commit changes to version control")

            console.print(
                Panel(table, title="[bold]Next Steps[/bold]", border_style="blue")
            )

            if skipped:
                console.print(
                    f"\n[yellow]Left {len(skipped)} existing file(s) "
                    "untouched[/yellow] — use [bold]--force[/bold] to replace:"
                )
                for path in skipped:
                    console.print(f"  {path}")

        return 0

    except Exception as e:
        _fail(f"Initialization failed: {e}")
        if not quiet:
            console.print(f"[red]❌ Initialization failed: {e}[/red]")
            if verbose:
                console.print_exception()
        return 1


# The shared detector, under the name this module's callers and the
# tests that patch it already use.
_detect_package_name = detect_package_name


def plan_init(
    project_path: Path, package_name: str, template: str
) -> tuple[InitPlan, ...]:
    """Everything `init` would create, in the order it would create them.

    The directory and file creators read this plan rather than each
    re-deriving the template branching, so a preview and a real run
    cannot describe different work (MIRI-CLI-039).

    Args:
        project_path: The project root.
        package_name: The package being initialized.
        template: The chosen project template.

    Returns:
        The planned directories and files.
    """
    package_dir = locate_named_package(project_path, package_name)
    if package_dir is None:
        return ()

    planned: list[InitPlan] = []
    for directory in _planned_directories(package_dir, template):
        planned.append(
            InitPlan(
                path=str(directory),
                kind=InitEntryKind.DIRECTORY,
                exists=directory.exists(),
            )
        )
        named = ProjectDirectory.named(directory.name)
        if (
            named is not None
            and named.scaffolded_as_package()
            and not named.has_templated_init()
        ):
            marker = directory / "__init__.py"
            planned.append(
                InitPlan(
                    path=str(marker),
                    kind=InitEntryKind.FILE,
                    exists=marker.exists(),
                    skipped_if_present=True,
                )
            )

    files: list[tuple[Path, bool]] = [
        (package_dir / ProjectDirectory.EXAMPLES / "quickstart.py", False),
        (package_dir / ProjectDirectory.EXAMPLES / "__init__.py", False),
        (package_dir / "__init__.py", False),
        (package_dir / ProjectDirectory.DOCS / "api_reference.md", True),
        (package_dir / ProjectDirectory.DOCS / "troubleshooting.md", True),
    ]
    if InitTemplate.of(template).scaffolds_extras():
        files.append(
            (package_dir / ProjectDirectory.EXAMPLES / "authentication.py", False)
        )
    for path, skip_if_present in files:
        planned.append(
            InitPlan(
                path=str(path),
                kind=InitEntryKind.FILE,
                exists=path.exists(),
                skipped_if_present=skip_if_present,
            )
        )
    return tuple(planned)


def _planned_directories(package_dir: Path, template: str) -> list[Path]:
    """The directories a template calls for.

    Args:
        package_dir: The package root.
        template: The chosen project template.

    Returns:
        Directory paths, in creation order.
    """
    directories = [
        package_dir / ProjectDirectory.EXAMPLES,
        package_dir / ProjectDirectory.EXAMPLES / "use_cases",
        package_dir / ProjectDirectory.DOCS,
        package_dir / ProjectDirectory.TEMPLATES,
    ]
    if InitTemplate.of(template).scaffolds_extras():
        directories.extend(
            [
                package_dir / "agent-metadata",
                package_dir / ProjectDirectory.EXAMPLES / "tutorials",
                package_dir / ProjectDirectory.TEMPLATES / "projects",
            ]
        )
    return directories


def _create_directory_structure(
    project_path: Path, package_name: str, template: str
) -> None:
    """Create MIRI directory structure."""
    # Find package directory
    package_dir = locate_named_package(project_path, package_name)
    if not package_dir:
        raise ValueError(f"Could not find package directory for {package_name}")

    # The same list the plan reports — one source, so a preview cannot
    # promise a directory the run does not make.
    for directory in _planned_directories(package_dir, template):
        directory.mkdir(parents=True, exist_ok=True)

        # Create __init__.py for Python directories. Not for the ones a
        # template owns — writing a stub there makes the template step
        # see an existing file and skip its real content.
        named = ProjectDirectory.named(directory.name)
        if (
            named is not None
            and named.scaffolded_as_package()
            and not named.has_templated_init()
        ):
            init_file = directory / "__init__.py"
            if not init_file.exists():
                init_file.write_text(
                    f'"""\n{directory.name.title()} module for {package_name}\n"""\n'
                )


# Every MIRI table opens with this, and any other table ends the run.
MIRI_TABLE_PREFIX: Final[str] = "[tool.miri"
TOML_TABLE_OPEN: Final[str] = "["


def _without_miri_sections(content: str) -> str:
    """A pyproject.toml with every `[tool.miri...]` table removed.

    Args:
        content: The file's text.

    Returns:
        The text with the MIRI tables dropped, so the freshly written
        configuration replaces rather than duplicates them.
    """
    kept: list[str] = []
    inside = False

    for line in content.splitlines():
        stripped = line.strip()
        if stripped.startswith(MIRI_TABLE_PREFIX):
            inside = True
            continue
        if inside and stripped.startswith(TOML_TABLE_OPEN):
            inside = False
        if not inside:
            kept.append(line)

    return "\n".join(kept)


def _update_pyproject_toml(project_path: Path, package_name: str) -> None:
    """Write the MIRI configuration into the project's pyproject.toml.

    Both documents live in `miri_py/templates/` rather than in this
    function: TOML written as a Python string is TOML that nothing parses
    until a user runs the generated project.

    Args:
        project_path: The project being initialized.
        package_name: The package being scaffolded.
    """
    templates = ProjectTemplates()
    pyproject_path = project_path / "pyproject.toml"
    if pyproject_path.exists():
        existing = _without_miri_sections(pyproject_path.read_text())
        content = existing.rstrip() + templates.get_pyproject_miri_section()
    else:
        content = templates.get_pyproject_template(package_name)
    pyproject_path.write_text(content)


#: The discovery functions §6.1 requires in the package's top-level
#: namespace, and that MIRI-PY-036 calls after installing the wheel.
#: The §6.1 names, read off the block that imports them rather than
#: listed again here. Two lists meant two blocks: this one held six
#: names and the generator's template holds seven, and because the
#: markers differed too, `miri generate` after `miri init` appended a
#: SECOND import block — twenty lines importing the same module twice,
#: one of them short a name and carrying a noqa. The scaffolded
#: `__init__.py` of every project that ran both commands has it.
def _discovery_exports() -> tuple[str, ...]:
    """The discovery names the shared import block brings in.

    Returns:
        One name per import line in the block, in its order.
    """
    names = []
    for line in ArtifactTemplate.DISCOVERY_IMPORT_BLOCK.read().splitlines():
        stripped = line.strip().rstrip(",")
        if " as " in stripped:
            names.append(stripped.split(" as ", 1)[0])
    return tuple(names)


#: Where the scaffolded discovery functions live. A module of their own,
#: the way miri_py keeps its own, so `init` adds an import to a user's
#: `__init__.py` rather than a hundred and forty lines of generated body.
_DISCOVERY_MODULE: Final[str] = "_miri.py"


def _write_scaffold(path: Path, content: str, force: bool) -> bool:
    """Write a scaffold file unless it exists and would be clobbered.

    `init` used to call `write_text` unconditionally. On a project that
    already had `examples/quickstart.py`, it replaced the author's file
    with a TODO template — and `--force` existed the whole time, but
    only guarded the pyproject config check.

    Args:
        path: Where the scaffold goes.
        content: What to write.
        force: True to overwrite an existing file.

    Returns:
        True when the file was written, False when it was left alone.
    """
    if path.exists() and not force:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    return True


def _import_block(package_name: str) -> str:
    """The import that puts the discovery functions in the namespace.

    The generator's own template, not a second spelling of it. Both
    halves now write the same bytes under the same marker, so running
    `miri generate` after `miri init` finds the block already there.

    Args:
        package_name: The package being scaffolded. Unused: the block
            imports relatively and says nothing about the package it
            lands in. Kept so the call site reads the same as the other
            scaffolders beside it.

    Returns:
        The lines to append to `__init__.py`.
    """
    del package_name
    return "\n" + ArtifactTemplate.DISCOVERY_IMPORT_BLOCK.read()


def _create_initial_files(
    project_path: Path, package_name: str, template: str, force: bool = False
) -> list[Path]:
    """Create initial MIRI files, leaving existing ones alone.

    Args:
        project_path: The project root.
        package_name: The package being scaffolded.
        template: Which template to scaffold.
        force: True to overwrite files that already exist.

    Returns:
        Paths that already existed and were left untouched.
    """
    package_dir = locate_named_package(project_path, package_name)
    if not package_dir:
        return []

    templates = ProjectTemplates()
    skipped: list[Path] = []

    for path, content in (
        (
            package_dir / ProjectDirectory.EXAMPLES / "quickstart.py",
            templates.get_quickstart_template(package_name),
        ),
        (
            package_dir / ProjectDirectory.EXAMPLES / "__init__.py",
            templates.get_examples_init_template(package_name),
        ),
        (
            package_dir / _DISCOVERY_MODULE,
            templates.get_discovery_apis_template(package_name).lstrip("\n"),
        ),
    ):
        if not _write_scaffold(path, content, force):
            skipped.append(path)

    # The discovery functions have to be importable from the package
    # root — MIRI-PY-036 calls them there — so the one unavoidable edit
    # to a user's `__init__.py` is an import, added only when the names
    # are not already reachable.
    main_init = package_dir / "__init__.py"
    if not main_init.exists():
        main_init.write_text(templates.get_package_init_template(package_name))
    elif discovery_marker() not in main_init.read_text():
        with main_init.open("a", encoding="utf-8") as handle:
            handle.write(_import_block(package_name))

    # Embedded docs stubs — MIRI-PY-037 requires both documents.
    for path, content in (
        (
            package_dir / ProjectDirectory.DOCS / "api_reference.md",
            templates.get_api_reference_template(package_name),
        ),
        (
            package_dir / ProjectDirectory.DOCS / "troubleshooting.md",
            templates.get_troubleshooting_template(package_name),
        ),
    ):
        if not _write_scaffold(path, content, force):
            skipped.append(path)

    if InitTemplate.of(template).scaffolds_extras():
        auth_example = package_dir / ProjectDirectory.EXAMPLES / "authentication.py"
        if not _write_scaffold(
            auth_example, templates.get_authentication_template(package_name), force
        ):
            skipped.append(auth_example)

    return skipped
