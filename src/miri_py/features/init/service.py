"""Set a project up for MIRI: prepare, plan, then run (phase 0.12.0, S3).

`InitJob.prepare` makes every check that could refuse the run and builds
the steps. `plan` reports those steps and writes nothing; `run` executes
exactly them. A dry run and a real run therefore start from the same
setup and name the same work, which is what the confirmation token an
agent will need binds: the files a run would touch.

The plan used to be a separate listing beside the writers, and it had
drifted from them. It omitted `pyproject.toml` and `_miri.py`, both of
which every run writes; it ignored `--force`, so a scaffold the run would
keep showed as overwritten; and it called the import appended to an
existing `__init__.py` an overwrite. A dry run also skipped both checks
that refuse a run, so it could promise work the run would then decline.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from functools import partial
from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from miri_framework.cli.output import ErrorCode

from ...constants.cli import InitTemplate
from ...constants.files import ProjectDirectory
from ...core.package_layout import (
    detect_package_name,
    has_miri_config,
    locate_named_package,
    opens_miri_table,
)
from ...core.pyproject import MiriTableError
from ...core.service import (
    NullProgressSink,
    ProgressSink,
    ServiceError,
    check_expected_version,
)
from ..generate import ArtifactTemplate, discovery_marker, recorded_version
from .engine import ProjectTemplates

COMMAND_NAME: Final[str] = "init"
PYPROJECT: Final[str] = "pyproject.toml"
PACKAGE_INIT: Final[str] = "__init__.py"
#: Where the scaffolded discovery functions live. A module of their own,
#: the way miri_py keeps its own, so `init` adds an import to a user's
#: `__init__.py` rather than a hundred and forty lines of generated body.
DISCOVERY_MODULE: Final[str] = "_miri.py"
# Any table that is not a MIRI one ends a run of them.
TOML_TABLE_OPEN: Final[str] = "["

ERROR_NO_PACKAGE_NAME: Final[str] = (
    "no package found under {project}; init sets up an existing package, so "
    "create one (a folder with an __init__.py, under src/ or at the root) first"
)
ERROR_CONFIG_EXISTS: Final[str] = (
    "{project} already has MIRI configuration in pyproject.toml; pass --force "
    "to overwrite it"
)
ERROR_NO_PACKAGE_DIR: Final[str] = "could not find the package directory for {name}"
ERROR_RUN_FAILED: Final[str] = "initialization failed at {path}: {error}"
PROGRESS_RUNNING: Final[str] = "Setting up MIRI..."
PROGRESS_DONE: Final[str] = "✅ MIRI set up"


class InitEntryKind(StrEnum):
    """What an init plan entry creates."""

    DIRECTORY = "directory"
    FILE = "file"


class InitAction(StrEnum):
    """What a run does to one entry."""

    CREATE = "create"
    OVERWRITE = "overwrite"
    #: pyproject.toml: its MIRI tables are replaced, the rest is kept.
    UPDATE = "update"
    #: A package `__init__.py`: the discovery import is added at the end.
    APPEND = "append"
    KEEP = "keep"

    def writes(self) -> bool:
        """Whether the run touches the entry at all.

        Returns:
            False only for KEEP.
        """
        return self is not InitAction.KEEP


class InitPlan(BaseModel):
    """One thing `miri init` would create or change.

    Attributes:
        path: The entry, absolute.
        kind: A directory or a file.
        exists: Whether it is there before the run.
        skipped_if_present: Whether the run leaves it alone when it is
            already there; `--force` turns this off for the scaffold
            files.
        action: What this run does to it, given what is there and
            `--force`.
    """

    model_config = ConfigDict(frozen=True)

    path: str = Field(default="")
    kind: InitEntryKind = Field(default=InitEntryKind.FILE)
    exists: bool = Field(default=False)
    skipped_if_present: bool = Field(default=False)
    action: InitAction = Field(default=InitAction.CREATE)

    def writes(self) -> bool:
        """Whether the run creates or changes the entry.

        Returns:
            False only for an entry the run keeps.
        """
        return self.action.writes()

    def keeps_a_file(self) -> bool:
        """Whether the entry is a file that was there and stays as it was.

        Returns:
            True for such a file; False for a directory, which has nothing
            of the author's to report.
        """
        return self.kind is InitEntryKind.FILE and self.exists and not self.writes()


class InitPayload(BaseModel):
    """Machine payload for `miri init`.

    Attributes:
        command: The command that produced it.
        project_path: The project, absolute.
        template: The template asked for.
        dry_run: Always present, so a caller reading the payload alone
            can tell a preview from a report of work done.
        planned: What the run would do, or did, read before it ran.
    """

    model_config = ConfigDict(frozen=True)

    command: str = Field(default=COMMAND_NAME)
    project_path: str = Field(default="")
    template: str = Field(default=InitTemplate.BASIC.value)
    dry_run: bool = Field(default=False)
    planned: list[InitPlan] = Field(default_factory=list)

    def writes(self) -> list[str]:
        """Every entry the run creates or changes, kept ones aside.

        Returns:
            Their paths, in plan order.
        """
        return [entry.path for entry in self.planned if entry.writes()]

    def kept(self) -> list[str]:
        """The files that were there and the run left alone.

        Returns:
            Their paths, in plan order.
        """
        return [entry.path for entry in self.planned if entry.keeps_a_file()]


@dataclass(frozen=True)
class InitStep:
    """One planned entry and what carrying it out does.

    Attributes:
        entry: What the plan reports.
        apply: Carries it out; never called for KEEP.
    """

    entry: InitPlan
    apply: Callable[[], None]


@dataclass(frozen=True)
class InitJob:
    """A prepared `init`: every refusal already made, every step decided.

    Attributes:
        project_path: The project, absolute.
        package_name: The package being set up.
        template: The template asked for, as given.
        steps: What the run does, in order.
    """

    project_path: Path
    package_name: str
    template: str
    steps: tuple[InitStep, ...]

    @classmethod
    def prepare(
        cls,
        project_path: Path,
        template: str = "",
        force: bool = False,
        expected_version: str = "",
    ) -> InitJob:
        """Check the project and decide every step.

        Args:
            project_path: The project to set up.
            template: The template name; the basic one when empty or
                unknown.
            force: Whether to overwrite existing configuration and
                scaffold files.
            expected_version: The metadata version the caller believes is
                on disk; empty to skip the check.

        Returns:
            The job, ready to plan or run.

        Raises:
            ServiceError: CONFLICT when the metadata on disk is not the
                expected version; INIT_FAILED when no package can be
                found, a `[tool.miri]` value has the wrong type, or the
                project is already set up and `force` is off.
        """
        project = project_path.resolve()
        check_expected_version(
            expected_version,
            recorded_version(project),
            f"{project}'s agent metadata",
        )
        chosen = template or InitTemplate.BASIC.value
        try:
            name = detect_package_name(project)
        except MiriTableError as error:
            raise ServiceError(ErrorCode.INIT_FAILED, str(error)) from error
        if not name:
            raise ServiceError(
                ErrorCode.INIT_FAILED, ERROR_NO_PACKAGE_NAME.format(project=project)
            )
        if has_miri_config(project) and not force:
            raise ServiceError(
                ErrorCode.INIT_FAILED, ERROR_CONFIG_EXISTS.format(project=project)
            )
        package_dir = locate_named_package(project, name)
        if package_dir is None:
            raise ServiceError(
                ErrorCode.INIT_FAILED, ERROR_NO_PACKAGE_DIR.format(name=name)
            )
        steps = _Steps(project, package_dir, name, InitTemplate.of(chosen), force)
        return cls(
            project_path=project,
            package_name=name,
            template=chosen,
            steps=steps.all(),
        )

    def plan(self) -> InitPayload:
        """What a run would do, having done nothing.

        Returns:
            The payload, marked as a dry run.
        """
        return self._payload(dry_run=True)

    def run(self, progress: ProgressSink | None = None) -> InitPayload:
        """Carry out every step, in order.

        Args:
            progress: Where to report each step.

        Returns:
            The payload: the plan the run executed.

        Raises:
            ServiceError: INIT_FAILED naming the step that failed.
        """
        sink = progress or NullProgressSink()
        task = sink.task(PROGRESS_RUNNING, total=len(self.steps))
        for done, step in enumerate(self.steps, start=1):
            if step.entry.writes():
                try:
                    step.apply()
                except OSError as error:
                    raise ServiceError(
                        ErrorCode.INIT_FAILED,
                        ERROR_RUN_FAILED.format(path=step.entry.path, error=error),
                    ) from error
            sink.update(task, completed=done)
        sink.update(task, description=PROGRESS_DONE)
        return self._payload(dry_run=False)

    def _payload(self, *, dry_run: bool) -> InitPayload:
        """The payload for this job.

        Args:
            dry_run: Whether it reports a preview.

        Returns:
            The payload.
        """
        return InitPayload(
            project_path=str(self.project_path),
            template=self.template,
            dry_run=dry_run,
            planned=[step.entry for step in self.steps],
        )


@dataclass(frozen=True)
class _Steps:
    """Builds a job's steps: what is there, what `force` allows, what to write.

    Attributes:
        project: The project, absolute.
        package_dir: The package being set up.
        name: Its import name.
        template: The template.
        force: Whether scaffold files are overwritten.
    """

    project: Path
    package_dir: Path
    name: str
    template: InitTemplate
    force: bool

    def all(self) -> tuple[InitStep, ...]:
        """Every step, in the order the run takes them.

        Returns:
            Directories, then pyproject.toml, the examples and discovery
            module, the package `__init__.py`, the docs, and the
            template's extras.
        """
        templates = ProjectTemplates()
        package = self.package_dir
        examples = package / ProjectDirectory.EXAMPLES
        docs = package / ProjectDirectory.DOCS
        steps = [*self._directories(), self._pyproject()]
        for path, content in (
            (examples / "quickstart.py", templates.get_quickstart_template(self.name)),
            (examples / PACKAGE_INIT, templates.get_examples_init_template(self.name)),
            (
                package / DISCOVERY_MODULE,
                templates.get_discovery_apis_template(self.name).lstrip("\n"),
            ),
        ):
            steps.append(self._scaffold(path, content))
        steps.append(self._package_init(templates))
        for path, content in (
            (
                docs / "api_reference.md",
                templates.get_api_reference_template(self.name),
            ),
            (
                docs / "troubleshooting.md",
                templates.get_troubleshooting_template(self.name),
            ),
        ):
            steps.append(self._scaffold(path, content))
        if self.template.scaffolds_extras():
            steps.append(
                self._scaffold(
                    examples / "authentication.py",
                    templates.get_authentication_template(self.name),
                )
            )
        return tuple(steps)

    def _directories(self) -> list[InitStep]:
        """The template's directories, each with its package marker.

        A directory a template owns the `__init__.py` of gets no marker:
        writing a stub there makes the template step find a file and
        skip its real content.

        Returns:
            The directory steps.
        """
        steps: list[InitStep] = []
        for directory in self.template.directories(self.package_dir):
            steps.append(
                InitStep(
                    entry=_entry(directory, InitEntryKind.DIRECTORY, keep=True),
                    apply=partial(directory.mkdir, parents=True, exist_ok=True),
                )
            )
            named = ProjectDirectory.named(directory.name)
            if (
                named is None
                or not named.scaffolded_as_package()
                or named.has_templated_init()
            ):
                continue
            marker = directory / PACKAGE_INIT
            stub = f'"""\n{directory.name.title()} module for {self.name}\n"""\n'
            steps.append(
                InitStep(
                    entry=_entry(marker, InitEntryKind.FILE, keep=True),
                    apply=partial(_write, marker, stub),
                )
            )
        return steps

    def _pyproject(self) -> InitStep:
        """The MIRI configuration in pyproject.toml.

        Returns:
            UPDATE when the file is there, CREATE otherwise.
        """
        path = self.project / PYPROJECT
        exists = path.exists()
        return InitStep(
            entry=InitPlan(
                path=str(path),
                exists=exists,
                action=InitAction.UPDATE if exists else InitAction.CREATE,
            ),
            apply=lambda: _write_pyproject(path, self.name),
        )

    def _scaffold(self, path: Path, content: str) -> InitStep:
        """A scaffold file, left alone when present unless `force` is on.

        `init` used to call `write_text` unconditionally, replacing an
        author's `examples/quickstart.py` with a TODO template.

        Args:
            path: Where it goes.
            content: What to write.

        Returns:
            The step.
        """
        return InitStep(
            entry=_entry(path, InitEntryKind.FILE, keep=not self.force),
            apply=lambda: _write(path, content),
        )

    def _package_init(self, templates: ProjectTemplates) -> InitStep:
        """The package `__init__.py`, which must import the discovery functions.

        MIRI-PY-036 calls them from the package root, so the one edit to
        a user's `__init__.py` is that import, added only when the block
        is not already there.

        Args:
            templates: The template source.

        Returns:
            CREATE when there is no `__init__.py`, APPEND when it lacks the
            block, KEEP when it has it.
        """
        path = self.package_dir / PACKAGE_INIT
        if not path.exists():
            content = templates.get_package_init_template(self.name)
            return InitStep(
                entry=InitPlan(path=str(path), action=InitAction.CREATE),
                apply=lambda: _write(path, content),
            )
        action = (
            InitAction.KEEP
            if discovery_marker() in path.read_text()
            else InitAction.APPEND
        )
        return InitStep(
            entry=InitPlan(path=str(path), exists=True, action=action),
            apply=lambda: _append(path, import_block()),
        )


def _entry(path: Path, kind: InitEntryKind, *, keep: bool) -> InitPlan:
    """A plan entry for something written only when absent, or overwritten.

    Args:
        path: The entry.
        kind: A directory or a file.
        keep: Whether a present entry is left alone.

    Returns:
        The entry, with its action decided.
    """
    exists = path.exists()
    if not exists:
        action = InitAction.CREATE
    elif keep:
        action = InitAction.KEEP
    else:
        action = InitAction.OVERWRITE
    return InitPlan(
        path=str(path), kind=kind, exists=exists, skipped_if_present=keep, action=action
    )


def _write(path: Path, content: str) -> None:
    """Write a file, making its folder.

    Args:
        path: Where.
        content: What.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)


def _append(path: Path, content: str) -> None:
    """Append to a file.

    Args:
        path: Where.
        content: What.
    """
    with path.open("a", encoding="utf-8") as handle:
        handle.write(content)


def import_block() -> str:
    """The import that puts the discovery functions in the namespace.

    The generator's own template, not a second spelling of it, so running
    `miri generate` after `miri init` finds the block already there.

    Returns:
        The lines to append to `__init__.py`.
    """
    return "\n" + ArtifactTemplate.DISCOVERY_IMPORT_BLOCK.read()


def without_miri_sections(content: str) -> str:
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
        if opens_miri_table(line):
            inside = True
            continue
        if inside and stripped.startswith(TOML_TABLE_OPEN):
            inside = False
        if not inside:
            kept.append(line)
    return "\n".join(kept)


def _write_pyproject(path: Path, package_name: str) -> None:
    """Write the MIRI configuration into the project's pyproject.toml.

    Both documents live in `miri_py/templates/`: TOML written as a Python
    string is TOML that nothing parses until a user runs the project.

    Args:
        path: The project's pyproject.toml.
        package_name: The package being scaffolded.
    """
    templates = ProjectTemplates()
    if path.exists():
        existing = without_miri_sections(path.read_text())
        path.write_text(existing.rstrip() + templates.get_pyproject_miri_section())
        return
    path.write_text(templates.get_pyproject_template(package_name))
