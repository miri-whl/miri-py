"""Branded PDF rendering of a lint-report-v1 document.

The JSON report is the single data source — this module is a pure renderer
over it (plus standard presentation strings: check names, categories, and
suggested fixes looked up by check ID). It can never show different numbers
than the JSON.

PDF generation prints the HTML through headless Chrome (see
:mod:`.chrome_pdf`) — no Python rendering library, no system libraries; any
installed Chrome/Chromium/Edge works, and its absence degrades to a clear
message, never a crash.
"""

from __future__ import annotations

import base64
import json
from datetime import datetime
from importlib import resources
from pathlib import Path
from typing import Final

import jinja2

from ..config import current
from ..constants import (
    BRONZE_THRESHOLD,
    CHECKS_SOURCE_TREE,
    GOLD_THRESHOLD,
    SILVER_THRESHOLD,
)
from ..engine.findings import SkipReason, summarise
from ..engine.models import CheckDefinition
from ..engine.policy import get_policy
from ..engine.registry import CheckRegistry
from .lint_report import (
    LintReport,
    ReportArtifact,
    ReportOutcome,
    WireStatus,
)
from .pdf_summary import (  # noqa: F401 - re-exported dotted paths
    BAR_PRECISION,
    LEVEL_MUST_INITIAL,
    _against,
    _core_line,
    _section_bar,
    _section_bars,
    _substance_bars,
    _verdict_line,
)
from .presentation import (
    Authority,
    CategoryTable,
    CheckRow,
    EnvironmentalSkip,
    FailureCard,
    SkipSummary,
)
from .report import docs_url_of
from .triage import (  # noqa: F401 - re-exported dotted paths
    _EXAMPLE_NAME_PATTERN,
    _EXAMPLE_PURL_PATTERN,
    _SYMBOL_ACCESS,
    _VERSION_SUFFIX,
    GENERATE_COMMAND,
    _asserts_a_symbol,
)
from .triage import cascade_root as _cascade_root  # noqa: F401
from .triage import failed_ids as _failed_ids
from .triage import first_move as _first_move
from .triage import localize as _localize

#: The reference type that points outside the standard — a PEP, an RFC,
#: a spec. The "spec" type names a Miri document the check_id link
#: already reaches, so surfacing it again would be a second route to
#: the same page.
REFERENCE_EXTERNAL: Final[str] = "external"

TEMPLATE_PACKAGE: Final[str] = "miri_py.features.score.engine"
TEMPLATE_DIR: Final[str] = "templates"
TEMPLATE_NAME: Final[str] = "report.html.j2"
ASSETS_DIR: Final[str] = "assets"
PDF_UNAVAILABLE_HINT: Final[str] = (
    "PDF rendering needs Chrome, Chromium, or Edge installed "
    "(or MIRI_CHROME pointing at a browser binary)"
)


# The bar graph shows one decimal place.


def _vacuous_pass_details(report: LintReport) -> dict[str, str]:
    """Detail text for checks that passed over an absent artifact.

    A pass over an absent artifact is correct (these checks fire only
    on a shipped file that is wrong) but a bare "pass" reads as
    "present and valid" — the panel's first-time reader concluded
    exactly that. Which checks behave this way is family policy data
    (relations.yaml), never ids this module speaks itself.

    Args:
        report: The lint-report-v1 document.

    Returns:
        check id → note, for the ids whose subject artifact the
        substance inventory shows absent.
    """
    substance = report.scores.substance
    if substance is None:
        return {}
    absent = {row.name for row in substance.documents if not row.present}
    return {
        check_id: entry.note
        for check_id, entry in get_policy().vacuous_pass_notes.items()
        if entry.artifact in absent
    }


class PdfRenderError(Exception):
    """PDF rendering is unavailable or failed."""


def _generated_display(generated_at: str) -> str:
    """Human-readable run timestamp for the report header.

    Args:
        generated_at: The report's ISO-8601 ``generated_at`` value.

    Returns:
        The timestamp as ``YYYY-MM-DD HH:MM UTC``, or the raw value when it
        does not parse.
    """
    try:
        moment = datetime.fromisoformat(generated_at)
    except ValueError:
        return generated_at
    return moment.strftime("%Y-%m-%d %H:%M UTC")


def _logo_base64() -> str:
    """The packaged MIRI logo as base64 for data-URI embedding.

    Returns:
        Base64-encoded PNG bytes of the bundled logo.
    """
    logo_bytes = (
        resources.files(current().assets_package) / ASSETS_DIR / current().logo_filename
    ).read_bytes()
    return base64.b64encode(logo_bytes).decode("ascii")


def _outcome_detail(entry: ReportOutcome, artifact: ReportArtifact) -> str:
    """One-line detail for a report outcome entry.

    Args:
        entry: An outcome object from the report's outcomes array.
        artifact: The scored wheel, so a flag that needs an argument can
            say which one.

    Returns:
        The first violation message (with a +N suffix); for skips, either
        "not applicable" or "not assessed — re-run with <flag>" (an
        environmental skip is never the wheel's fault); a pass's own
        evidence where it carries any, else empty.
    """
    if entry.status is WireStatus.FAIL:
        return summarise([v.message for v in entry.violation_detail or []])
    if entry.status is not WireStatus.SKIPPED or entry.skip_reason is None:
        # A pass is usually silent, but one that rests on part of its
        # population says so: MIRI-PY-015 passing on 3 of 74 examples
        # read identically to 74 of 74 (miri-py #50), and this renderer
        # reached the HTML and PDF reports after the Rich table and the
        # JSON already carried it.
        return entry.evidence or ""
    described = entry.skip_reason.describe()
    if entry.skip_reason is not SkipReason.PREVIOUS_RELEASE_UNAVAILABLE:
        return described
    # "re-run with --previous-release" leaves the reader guessing what
    # to pass. The report knows the identity; say which wheel it wants.
    name = artifact.name or "this package"
    version = artifact.version
    wanted = f"the wheel you shipped before {version}" if version else "the prior wheel"
    return f"{described} — pass {wanted} for {name}"


def _format_target(text: str) -> str:
    """Pretty-print a target-state example for code-block rendering.

    Args:
        text: The check definition's compliant example.

    Returns:
        Indented JSON when the text parses as JSON; otherwise unchanged.
    """
    try:
        return json.dumps(json.loads(text), indent=2)
    except ValueError:
        return text


def _skip_summary(report: LintReport, registry: CheckRegistry) -> SkipSummary | None:
    """Group skipped checks into environmental vs not-applicable.

    Args:
        report: The lint-report-v1 document.

    Returns:
        The environmental skips grouped by the flag that recovers them,
        with a count of the not-applicable ones; None when nothing was
        skipped.
    """
    environmental: dict[SkipReason, list[str]] = {}
    not_applicable = 0
    for entry in report.outcomes:
        if entry.status is not WireStatus.SKIPPED:
            continue
        reason = entry.skip_reason
        if reason is None:
            continue
        if reason is SkipReason.CONDITION_NOT_APPLICABLE:
            not_applicable += 1
            continue
        environmental.setdefault(reason, []).append(entry.check_id)
    if not environmental and not not_applicable:
        return None
    must_unassessed = sum(
        1
        for ids in environmental.values()
        for check_id in ids
        if registry.get(check_id).level.initial == LEVEL_MUST_INITIAL
    )
    return SkipSummary(
        must_unassessed=must_unassessed,
        environmental=[
            EnvironmentalSkip(flag=reason.recovery_flag, count=len(ids), ids=ids)
            for reason, ids in environmental.items()
        ],
        not_applicable=not_applicable,
    )


def _failure_card(
    definition: CheckDefinition, entry: ReportOutcome, artifact: ReportArtifact
) -> FailureCard:
    """One failed check's fix card.

    Args:
        definition: The check's canonical definition.
        entry: Its outcome in this report.
        artifact: The scored wheel, for localizing example copy.

    Returns:
        The card. `blocked_by` is filled in by the caller, which is the
        only place that knows what else failed.
    """
    return FailureCard(
        check_id=definition.id,
        name=definition.name,
        level=definition.level.value,
        severity=definition.severity.default.value,
        violations=list(entry.violation_detail or []),
        why=definition.long_description,
        suggested_fix=_localize(definition.suggested_fix, artifact),
        compliant=_format_target(_localize(definition.examples.compliant, artifact)),
        docs_url=docs_url_of(definition),
        authorities=[
            Authority(title=reference.title, url=reference.url)
            for reference in definition.references
            if reference.type == REFERENCE_EXTERNAL
        ],
    )


def _presentation_rows(
    report: LintReport, registry: CheckRegistry
) -> tuple[list[CategoryTable], list[FailureCard]]:
    """Shape the report's outcomes for the template.

    Args:
        report: The lint report.
        registry: Canonical definitions for names, categories, and fixes.

    Returns:
        (categories, failures): one table per checklist category, each
        carrying its section score, and one card per failed check.
        Cascade children (their failed prerequisite is the real fix)
        carry ``blocked_by`` and render as compact cards; example copy is
        localized to the scored wheel's identity.
    """
    by_id = {entry.check_id: entry for entry in report.outcomes}
    failed_ids = _failed_ids(report)
    bars = {bar.category: bar for bar in _section_bars(report)}
    artifact = report.artifact
    vacuous = _vacuous_pass_details(report)
    categories: list[CategoryTable] = []
    failures: list[FailureCard] = []

    # Bucket rather than groupby: the freshness checks (041-044) sit at
    # the end of the registry but belong to earlier categories, and
    # contiguous grouping rendered those categories twice.
    buckets: dict[str, list[CheckDefinition]] = {}
    for definition in registry.active():
        buckets.setdefault(_category_of(definition), []).append(definition)
    for category, definitions in buckets.items():
        rows: list[CheckRow] = []
        for definition in definitions:
            entry = by_id.get(definition.id)
            if entry is None:
                continue
            rows.append(
                _check_row(definition, entry, artifact, vacuous.get(definition.id, ""))
            )
            if entry.status is not WireStatus.FAIL:
                continue
            parent = get_policy().prerequisites.get(definition.id, "")
            failures.append(
                _failure_card(definition, entry, artifact).model_copy(
                    update={"blocked_by": parent if parent in failed_ids else ""}
                )
            )
        if not rows:
            continue
        bar = bars.get(category)
        if bar is not None:
            # The freshness checks fold into earlier categories now, so
            # the header must count the skips its own table shows, not
            # the wire section's original grouping.
            table_skips = sum(1 for row in rows if row.status is WireStatus.SKIPPED)
            bar = bar.model_copy(update={"skipped": table_skips})
        categories.append(CategoryTable(category=category, rows=rows, section=bar))

    return categories, failures


def _category_of(definition: CheckDefinition) -> str:
    """The category a check belongs to.

    Args:
        definition: The check's canonical definition.

    Returns:
        Its category — the bucket its table groups by, whatever its
        position in checklist order.
    """
    return definition.category


def _check_row(
    definition: CheckDefinition,
    entry: ReportOutcome,
    artifact: ReportArtifact,
    vacuous_note: str = "",
) -> CheckRow:
    """One check's line in its category table.

    Args:
        definition: The check's canonical definition.
        entry: Its outcome in this report.
        artifact: The scored wheel, for flags that need an argument.
        vacuous_note: Detail for a pass over an absent artifact.

    Returns:
        The row.
    """
    return CheckRow(
        check_id=definition.id,
        name=definition.name,
        level=definition.level.initial,
        weight=definition.weight,
        status=entry.status,
        detail=_outcome_detail(entry, artifact) or vacuous_note,
        core=definition.id in get_policy().core_profile,
        docs_url=docs_url_of(definition),
    )


def render_html(report: LintReport, registry: CheckRegistry) -> str:
    """Render a lint-report-v1 document as a standalone HTML report.

    This is the whole report: the verdict, every failing check, the
    cheapest-first work order and the per-artifact inventory. It was
    already built on the way to the PDF, written to a temporary file for
    Chrome to print, and then deleted, so a reader who had no Chrome had
    no readable report at all and a CI job had nothing to upload.

    Args:
        report: The lint-report-v1 document (the single data source).
        registry: Canonical definitions for presentation strings.

    Returns:
        A complete HTML document, styling and logo inlined.
    """
    template_text = (
        resources.files(TEMPLATE_PACKAGE) / TEMPLATE_DIR / TEMPLATE_NAME
    ).read_text()
    # StrictUndefined, deliberately. The footer read
    # `report.checklist.version` where the model declares
    # `checklist_version`, and jinja renders an unknown attribute as the
    # empty string — so every PDF this tool has produced said
    # "Checklist  @ cc5d0a4fece9" with the version silently missing. A
    # renamed field must fail the render, not blank a line.
    template = jinja2.Environment(
        autoescape=True, undefined=jinja2.StrictUndefined
    ).from_string(template_text)
    categories, failures = _presentation_rows(report, registry)
    html = template.render(
        report=report,
        categories=categories,
        failures=failures,
        sections=_section_bars(report),
        # Read off the report rather than recomputed: computing it here
        # was what made this the only channel that had it. The fallback
        # is for the published entry points, which take any LintReport
        # — a caller rebuilding one from stored JSON predates the field
        # and would otherwise lose a banner it used to get.
        first_move=report.first_move
        or _first_move(report, registry, _failed_ids(report)),
        skip_summary=_skip_summary(report, registry),
        substance_bars=_substance_bars(report),
        verdict_line=_verdict_line(report),
        core_line=_core_line(report, registry),
        bronze_threshold=BRONZE_THRESHOLD,
        silver_threshold=SILVER_THRESHOLD,
        gold_threshold=GOLD_THRESHOLD,
        checks_source_url=CHECKS_SOURCE_TREE.format(
            sha=report.checklist.checks_commit_sha
        ),
        generated_display=_generated_display(report.generated_at),
        logo_base64=_logo_base64(),
    )
    return str(html)


def render_pdf(report: LintReport, registry: CheckRegistry, output_path: Path) -> None:
    """Render a lint-report-v1 document as a branded PDF.

    Args:
        report: The lint-report-v1 document (the single data source).
        registry: Canonical definitions for presentation strings.
        output_path: Where to write the PDF.

    Raises:
        PdfRenderError: When no Chrome/Chromium/Edge browser is available
            or rendering fails.
    """
    html = render_html(report, registry)
    from .chrome_pdf import ChromeNotFoundError, render_html_to_pdf

    try:
        render_html_to_pdf(html, output_path)
    except ChromeNotFoundError as exc:
        raise PdfRenderError(f"{PDF_UNAVAILABLE_HINT} (cause: {exc})")
