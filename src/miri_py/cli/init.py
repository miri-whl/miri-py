"""
Init command implementation for miri-py CLI

Handles project initialization and MIRI Standard setup using Rich for output.
"""

from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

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
        if _has_miri_config(project_path) and not force:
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
            _update_pyproject_toml(project_path, final_package_name, compliance_level)
            progress.update(task2, description="✅ Configuration updated")

            task3 = progress.add_task("Creating initial files...", total=None)
            _create_initial_files(project_path, final_package_name, template)
            progress.update(task3, description="✅ Initial files created")

        # Show success message with next steps
        if not quiet:
            console.print("\n[green]🎉 MIRI Standard initialized successfully![/green]")

            # Create next steps table
            table = Table(show_header=False, box=None, padding=(0, 1))
            table.add_row("1.", "Review generated files in your package directory")
            table.add_row("2.", "[bold]miri validate[/bold] - Check compliance")
            table.add_row("3.", "[bold]miri generate[/bold] - Create agent metadata")
            table.add_row("4.", "Commit changes to version control")

            console.print(
                Panel(table, title="[bold]Next Steps[/bold]", border_style="blue")
            )

        return 0

    except Exception as e:
        _fail(f"Initialization failed: {e}")
        if not quiet:
            console.print(f"[red]❌ Initialization failed: {e}[/red]")
            if verbose:
                console.print_exception()
        return 1


def _detect_package_name(project_path: Path) -> str | None:
    """Detect package name from project structure."""
    # Check pyproject.toml
    pyproject_path = project_path / "pyproject.toml"
    if pyproject_path.exists():
        try:
            import tomllib

            with open(pyproject_path, "rb") as f:
                data = tomllib.load(f)
                if "project" in data and "name" in data["project"]:
                    return str(data["project"]["name"]).replace("-", "_")
        except ImportError:
            # Fallback for Python < 3.11
            try:
                import tomli

                with open(pyproject_path, "rb") as f:
                    data = tomli.load(f)
                    if "project" in data and "name" in data["project"]:
                        return str(data["project"]["name"]).replace("-", "_")
            except ImportError:
                pass

    # Check src/ directory
    src_dir = project_path / "src"
    if src_dir.exists():
        package_dirs = [
            d for d in src_dir.iterdir() if d.is_dir() and not d.name.startswith(".")
        ]
        if len(package_dirs) == 1:
            return package_dirs[0].name

    # Check for direct package directory
    package_dirs = [
        d
        for d in project_path.iterdir()
        if d.is_dir()
        and not d.name.startswith(".")
        and d.name not in {"tests", "docs", "examples", "scripts"}
    ]

    if len(package_dirs) == 1:
        return package_dirs[0].name

    return None


def _has_miri_config(project_path: Path) -> bool:
    """Check if MIRI configuration already exists."""
    pyproject_path = project_path / "pyproject.toml"
    if not pyproject_path.exists():
        return False

    try:
        content = pyproject_path.read_text()
        return "[tool.miri]" in content
    except Exception:
        return False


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
    package_dir = _find_package_directory(project_path, package_name)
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
        if directory.name in ("examples", "docs", "templates"):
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
        (package_dir / "examples" / "quickstart.py", False),
        (package_dir / "examples" / "__init__.py", False),
        (package_dir / "__init__.py", False),
        (package_dir / "docs" / "api_reference.md", True),
        (package_dir / "docs" / "troubleshooting.md", True),
    ]
    if template in ("advanced", "sdk"):
        files.append((package_dir / "examples" / "authentication.py", False))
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
        package_dir / "examples",
        package_dir / "examples" / "use_cases",
        package_dir / "docs",
        package_dir / "templates",
    ]
    if template in ("advanced", "sdk"):
        directories.extend(
            [
                package_dir / "agent-metadata",
                package_dir / "examples" / "tutorials",
                package_dir / "templates" / "projects",
            ]
        )
    return directories


def _create_directory_structure(
    project_path: Path, package_name: str, template: str
) -> None:
    """Create MIRI directory structure."""
    # Find package directory
    package_dir = _find_package_directory(project_path, package_name)
    if not package_dir:
        raise ValueError(f"Could not find package directory for {package_name}")

    # The same list the plan reports — one source, so a preview cannot
    # promise a directory the run does not make.
    for directory in _planned_directories(package_dir, template):
        directory.mkdir(parents=True, exist_ok=True)

        # Create __init__.py for Python directories
        if directory.name in ["examples", "docs", "templates"]:
            init_file = directory / "__init__.py"
            if not init_file.exists():
                init_file.write_text(
                    f'"""\n{directory.name.title()} module for {package_name}\n"""\n'
                )


def _find_package_directory(project_path: Path, package_name: str) -> Path | None:
    """Find the main package directory."""
    # Check src/package_name
    src_package = project_path / "src" / package_name
    if src_package.exists() and src_package.is_dir():
        return src_package

    # Check package_name directly
    direct_package = project_path / package_name
    if direct_package.exists() and direct_package.is_dir():
        return direct_package

    return None


def _update_pyproject_toml(
    project_path: Path, package_name: str, compliance_level: str
) -> None:
    """Update pyproject.toml with MIRI configuration."""
    pyproject_path = project_path / "pyproject.toml"

    miri_config = """
# MIRI Standard configuration. Conformance is measured by `miri score`,
# never self-declared, so no compliance field is written here.
[tool.miri]
enabled = true
version = "1.0"

[tool.miri.agent-metadata]
generate = true
output-dir = "agent-metadata"
validate-schemas = true
include-api-graph = false

[tool.miri.examples]
directory = "examples"
auto-generate-index = true
complexity-levels = ["beginner", "intermediate", "advanced"]
extract-from-tests = false
include-use-cases = true

[tool.miri.discovery]
enable-runtime-apis = true
include-usage-patterns = true
include-migration-guides = false
api-complexity-analysis = true

[tool.miri.validation]
required-files = ["sdk-manifest.json", "usage-patterns.json"]
optional-files = ["migration-guide.json", "api-graph.json"]
strict-validation = false
"""

    if pyproject_path.exists():
        content = pyproject_path.read_text()

        # Remove existing [tool.miri] section if present
        lines = content.split("\n")
        new_lines = []
        in_miri_section = False

        for line in lines:
            if line.strip().startswith("[tool.miri"):
                in_miri_section = True
                continue
            elif line.strip().startswith("[") and in_miri_section:
                in_miri_section = False

            if not in_miri_section:
                new_lines.append(line)

        # Add MIRI configuration
        content = "\n".join(new_lines).rstrip() + miri_config
    else:
        # Create minimal pyproject.toml
        content = f"""[build-system]
requires = ["setuptools>=61.0", "wheel"]
build-backend = "setuptools.build_meta"

[project]
name = "{package_name.replace("_", "-")}"
version = "0.1.0"
description = "A MIRI-compliant Python package"
requires-python = ">=3.8"
dependencies = []

[tool.setuptools.packages.find]
where = ["src"]
include = ["{package_name}*"]

[tool.setuptools.package-data]
{package_name} = [
    "examples/*.py",
    "examples/**/*.py",
    "docs/*.md",
    "docs/**/*.md",
    "templates/*.py",
    "templates/**/*.py"
]
{miri_config}"""

    pyproject_path.write_text(content)


def _create_initial_files(project_path: Path, package_name: str, template: str) -> None:
    """Create initial MIRI files."""
    package_dir = _find_package_directory(project_path, package_name)
    if not package_dir:
        return

    templates = ProjectTemplates()

    # Create quickstart example
    quickstart_path = package_dir / "examples" / "quickstart.py"
    quickstart_content = templates.get_quickstart_template(package_name)
    quickstart_path.write_text(quickstart_content)

    # Create examples __init__.py
    examples_init = package_dir / "examples" / "__init__.py"
    examples_init_content = templates.get_examples_init_template(package_name)
    examples_init.write_text(examples_init_content)

    # Update main package __init__.py with discovery APIs
    main_init = package_dir / "__init__.py"
    if main_init.exists():
        content = main_init.read_text()
        if "get_examples_dir" not in content:
            discovery_apis = templates.get_discovery_apis_template(package_name)
            content = content.rstrip() + "\n\n" + discovery_apis
            main_init.write_text(content)
    else:
        # Create new __init__.py with discovery APIs
        init_content = templates.get_package_init_template(package_name)
        main_init.write_text(init_content)

    # Embedded docs stubs — check MIRI-PY-037 requires both documents
    api_ref = package_dir / "docs" / "api_reference.md"
    if not api_ref.exists():
        api_ref.write_text(templates.get_api_reference_template(package_name))
    troubleshooting = package_dir / "docs" / "troubleshooting.md"
    if not troubleshooting.exists():
        troubleshooting.write_text(
            f"# Troubleshooting {package_name}\n\n"
            "## Common Issues\n\n"
            "Document known failure modes and their fixes here — agents read\n"
            "this file to resolve errors without external lookups.\n"
        )

    # Create additional files for advanced templates
    if template in ["advanced", "sdk"]:
        # Create authentication example
        auth_example = package_dir / "examples" / "authentication.py"
        auth_content = templates.get_authentication_template(package_name)
        auth_example.write_text(auth_content)
