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
import re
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
    FirstMove,
    FirstMoveGroup,
    SkipSummary,
)
from .report import docs_url_of

#: The reference type that points outside the standard — a PEP, an RFC,
#: a spec. The "spec" type names a Miri document the check_id link
#: already reaches, so surfacing it again would be a second route to
#: the same page.
REFERENCE_EXTERNAL: Final[str] = "external"

TEMPLATE_PACKAGE: Final[str] = "miri_py.linter.checks"
TEMPLATE_DIR: Final[str] = "templates"
TEMPLATE_NAME: Final[str] = "report.html.j2"
ASSETS_DIR: Final[str] = "assets"
PDF_UNAVAILABLE_HINT: Final[str] = (
    "PDF rendering needs Chrome, Chromium, or Edge installed "
    "(or MIRI_CHROME pointing at a browser binary)"
)


# The one command that (re)generates every metadata artifact the MUST
# checks look for — shown up top when those checks fail. It names no
# installer: miri-py is not on PyPI, and a report whose headline advice
# is a command that 404s teaches the reader to distrust the rest of it.
GENERATE_COMMAND: Final[str] = "miri build"

# Example-identity tokens that appear in standard check examples. Cards
# substitute the scored wheel's real identity so a developer never has to
# translate stranger packages ({{...}} placeholders are the standard's
# template-ready convention; the named tokens cover current YAML copy).
_VERSION_SUFFIX: Final[str] = r"(?:[-@=]=?\d[\w.!+-]*)?"
#: A dotted access straight after an example package name. Everything
#: after the dot is a symbol this code cannot verify against the wheel,
#: so the name in front of it stays generic.
_SYMBOL_ACCESS: Final[re.Pattern[str]] = re.compile(r"\.[A-Za-z_][A-Za-z0-9_]*")

_EXAMPLE_NAME_PATTERN: Final[re.Pattern[str]] = re.compile(
    # Upstream standardized on example-internal / example-sdk(-ng) at
    # 58b44cd; the acme/weather tokens are kept defensively for older
    # check text.
    r"\b(?:example[-_]sdk(?:[-_]ng)?|example[-_]internal"
    r"|acme[-_]billing|weather[-_]sdk(?:[-_]ng)?)" + _VERSION_SUFFIX
)
_EXAMPLE_PURL_PATTERN: Final[re.Pattern[str]] = re.compile(
    r"pkg:pypi/[A-Za-z0-9._-]+@[A-Za-z0-9.!+_-]+"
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


def _localize(text: str, artifact: ReportArtifact) -> str:
    """Substitute the scored wheel's identity into standard example text.

    Args:
        text: Example or fix copy from a check definition.
        artifact: The report's artifact object (name/version/purl).

    Returns:
        The text with placeholder tokens ({{package}}, {{version}},
        {{purl}}), example purls, and known stranger-package names
        replaced by the wheel's real identity. Unknown text is unchanged.
    """
    name = artifact.name.strip()
    version = artifact.version.strip()
    purl = (artifact.purl or "").strip()
    if not name:
        return text
    # The importable spelling: what example code must use. Hyphenated
    # distribution names are not Python identifiers, and substituting
    # one into `except example_sdk.Error:` shipped a SyntaxError as our
    # own prescribed fix.
    import_name = artifact.import_name.strip() or re.sub(r"[-_.]+", "_", name).lower()
    escaped = re.sub(r"[-_.]+", "_", name)
    localized = (
        text.replace("{{package}}", name)
        .replace("{{version}}", version)
        .replace("{{purl}}", purl)
    )
    if purl:
        localized = _EXAMPLE_PURL_PATTERN.sub(purl, localized)

    def _identity(match: re.Match[str]) -> str:
        token = match.group(0)
        if _asserts_a_symbol(localized, match.end()):
            # `example_sdk.AuthenticationError` is honest generic
            # boilerplate — a reader takes it as "your SDK's auth
            # error". Renaming the prefix turns it into a claim that
            # THIS package has that class, and the standard's templates
            # are full of symbols no particular wheel defines. A review
            # panel read a tinystat report prescribing
            # `tinystat.AuthenticationError` for a statistics library.
            #
            # We cannot check the symbol here — this function has the
            # artifact's identity, not its api_index — so the honest
            # move is to leave the placeholder visible. A mixed card
            # that says `tinystat` where we know and `example_sdk`
            # where we are quoting a template is not inconsistent; it
            # is the difference being shown.
            return token
        if any(ch.isdigit() for ch in token) and version:
            # A versioned token is a wheel-file reference; `name@version`
            # is not a filename anything accepts.
            return f"{escaped}-{version}-py3-none-any.whl"
        if "_" in token:
            # Underscore spelling marks code and wheel-path contexts.
            return import_name
        return name

    return _EXAMPLE_NAME_PATTERN.sub(_identity, localized)


def _asserts_a_symbol(text: str, end: int) -> bool:
    """Whether the token at `end` is the prefix of an API claim.

    `example_sdk.Client` names something; `example_sdk` alone names a
    package. Substituting the first asserts that the target wheel
    defines that symbol, which nothing here has checked.

    Args:
        text: The text being localized.
        end: Index just past the matched token.

    Returns:
        True when a dot and an identifier follow immediately.
    """
    return bool(_SYMBOL_ACCESS.match(text, end))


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


def _cascade_root(check_id: str, failed_ids: set[str]) -> str:
    """The ultimate root of a failed check's prerequisite chain.

    Args:
        check_id: The failed check.
        failed_ids: All failed check ids in this report.

    Returns:
        The furthest ancestor whose own prerequisite did not fail (the
        check itself when it has no failed prerequisite).
    """
    return get_policy().cascade_root(check_id, frozenset(failed_ids))


def _first_move(
    report: LintReport, registry: CheckRegistry, failed_ids: set[str]
) -> FirstMove | None:
    """The root-cause triage block: N MUST failures → M root artifacts.

    Args:
        report: The lint-report-v1 document.
        registry: Canonical definitions for names.
        failed_ids: All failed check ids in this report.

    Returns:
        One group per root MUST failure with the cascade children it
        clears; None when the wheel has no MUST failures. The generate
        command appears only when a root is a metadata artifact the
        build tooling produces.
    """
    must_failures = list(report.must_failures)
    if not must_failures:
        return None
    groups: dict[str, list[str]] = {}
    for check_id in must_failures:
        root = _cascade_root(check_id, failed_ids)
        groups.setdefault(root, [])
        if check_id != root:
            groups[root].append(check_id)
    ordered = sorted(groups.items(), key=lambda item: -len(item[1]))
    artifact_checks = get_policy().metadata_artifact_checks
    show_command = any(root in artifact_checks for root, _ in ordered)
    substance = report.scores.substance
    layout_note = ""
    orphaned = substance.layout_orphaned_payload if substance is not None else 0
    if substance is not None and (substance.layout_misplaced_files or orphaned):
        # Both counts, named. This said "2 teaching file(s)" while the
        # work order two sections later said "3 file(s) to move", and a
        # reader comparing them concluded the report could not count.
        # The third file was package data, which is not a teaching file
        # — so the number was right and the sentence was incomplete.
        payload_note = (
            f", and {orphaned} package data file(s) the code opens at "
            "runtime — those raise FileNotFoundError after a clean install"
            if orphaned
            else ""
        )
        layout_note = (
            f"Before the command: {substance.layout_misplaced_files} teaching "
            f"file(s) ({substance.layout_misplaced_bytes // 1024}KB) ship in "
            f"the PEP 427 .data scheme{payload_note}, so pip installs them "
            "outside the package where no importing reader finds them "
            "(orphaned). Mirror them into the import package first — the "
            "MOVES list in the Substance layout row names every move — then "
            "run the command below so the build attaches and verifies them."
        )
    return FirstMove(
        total=len(must_failures),
        groups=[
            FirstMoveGroup(root=root, name=registry.get(root).name, clears=clears)
            for root, clears in ordered
        ],
        command=GENERATE_COMMAND if show_command else "",
        layout_note=layout_note,
    )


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


def _failed_ids(report: LintReport) -> set[str]:
    """Every check that failed in this report.

    Args:
        report: The lint report.

    Returns:
        Their check ids.
    """
    return {
        entry.check_id for entry in report.outcomes if entry.status is WireStatus.FAIL
    }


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
        first_move=_first_move(report, registry, _failed_ids(report)),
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
