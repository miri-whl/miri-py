"""The rows the report renderers hand their templates.

Both renderers — the Rich table in `score_cmd` and the PDF template —
shaped their rows as dict literals with string keys: a check row of eight
keys, a failure card of ten, a section bar built by splatting
`section.as_document()` and adding two derived keys, and a first-move
block whose groups were dicts inside a dict. Jinja reads those with
attribute syntax (`row.check_id`), so a renamed key does not fail the
template — it renders an empty cell, and the PDF ships with a blank
column.

Nothing here recomputes anything. Every value is either copied from the
report or from the check definition; the two derived values a bar needs
(its percentage and its tier) belong to `ReportSection`, which now
computes them itself.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from ..constants import (
    BRONZE_THRESHOLD,
    GOLD_THRESHOLD,
    PERFECT_THRESHOLD,
    SILVER_THRESHOLD,
)
from .lint_report import ReportViolation, WireStatus

# A tier at the bottom of the scale takes everything left over.
NO_THRESHOLD: Final[float] = 0.0


class SectionTier(StrEnum):
    """How well one checklist section scored, as a five-step scale.

    The five names were `SECTION_TIER_*` constants, the thresholds that
    pick between them lived in `scoring.section_tier`, and the colours
    they render in lived in a `_SECTION_TIER_STYLES` dict in `score_cmd`
    — three places, none of which the type system tied together. The
    member value is the CSS class the PDF template writes; `color` is
    the Rich style the terminal table writes.

    Declaration order is the scale, highest first: `for_percent` returns
    the first tier the percentage reaches.

    Attributes:
        threshold: The lowest percentage that earns this tier.
        color: The hex colour both renderers draw the bar in.
    """

    threshold: float
    color: str

    PERFECT = ("perfect", PERFECT_THRESHOLD, "#6ab4fa")
    GOLD = ("gold", GOLD_THRESHOLD, "#01c761")
    SILVER = ("silver", SILVER_THRESHOLD, "#ffbd2d")
    BRONZE = ("bronze", BRONZE_THRESHOLD, "#ff911c")
    CRITICAL = ("critical", NO_THRESHOLD, "#ff4c40")

    def __new__(cls, value: str, threshold: float, color: str) -> SectionTier:
        """Attach each tier's threshold and colour to the member.

        Args:
            value: The CSS class name, which is also the member value.
            threshold: The lowest percentage that earns the tier.
            color: The hex colour to draw its bar in.

        Returns:
            The member.
        """
        member = str.__new__(cls, value)
        member._value_ = value
        member.threshold = threshold
        member.color = color
        return member

    @classmethod
    def for_percent(cls, percent: float) -> SectionTier:
        """The tier a section's earned percentage falls in.

        Args:
            percent: The section's earned share of its possible points,
                0-100.

        Returns:
            The highest tier whose threshold the percentage reaches.
        """
        for tier in cls:
            if percent >= tier.threshold:
                return tier
        return cls.CRITICAL


class PresentationModel(BaseModel):
    """Base for a row a template renders.

    Frozen, because a template renders a row and never edits one.
    """

    model_config = ConfigDict(frozen=True)


class CheckRow(PresentationModel):
    """One check's line in a category table.

    Attributes:
        check_id: The check's id.
        name: Its name, from the definition rather than the report.
        level: MUST or SHOULD, as the narrow column's single letter.
        weight: Its weight in points.
        status: pass, fail or skipped.
        detail: The one-line explanation of that status.
        core: Whether it belongs to the Miri Core profile.
        docs_url: The check's page on the standard. Every row carries
            one: only the two root failures in a forty-check report
            linked anywhere outside the document, and a passing or
            skipped id linked nowhere at all.
    """

    check_id: str = ""
    name: str = ""
    level: str = ""
    weight: int = 0
    status: WireStatus
    detail: str = ""
    core: bool = False
    docs_url: str = ""

    @property
    def failed(self) -> bool:
        """Whether this check failed.

        The dict carried this as its own key, computed beside `status`
        from the same value — so a row could say `pass` and `failed`
        at once.

        Returns:
            True when the status is fail.
        """
        return self.status is WireStatus.FAIL


class Authority(PresentationModel):
    """One external document a check derives from.

    Attributes:
        title: How the definition names it, e.g. "PEP 770".
        url: Where to read it.
    """

    title: str = ""
    url: str = ""


class FailureCard(PresentationModel):
    """One failed check's fix card.

    Attributes:
        check_id: The check's id.
        name: Its name.
        level: MUST or SHOULD, spelled out.
        severity: The violation's health impact.
        violations: What it found, already localized.
        why: The definition's long description.
        suggested_fix: What to do, localized to this wheel.
        compliant: The target state, localized and pretty-printed.
        docs_url: Where the full write-up lives.
        blocked_by: The failed prerequisite that is the real fix, or
            empty when this check is its own root cause.
        authorities: The external documents the check derives from —
            the PEP or spec that makes it a rule rather than an opinion.
            Definitions have always carried these and the report dropped
            them, so a card could assert "PEP 770" with no way to reach
            it. Miri's own pages are excluded: the docs_url above
            already goes there.
    """

    check_id: str = ""
    name: str = ""
    level: str = ""
    severity: str = ""
    violations: list[ReportViolation] = Field(default_factory=list)
    why: str = ""
    suggested_fix: str = ""
    compliant: str = ""
    docs_url: str = ""
    blocked_by: str = ""
    authorities: list[Authority] = Field(default_factory=list)


class SectionBar(PresentationModel):
    """One section's bar in the score graph.

    Attributes:
        category: Which section.
        earned: Points earned.
        possible: Points available.
        percent: The earned share, rounded for display.
        tier: Which tier that share falls in.
        skipped: Checks in the section this run did not assess — a
            full-marks headline must not hide unassessed MUSTs.
    """

    category: str = ""
    earned: int = 0
    possible: int = 0
    percent: float = 0.0
    tier: SectionTier = SectionTier.CRITICAL
    skipped: int = 0


class CategoryTable(PresentationModel):
    """One checklist category's table.

    The template used to carry this as a `(category, rows)` tuple and
    look its score up in a `section_by_category` dict keyed by the same
    string, guarded by an `in` test. The section rides on the table
    instead.

    Attributes:
        category: The category name.
        rows: Its checks, in checklist order.
        section: Its score, when the report scored the category.
    """

    category: str = ""
    rows: list[CheckRow] = Field(default_factory=list)
    section: SectionBar | None = None


class FirstMoveGroup(PresentationModel):
    """One root cause and the failures it clears.

    Attributes:
        root: The check to fix first.
        name: Its name.
        clears: The cascade children that re-evaluate once it passes.
    """

    root: str = ""
    name: str = ""
    clears: list[str] = Field(default_factory=list)


class FirstMove(PresentationModel):
    """The root-cause triage banner.

    Attributes:
        total: How many MUST checks failed.
        groups: The root causes, most-clearing first.
        command: The one command that regenerates the missing metadata
            artifacts, or empty when no root is one of them.
        layout_note: The step BEFORE the command when teaching content
            ships somewhere pip installs detached — generating metadata
            only helps once the content is where agents can read it.
    """

    total: int = 0
    groups: list[FirstMoveGroup] = Field(default_factory=list)
    command: str = ""
    layout_note: str = ""


class EnvironmentalSkip(PresentationModel):
    """Checks skipped for one missing capability.

    Attributes:
        flag: The flag that would enable them.
        count: How many were skipped for it.
        ids: Which ones.
    """

    flag: str = ""
    count: int = 0
    ids: list[str] = Field(default_factory=list)


class SkipSummary(PresentationModel):
    """Why checks were skipped, grouped for the report.

    Attributes:
        environmental: Skipped for a capability the run lacked.
        not_applicable: Skipped because their trigger was absent.
        must_unassessed: How many environmental skips are MUST checks —
            the ones holding the grade at undetermined; the banner said
            "10 skipped" while the verdict said "6 MUST not assessed"
            and never bridged the two.
    """

    environmental: list[EnvironmentalSkip] = Field(default_factory=list)
    not_applicable: int = 0
    must_unassessed: int = 0
