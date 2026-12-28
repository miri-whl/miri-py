"""Reading what an installed package offers an agent (`miri consume`).

Runs one Consumption Map task against an installed package's metadata and
returns the brief: what each read step established, and every step it
skipped with a reason. The engine is the framework's `BriefBuilder`; this
module supplies the local provider, refuses a call that names nothing to
read, and defines the `--json` payload. Rendering, with its escaping and
defanged URLs, stays with the CLI.
"""

from __future__ import annotations

from typing import Final

from pydantic import BaseModel, ConfigDict, Field, computed_field

from miri_framework.cli.output import ErrorCode
from miri_framework.consume import (
    BriefBuilder,
    ConsumptionBrief,
    DocumentState,
    GuardedUrl,
    LifecycleFacts,
    QuotedAntipattern,
    ReachRoot,
    ReleaseChanges,
    StepOutcome,
    SymbolFinding,
    TaskId,
    TestDouble,
    TestPattern,
)
from miri_framework.mcp.envelope import DiscoveryErrorCode, Envelope

from ....core.service import ServiceError
from ..engine.provider import InstalledInventory, LocalMetadataProvider

COMMAND_NAME: Final[str] = "consume"
USAGE_EXIT_CODE: Final[int] = 2
ERROR_NO_PACKAGE: Final[str] = (
    "name a package to consume, or pass --list to see which ship metadata"
)
ERROR_UNREADABLE: Final[str] = "cannot read {package!r}: {reason}"
SUGGESTION_INSTALLED: Final[str] = (
    "confirm `{package}` is installed in this environment"
)
SUGGESTION_IMPORT_NAME: Final[str] = (
    "`{package}` is the name it is installed under; consume takes the import "
    "name: run {commands}"
)
SUGGESTION_UNREADABLE: Final[str] = (
    "`{package}` is installed, but its metadata is not valid JSON in UTF-8; "
    "tell its maintainers"
)
SUGGESTION_LIST: Final[str] = (
    "run `miri consume --list` to see packages that ship agent metadata"
)


# Stated wherever advisory sources appear. A package's own metadata can
# report where to ask about vulnerabilities; it can never answer the
# question (MIRI-CONSUMER-030).
class ConsumePayload(BaseModel):
    """Machine payload for `miri consume`."""

    model_config = ConfigDict(frozen=True)

    command: str = Field(default=COMMAND_NAME)
    package: str = Field(default="")
    purl: str = Field(default="")
    task: str = Field(default="")
    steps: list[StepOutcome] = Field(default_factory=list)
    documents: list[DocumentState] = Field(default_factory=list)
    symbols: list[SymbolFinding] = Field(default_factory=list)
    symbols_truncated: bool = Field(default=False)
    symbol_cap: int = Field(default=0)
    #: How many entries matched before any cap, so `--json` can tell
    #: twelve from twelve of four hundred and eighty one (§3.5.1).
    symbols_matched: int = Field(default=0)
    index_was_filtered: bool = Field(default=False)
    antipatterns: list[QuotedAntipattern] = Field(default_factory=list)
    #: The newest releases' own items, so `--json` carries the same
    #: facts the terminal shows (reported as #16, and as C4 for the
    #: content being absent from both).
    recent_changes: list[ReleaseChanges] = Field(default_factory=list)
    #: The classes the reach paths start from, with their own
    #: constructors, so `--json` carries what the terminal shows
    #: (reported as C16).
    reach_roots: list[ReachRoot] = Field(default_factory=list)
    test_doubles: list[TestDouble] = Field(default_factory=list)
    test_patterns: list[TestPattern] = Field(default_factory=list)
    test_patterns_run: int = Field(default=0)
    #: The lifecycle facts WHOLE, rather than four of its seven fields
    #: copied out by hand. `eol_date`, `security_policy` and
    #: `update_check` were collected, carried through the brief and
    #: then dropped at this boundary, so the machine channel could not
    #: see an end-of-life date the brief had read. Hand-copying a
    #: nested model is how one fact comes to live in two places; the
    #: four flat keys below are derived from this one so they cannot
    #: disagree with it again.
    lifecycle: LifecycleFacts = Field(default_factory=LifecycleFacts)
    #: Whether the task read the lifecycle document at all. Without it
    #: a machine reader cannot tell "not read" from "read and says
    #: nothing", which is the same conflation `symbols_truncated`
    #: exists to prevent on the other section.
    lifecycle_read: bool = Field(default=False)
    patterns_naming_query: list[str] = Field(default_factory=list)
    #: How many matched before the cap, so `--json` can tell six
    #: patterns from six of seventy (reported as C18).
    patterns_naming_total: int = Field(default=0)
    identity_disputed: bool = Field(default=False)
    directive_text_fields: list[str] = Field(default_factory=list)
    verdict: None = Field(default=None)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def lifecycle_status(self) -> str:
        """The declared support status.

        Kept as a top-level key because consumers already read it, and
        derived rather than copied so it is the same string the
        `lifecycle` object carries.

        Returns:
            The status, or "" when the package states none.
        """
        return self.lifecycle.status

    @computed_field  # type: ignore[prop-decorator]
    @property
    def advisory_sources(self) -> list[GuardedUrl]:
        """Where the package says to ask about vulnerabilities.

        Returns:
            The guarded URLs, which are pointers and never a verdict
            (MIRI-CONSUMER-030/031).
        """
        return list(self.lifecycle.advisory_sources)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def replacement(self) -> str:
        """The successor the package declares, if any.

        Returns:
            The claim, carried for a human and never applied.
        """
        return self.lifecycle.replacement

    @computed_field  # type: ignore[prop-decorator]
    @property
    def replacement_namespace_differs(self) -> bool:
        """Whether that successor sits in another purl namespace.

        Returns:
            True when it does, which is the documented redirection
            signal.
        """
        return self.lifecycle.replacement_namespace_differs

    @classmethod
    def of(cls, brief: ConsumptionBrief) -> ConsumePayload:
        """Build the payload from a brief.

        Args:
            brief: The assembled brief.

        Returns:
            The machine payload. ``verdict`` is always null and is
            present deliberately: a consumer that omitted the key could
            be mistaken for one that computed a verdict and found
            nothing.
        """
        return cls(
            package=brief.package,
            purl=brief.purl,
            task=brief.task.value,
            steps=brief.steps,
            documents=brief.documents,
            symbols=brief.symbols,
            symbols_truncated=brief.symbols_truncated,
            symbols_matched=brief.symbols_matched,
            symbol_cap=brief.symbol_cap,
            index_was_filtered=brief.index_was_filtered,
            antipatterns=brief.quotable_antipatterns(),
            recent_changes=brief.recent_changes,
            reach_roots=brief.reach_roots,
            test_doubles=brief.test_doubles,
            test_patterns=brief.test_patterns,
            test_patterns_run=brief.test_patterns_run(),
            lifecycle=brief.lifecycle,
            lifecycle_read=brief.lifecycle_read,
            patterns_naming_query=brief.patterns_naming_query,
            patterns_naming_total=brief.patterns_naming_total,
            identity_disputed=brief.identity_disputed,
            directive_text_fields=brief.directives.fields,
        )


def list_consumable(query: str = "") -> Envelope:
    """The installed packages that ship agent metadata.

    The same question `miri_list_packages` answers over MCP, asked from
    the CLI, because that is where someone stands when `consume` says a
    package is not readable.

    Args:
        query: A case-insensitive filter on the name; empty lists all.

    Returns:
        The consumer contract's list envelope, or its error envelope when
        listing failed. Both are the contract's own shapes, so the caller
        publishes either as it stands.
    """
    return LocalMetadataProvider().list_packages(query or None)


def consume_package(
    package: str,
    *,
    task: TaskId = TaskId.FIRST_USE,
    query: str = "",
) -> ConsumptionBrief:
    """Run one Consumption Map task against an installed package.

    It reports; it never concludes. No URL is resolved, no declared file
    pointer is opened, and nothing found in metadata is executed.

    Args:
        package: The import name to read.
        task: Which Consumption Map task to run.
        query: Narrows routing steps, or names the symbol a resolve step
            should settle.

    Returns:
        The brief, with every step it ran and every step it skipped.

    Raises:
        ServiceError: USAGE_ERROR (exit 2) when no package is named;
            INVALID_PACKAGE_PATH when the package cannot be read.
    """
    if not package:
        raise ServiceError(
            ErrorCode.USAGE_ERROR, ERROR_NO_PACKAGE, exit_code=USAGE_EXIT_CODE
        )
    brief = BriefBuilder(LocalMetadataProvider()).build(package, query, task)
    if brief.error:
        raise ServiceError(
            ErrorCode.INVALID_PACKAGE_PATH,
            ERROR_UNREADABLE.format(package=package, reason=brief.error),
            suggestions=[_what_to_do(package, brief.error), SUGGESTION_LIST],
        )
    return brief


def _what_to_do(package: str, reason: str) -> str:
    """The first thing to try when a package can't be read.

    Args:
        package: The name as given.
        reason: The provider's error code.

    Returns:
        A suggestion that fits the reason.
    """
    if reason == DiscoveryErrorCode.METADATA_UNREADABLE:
        return SUGGESTION_UNREADABLE.format(package=package)
    names = InstalledInventory.scan().import_names(package)
    if not names:
        return SUGGESTION_INSTALLED.format(package=package)
    commands = " or ".join(f"`miri consume {name}`" for name in names)
    return SUGGESTION_IMPORT_NAME.format(package=package, commands=commands)
