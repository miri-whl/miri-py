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
from typing import Any, Final

import jinja2
from pydantic import BaseModel, ConfigDict

from .constants import (
    BRONZE_THRESHOLD,
    CORE_PROFILE_CHECK_IDS,
    GOLD_THRESHOLD,
    SILVER_THRESHOLD,
)
from .registry import CheckRegistry
from .report import docs_url_of
from .scoring import section_tier

TEMPLATE_PACKAGE: Final[str] = "miri_py.linter.checks"
TEMPLATE_DIR: Final[str] = "templates"
TEMPLATE_NAME: Final[str] = "report.html.j2"
ASSETS_PACKAGE: Final[str] = "miri_py"
ASSETS_DIR: Final[str] = "assets"
LOGO_FILENAME: Final[str] = "miri-green.png"
PDF_UNAVAILABLE_HINT: Final[str] = (
    "PDF rendering needs Chrome, Chromium, or Edge installed "
    "(or MIRI_CHROME pointing at a browser binary)"
)

# Presentation-only cascade map: a failed check whose prerequisite ALSO
# failed is a cascade child — creating the parent's artifact is the real
# fix, and the child re-evaluates once it exists. This encodes check
# semantics (which file each check reads), not standard policy.
CHECK_PREREQUISITE: Final[dict[str, str]] = {
    "MIRI-PY-007": "MIRI-PY-006",
    "MIRI-PY-008": "MIRI-PY-006",
    "MIRI-PY-018": "MIRI-PY-006",
    "MIRI-PY-019": "MIRI-PY-018",
    "MIRI-PY-020": "MIRI-PY-018",
    "MIRI-PY-021": "MIRI-PY-018",
    "MIRI-PY-022": "MIRI-PY-018",
    "MIRI-PY-023": "MIRI-PY-018",
    "MIRI-PY-033": "MIRI-PY-018",
}

# Environmental skip reasons and the capability flag that recovers each —
# these are "not assessed here", never the wheel's fault.
ENVIRONMENTAL_SKIP_FLAGS: Final[dict[str, str]] = {
    "network_unavailable": "--network",
    "execution_disabled": "--execute",
    "previous_release_unavailable": "--previous-release",
}
SKIP_NOT_APPLICABLE: Final[str] = "condition_not_applicable"

# The one command that (re)generates every metadata artifact the MUST
# checks look for — shown up top when those checks fail.
GENERATE_COMMAND: Final[str] = "pip install miri-py && miri build"
METADATA_ARTIFACT_CHECKS: Final[frozenset] = frozenset(
    {"MIRI-PY-006", "MIRI-PY-011", "MIRI-PY-016", "MIRI-PY-018"}
)

# Example-identity tokens that appear in standard check examples. Cards
# substitute the scored wheel's real identity so a developer never has to
# translate stranger packages ({{...}} placeholders are the standard's
# template-ready convention; the named tokens cover current YAML copy).
_VERSION_SUFFIX: Final[str] = r"(?:[-@=]=?\d[\w.!+-]*)?"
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
        resources.files(ASSETS_PACKAGE) / ASSETS_DIR / LOGO_FILENAME
    ).read_bytes()
    return base64.b64encode(logo_bytes).decode("ascii")


class OutcomeViolation(BaseModel):
    """One violation recorded against a check outcome.

    Attributes:
        message: What the check reported.
    """

    model_config = ConfigDict(frozen=True, extra="allow")

    message: str = ""


class OutcomeEntry(BaseModel):
    """One check's outcome, as the score report records it.

    Read out of the report's `outcomes` array, which is a
    `dict[str, Any]` document — so `entry["status"]` and
    `violations[0]["message"]` were `Any`, and the two functions below
    were declared to return `str` while returning whatever the JSON
    happened to hold.

    Attributes:
        check_id: Which check this is about.
        status: pass, fail or skipped.
        violation_detail: What the check reported, when it failed.
        skip_reason: Why it did not run, when it did not.
    """

    model_config = ConfigDict(frozen=True, extra="allow")

    check_id: str = ""
    status: str = ""
    violation_detail: tuple[OutcomeViolation, ...] = ()
    skip_reason: str = ""


class ReportArtifact(BaseModel):
    """The scored wheel's identity, as the report records it.

    Attributes:
        name: The distribution name.
        version: Its version.
        purl: Its package URL.
    """

    model_config = ConfigDict(frozen=True, extra="allow")

    name: str = ""
    version: str = ""
    purl: str = ""


def _outcome_detail(entry: OutcomeEntry) -> str:
    """One-line detail for a report outcome entry.

    Args:
        entry: An outcome object from the report's outcomes array.

    Returns:
        The first violation message (with a +N suffix); for skips, either
        "not applicable" or "not assessed — re-run with <flag>" (an
        environmental skip is never the wheel's fault); empty for passes.
    """
    violations = entry.violation_detail
    if entry.status == "fail" and violations:
        detail = violations[0].message
        if len(violations) > 1:
            detail += f" (+{len(violations) - 1} more)"
        return detail
    if entry.status == "skipped":
        reason = entry.skip_reason
        if reason == SKIP_NOT_APPLICABLE:
            return "not applicable"
        flag = ENVIRONMENTAL_SKIP_FLAGS.get(reason)
        if flag:
            return f"not assessed — re-run with {flag}"
        return reason.replace("_", " ")
    return ""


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
    purl = artifact.purl.strip()
    if not name:
        return text
    localized = (
        text.replace("{{package}}", name)
        .replace("{{version}}", version)
        .replace("{{purl}}", purl)
    )
    if purl:
        localized = _EXAMPLE_PURL_PATTERN.sub(purl, localized)

    def _identity(match: re.Match[str]) -> str:
        had_version = any(ch.isdigit() for ch in match.group(0))
        if had_version and version:
            return f"{name}@{version}"
        return name

    return _EXAMPLE_NAME_PATTERN.sub(_identity, localized)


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
    current = check_id
    while CHECK_PREREQUISITE.get(current) in failed_ids:
        current = CHECK_PREREQUISITE[current]
    return current


def _first_move(
    report: dict[str, Any], registry: CheckRegistry, failed_ids: set[str]
) -> dict[str, Any] | None:
    """The root-cause triage block: N MUST failures → M root artifacts.

    Args:
        report: The lint-report-v1 document.
        registry: Canonical definitions for names.
        failed_ids: All failed check ids in this report.

    Returns:
        {total, groups, command} where each group is one root MUST
        failure with the cascade children it clears; None when the wheel
        has no MUST failures. The generate command appears only when a
        root is a metadata artifact the build tooling produces.
    """
    must_failures = list(report.get("must_failures", []))
    if not must_failures:
        return None
    groups: dict[str, list[str]] = {}
    for check_id in must_failures:
        root = _cascade_root(check_id, failed_ids)
        groups.setdefault(root, [])
        if check_id != root:
            groups[root].append(check_id)
    ordered = sorted(groups.items(), key=lambda item: -len(item[1]))
    show_command = any(root in METADATA_ARTIFACT_CHECKS for root, _ in ordered)
    return {
        "total": len(must_failures),
        "groups": [
            {
                "root": root,
                "name": registry.get(root).name,
                "clears": clears,
            }
            for root, clears in ordered
        ],
        "command": GENERATE_COMMAND if show_command else "",
    }


def _skip_summary(report: dict[str, Any]) -> dict[str, Any] | None:
    """Group skipped checks into environmental vs not-applicable.

    Args:
        report: The lint-report-v1 document.

    Returns:
        {environmental: [{flag, count, ids}], not_applicable: int}, or
        None when nothing was skipped.
    """
    environmental: dict[str, list[str]] = {}
    not_applicable = 0
    for entry in report["outcomes"]:
        if entry["status"] != "skipped":
            continue
        reason = entry.get("skip_reason", "")
        if reason == SKIP_NOT_APPLICABLE:
            not_applicable += 1
        elif reason in ENVIRONMENTAL_SKIP_FLAGS:
            environmental.setdefault(reason, []).append(entry["check_id"])
    if not environmental and not not_applicable:
        return None
    return {
        "environmental": [
            {
                "flag": ENVIRONMENTAL_SKIP_FLAGS[reason],
                "count": len(ids),
                "ids": ids,
            }
            for reason, ids in environmental.items()
        ],
        "not_applicable": not_applicable,
    }


def _verdict_line(report: dict[str, Any]) -> str:
    """The Conformance card's one-line verdict.

    Args:
        report: The lint-report-v1 document.

    Returns:
        Band + CONFORMING for a conforming wheel; otherwise the honest
        gate statement with the MUST-failure count as the hero number.
    """
    detail = report["scores"]["conformance_detail"]
    if detail["is_conforming"]:
        return f"{detail['band'].upper()} · CONFORMING"
    count = len(report.get("must_failures", []))
    return (
        f"NOT YET CONFORMING — {count} MUST check(s) failing; "
        "the gate decides, not the score"
    )


def _core_line(report: dict[str, Any]) -> str:
    """The Conformance card's Miri Core on-ramp line.

    Args:
        report: The lint-report-v1 document.

    Returns:
        Core conformance status, with the failing Core-check count as the
        distance to the on-ramp when not yet Core-conforming.
    """
    if report["scores"].get("core_conforming"):
        return "Miri Core profile: CONFORMING"
    core_failing = sorted(
        check_id
        for check_id in report.get("must_failures", [])
        if check_id in CORE_PROFILE_CHECK_IDS
    )
    if not core_failing:
        return "Miri Core profile: not yet conforming"
    return (
        f"Miri Core profile: {len(core_failing)} Core check(s) from "
        "conforming — the on-ramp milestone"
    )


def _presentation_rows(
    report: dict[str, Any], registry: CheckRegistry
) -> tuple[list, list]:
    """Shape the report's outcomes for the template.

    Args:
        report: The lint-report-v1 document.
        registry: Canonical definitions for names, categories, and fixes.

    Returns:
        (categories, failures): category-grouped row lists in checklist
        order, and failed checks with their violations, rationale
        (``why``), suggested fix, compliant target state, and docs link.
        Cascade children (their failed prerequisite is the real fix)
        carry ``blocked_by`` and render as compact cards; example copy is
        localized to the scored wheel's identity.
    """
    by_id = {entry["check_id"]: entry for entry in report["outcomes"]}
    failed_ids = {
        entry["check_id"] for entry in report["outcomes"] if entry["status"] == "fail"
    }
    artifact = ReportArtifact.model_validate(report.get("artifact", {}))
    categories: list = []
    failures: list = []
    for definition in registry.active():
        raw_entry = by_id.get(definition.id)
        if raw_entry is None:
            continue
        entry = OutcomeEntry.model_validate(raw_entry)
        row = {
            "check_id": definition.id,
            "name": definition.name,
            "level": definition.level.value[0],
            "weight": definition.weight,
            "status": entry.status,
            "detail": _outcome_detail(entry),
            "core": definition.id in CORE_PROFILE_CHECK_IDS,
            "failed": entry.status == "fail",
        }
        if not categories or categories[-1][0] != definition.category:
            categories.append((definition.category, []))
        categories[-1][1].append(row)
        if entry.status == "fail":
            parent = CHECK_PREREQUISITE.get(definition.id)
            failures.append(
                {
                    "check_id": definition.id,
                    "name": definition.name,
                    "level": definition.level.value,
                    "severity": definition.severity.default.value,
                    "violations": [v.model_dump() for v in entry.violation_detail],
                    "why": definition.long_description,
                    "suggested_fix": _localize(definition.suggested_fix, artifact),
                    "compliant": _format_target(
                        _localize(definition.examples.compliant, artifact)
                    ),
                    "docs_url": docs_url_of(definition),
                    "blocked_by": parent if parent in failed_ids else "",
                }
            )
    return categories, failures


def _section_bars(report: dict[str, Any]) -> list:
    """Shape the report's section scores for the bar graph.

    Args:
        report: The lint-report-v1 document.

    Returns:
        One row per section with the earned percentage and five-tier color
        class precomputed (a zero-possible section renders a full bar).
    """
    bars: list = []
    for section in report.get("sections", []):
        possible = section["possible"]
        percent = 100.0 if possible == 0 else 100.0 * section["earned"] / possible
        bars.append(
            {
                **section,
                "percent": round(percent, 1),
                "tier": section_tier(percent),
            }
        )
    return bars


def render_pdf(
    report: dict[str, Any], registry: CheckRegistry, output_path: Path
) -> None:
    """Render a lint-report-v1 document as a branded PDF.

    Args:
        report: The lint-report-v1 document (the single data source).
        registry: Canonical definitions for presentation strings.
        output_path: Where to write the PDF.

    Raises:
        PdfRenderError: When no Chrome/Chromium/Edge browser is available
            or rendering fails.
    """
    template_text = (
        resources.files(TEMPLATE_PACKAGE) / TEMPLATE_DIR / TEMPLATE_NAME
    ).read_text()
    template = jinja2.Environment(autoescape=True).from_string(template_text)
    categories, failures = _presentation_rows(report, registry)
    sections = _section_bars(report)
    section_by_category = {section["category"]: section for section in sections}
    failed_ids = {
        entry["check_id"] for entry in report["outcomes"] if entry["status"] == "fail"
    }
    html = template.render(
        report=report,
        categories=categories,
        failures=failures,
        sections=sections,
        section_by_category=section_by_category,
        first_move=_first_move(report, registry, failed_ids),
        skip_summary=_skip_summary(report),
        verdict_line=_verdict_line(report),
        core_line=_core_line(report),
        bronze_threshold=BRONZE_THRESHOLD,
        silver_threshold=SILVER_THRESHOLD,
        gold_threshold=GOLD_THRESHOLD,
        generated_display=_generated_display(report["generated_at"]),
        logo_base64=_logo_base64(),
    )
    from .chrome_pdf import ChromeNotFoundError, render_html_to_pdf

    try:
        render_html_to_pdf(html, output_path)
    except ChromeNotFoundError as exc:
        raise PdfRenderError(f"{PDF_UNAVAILABLE_HINT} (cause: {exc})")
