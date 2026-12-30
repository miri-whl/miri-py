"""Turning a validation result into a report, and into suggested repairs.

Split out of `core/validator.py`, which had grown to 777 lines around a
single 744-line class. These six methods are the half that formats and
suggests; the half that stays behind is the half that inspects.

The mixin declares what it needs from the other half as abstract
methods, so the two halves have a stated contract rather than an
implicit one, and `MiriValidator` keeps every call site it had.

Two things were fixed in the move rather than carried:

`suggest_auto_fixes` returned `list[dict[str, Any]]` — three different
dict shapes under one type, distinguished by a `"type"` string, with the
keys retyped at every construction site and read back by subscript at
the console report. A fix carrying no `"command"` key reached
`fix['command']` on any path where the `"type"` guard was widened, and
nothing about the type said so.

`generate_validation_report` matched `output_format` against three bare
literals with no terminal branch — anything unrecognised silently got
the console report. `ReportFormat` names the three, and an unknown
format is now an error at the boundary.
"""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from enum import StrEnum
from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict

from ....constants.metadata import MIRI_MANIFEST_FILE, MIRI_PATTERNS_FILE
from ....core.json_types import JsonObject
from ....core.models import ValidationResult
from .schema_loader import SchemaInfo, SchemaLoader

# What a missing required field is filled in with, by field name. These
# were eight string literals in an if/elif chain whose branches also
# disagreed about the value type. The document is serialised straight
# after being built and never mutated, so the structured placeholders
# are safe to share.
FIELD_PLACEHOLDERS: Final[JsonObject] = {
    "sdk_version": "1.0.0",
    "generated_at": "2023-01-01T00:00:00Z",
    "miri_version": "1.0",
    "quick_reference": {},
    "api_index": {},
    "patterns": [],
}

TODO_PREFIX: Final[str] = "TODO: Add "

# The MIRI section `suggest_auto_fixes` offers to append to a project's
# pyproject.toml.
MIRI_CONFIG_SECTION: Final[str] = """
[tool.miri]
enabled = true
validation_level = "standard"
"""

# The metadata documents a project is expected to carry, and the schema
# each is validated against.
REQUIRED_METADATA_FILES: Final[dict[str, str]] = {
    MIRI_MANIFEST_FILE: "manifest",
    MIRI_PATTERNS_FILE: "patterns",
}


class MessageKind(StrEnum):
    """Which recorded list a suggestion trigger is matched against."""

    ERROR = "error"
    WARNING = "warning"


class SuggestionTrigger(BaseModel):
    """A phrase that, when recorded, earns a suggestion.

    Attributes:
        phrase: The substring searched for.
        kind: Which list it is searched in. The chain this replaces
            searched errors for the first two and warnings for the last
            two, which a flat table would silently lose.
        suggestion: What to offer when it matches.
    """

    model_config = ConfigDict(frozen=True)

    phrase: str
    kind: MessageKind
    suggestion: str

    def is_earned(self, recorded: Mapping[MessageKind, Sequence[str]]) -> bool:
        """Whether the phrase was recorded in the list the trigger reads.

        Args:
            recorded: The messages recorded for a project, by kind.

        Returns:
            True when any message of the trigger's kind holds the phrase.
        """
        return any(self.phrase in message for message in recorded[self.kind])


# Carried over as written. This matches prose: the suggestion offered
# depends on how a message happens to be phrased, not on which check
# raised it. Naming the phrases puts the coupling in one place —
# changing a message's wording elsewhere silently drops a suggestion,
# and now there is something to grep for.
#
# One of these is already in that state. Nothing anywhere emits
# "Missing miri-metadata"; the warning actually recorded reads "No
# agent-metadata directory found", so the `miri generate` suggestion
# has never once been offered. Preserved rather than repaired:
# starting to offer a suggestion is a behaviour change and belongs in
# its own commit.
#
# "Package data" does fire — `_package_data_warnings` in `validator`
# emits it.
SUGGESTION_TRIGGERS: Final[tuple[SuggestionTrigger, ...]] = (
    SuggestionTrigger(
        phrase="Missing examples",
        kind=MessageKind.ERROR,
        suggestion="Run 'miri init' to create example structure",
    ),
    SuggestionTrigger(
        phrase="Missing quickstart.py",
        kind=MessageKind.ERROR,
        suggestion="Create examples/quickstart.py with basic usage",
    ),
    SuggestionTrigger(
        phrase="Missing miri-metadata",
        kind=MessageKind.WARNING,
        suggestion="Run 'miri generate' to create agent metadata",
    ),
    SuggestionTrigger(
        phrase="Package data",
        kind=MessageKind.WARNING,
        suggestion="Update pyproject.toml to include MIRI files in package data",
    ),
)


class ReportFormat(StrEnum):
    """The formats `generate_validation_report` can render."""

    CONSOLE = "console"
    JSON = "json"
    MARKDOWN = "markdown"


class AutoFix(BaseModel):
    """One repair a project could apply.

    Attributes:
        path: What the fix creates or changes.
        description: What it does, as the report prints it.
    """

    model_config = ConfigDict(frozen=True)

    path: Path
    description: str

    def console_detail(self) -> str:
        """The extra line the console report prints under this fix.

        Returns:
            An empty string for fixes that have nothing more to show.
            Only the directory fix printed one, and it did so by reading
            a key that the other two shapes did not carry.
        """
        return ""


class CreateDirectory(AutoFix):
    """A directory the project is missing."""

    def command(self) -> str:
        """The shell command that creates it.

        Returns:
            The `mkdir -p` invocation, which the dict form stored as a
            pre-formatted `"command"` value.
        """
        return f"mkdir -p {self.path}"

    def console_detail(self) -> str:
        """The command, indented under the description.

        Returns:
            The line the console report prints.
        """
        return f"    Command: {self.command()}"


class AddConfig(AutoFix):
    """Configuration to append to an existing file.

    Attributes:
        content: The text to add.
    """

    content: str


class CreateFile(AutoFix):
    """A metadata file the project is missing.

    Attributes:
        template: A starting document, generated from the schema.
    """

    template: str


class ValidationReporting(ABC):
    """Reports and repair suggestions built from a validation result.

    The abstract members are what this half asks of the half that stayed
    in `validator.py`. They are declared rather than assumed so that the
    split is checkable: a reader of either file can see the seam.
    """

    # Set in `MiriValidator.__init__`. Declared rather than made an
    # abstract property because it is an instance attribute: an abstract
    # property would leave the class uninstantiable, since assigning
    # `self.schema_loader` does not put the name in the class namespace
    # where `ABCMeta` looks for it.
    schema_loader: SchemaLoader

    @abstractmethod
    def validate_project(self, project_path: Path) -> ValidationResult:
        """Validate an entire project."""

    @abstractmethod
    def _find_package_directory(self, project_path: Path) -> Path | None:
        """The package directory within a project, if there is one."""

    @abstractmethod
    def _find_metadata_directory(self, package_dir: Path) -> Path:
        """Where a package's MIRI metadata lives."""

    @abstractmethod
    def _has_miri_config(self, project_path: Path) -> bool:
        """Whether the project declares a `[tool.miri]` section."""

    def generate_validation_report(
        self, project_path: Path, output_format: str = ReportFormat.CONSOLE
    ) -> str:
        """Generate a detailed validation report.

        Args:
            project_path: Path to project directory
            output_format: Format for the report ('console', 'json',
                'markdown').

        Returns:
            Formatted validation report.

        Raises:
            ValueError: If `output_format` names no known format. The
                chain this replaces had no terminal branch and rendered
                the console report for any unrecognised value.
        """
        result = self.validate_project(project_path)
        report_format = ReportFormat(output_format)

        if report_format is ReportFormat.JSON:
            return result.model_dump_json(indent=2)
        if report_format is ReportFormat.MARKDOWN:
            return self._generate_markdown_report(result, project_path)
        return self._generate_console_report(result, project_path)

    def suggest_auto_fixes(self, project_path: Path) -> list[AutoFix]:
        """Suggest automatic fixes for common validation issues.

        Args:
            project_path: Path to project directory

        Returns:
            The repairs this project could apply, each carrying only the
            fields its own shape has.
        """
        auto_fixes: list[AutoFix] = []
        package_dir = self._find_package_directory(project_path)

        if package_dir:
            metadata_dir = self._find_metadata_directory(package_dir)
            if not metadata_dir.exists():
                auto_fixes.append(
                    CreateDirectory(
                        path=metadata_dir,
                        description="Create agent-metadata directory",
                    )
                )

        pyproject_path = project_path / "pyproject.toml"
        if pyproject_path.exists() and not self._has_miri_config(project_path):
            auto_fixes.append(
                AddConfig(
                    path=pyproject_path,
                    description="Add MIRI configuration to pyproject.toml",
                    content=MIRI_CONFIG_SECTION,
                )
            )

        if package_dir:
            auto_fixes.extend(self._missing_metadata_files(package_dir))

        return auto_fixes

    def _missing_metadata_files(self, package_dir: Path) -> list[CreateFile]:
        """The required metadata documents this package does not carry.

        Args:
            package_dir: The package to look in.

        Returns:
            One fix per missing document, carrying a template built from
            that document's schema.
        """
        metadata_dir = self._find_metadata_directory(package_dir)

        return [
            CreateFile(
                path=metadata_dir / filename,
                description=f"Create {filename} template",
                template=self._generate_file_template(
                    filename, self.schema_loader.get_schema_info(schema_alias)
                ),
            )
            for filename, schema_alias in REQUIRED_METADATA_FILES.items()
            if not (metadata_dir / filename).exists()
        ]

    def _generate_console_report(
        self, result: ValidationResult, project_path: Path
    ) -> str:
        """Generate a console-formatted validation report.

        Args:
            result: The validation result to render.
            project_path: The project it describes.

        Returns:
            The report text.
        """
        lines = []
        lines.append(f"MIRI Validation Report for {project_path.name}")
        lines.append("=" * 50)
        lines.append(f"Compliance: {'✅ PASS' if result.is_compliant else '❌ FAIL'}")
        lines.append(f"Level: {result.compliance_level.upper()}")
        lines.append("")

        for group in result.message_groups():
            lines.append(f"{group.icon} {group.label.upper()}:")
            lines.extend(f"  • {message}" for message in group.messages)
            lines.append("")

        auto_fixes = self.suggest_auto_fixes(project_path)
        if auto_fixes:
            lines.append("🔧 AUTO-FIX SUGGESTIONS:")
            for fix in auto_fixes:
                lines.append(f"  • {fix.description}")
                detail = fix.console_detail()
                if detail:
                    lines.append(detail)
            lines.append("")

        return "\n".join(lines)

    def _generate_markdown_report(
        self, result: ValidationResult, project_path: Path
    ) -> str:
        """Generate a markdown-formatted validation report.

        Args:
            result: The validation result to render.
            project_path: The project it describes.

        Returns:
            The report text.
        """
        lines = []
        lines.append(f"# MIRI Validation Report: {project_path.name}")
        lines.append("")
        lines.append(
            f"**Status:** {'✅ COMPLIANT' if result.is_compliant else '❌ NON-COMPLIANT'}"
        )
        lines.append(f"**Compliance Level:** {result.compliance_level.upper()}")
        lines.append("")

        for group in result.message_groups():
            lines.append(f"## {group.icon} {group.label}")
            lines.append("")
            lines.extend(f"- {message}" for message in group.messages)
            lines.append("")

        return "\n".join(lines)

    def _generate_file_template(
        self, filename: str, schema_info: SchemaInfo | None
    ) -> str:
        """Generate a basic template for a metadata file.

        Args:
            filename: The document being templated, for the caller's
                benefit; the shape comes entirely from the schema.
            schema_info: What is known about its schema, or None.

        Returns:
            A JSON document with every required field filled in, or an
            empty document when the schema could not be read.
        """
        if not schema_info:
            return "{}"

        # Inferred `dict[str, str]` from the first branch of the chain
        # this replaces, so the two structured placeholders below were
        # type errors.
        template: JsonObject = {
            field: FIELD_PLACEHOLDERS.get(field, f"{TODO_PREFIX}{field}")
            for field in schema_info.required_fields
        }

        return json.dumps(template, indent=2)

    def _generate_suggestions(
        self, errors: list[str], warnings: list[str]
    ) -> list[str]:
        """Generate helpful suggestions based on validation results.

        Args:
            errors: The errors recorded for this project.
            warnings: The warnings recorded for it.

        Returns:
            One suggestion per matched phrase, in table order.
        """
        recorded: dict[MessageKind, list[str]] = {
            MessageKind.ERROR: errors,
            MessageKind.WARNING: warnings,
        }

        return [
            trigger.suggestion
            for trigger in SUGGESTION_TRIGGERS
            if trigger.is_earned(recorded)
        ]
