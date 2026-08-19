"""Branded PDF rendering of a lint-report-v1 document.

The JSON report is the single data source — this module is a pure renderer
over it (plus committee presentation strings: check names, categories, and
suggested fixes looked up by check ID). It can never show different numbers
than the JSON.

PDF generation prints the HTML through headless Chrome (see
:mod:`.chrome_pdf`) — no Python rendering library, no system libraries; any
installed Chrome/Chromium/Edge works, and its absence degrades to a clear
message, never a crash.
"""

from __future__ import annotations

import base64
from importlib import resources
from pathlib import Path
from typing import Any, Final

import jinja2

from .registry import CheckRegistry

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


class PdfRenderError(Exception):
    """PDF rendering is unavailable or failed."""


def _logo_base64() -> str:
    """The packaged MIRI logo as base64 for data-URI embedding.

    Returns:
        Base64-encoded PNG bytes of the bundled logo.
    """
    logo_bytes = (
        resources.files(ASSETS_PACKAGE) / ASSETS_DIR / LOGO_FILENAME
    ).read_bytes()
    return base64.b64encode(logo_bytes).decode("ascii")


def _outcome_detail(entry: dict[str, Any]) -> str:
    """One-line detail for a report outcome entry.

    Args:
        entry: An outcome object from the report's outcomes array.

    Returns:
        The first violation message (with a +N suffix), the human-readable
        skip reason, or an empty string for clean passes.
    """
    violations = entry.get("violations", [])
    if entry["status"] == "failed" and violations:
        detail = violations[0]["message"]
        if len(violations) > 1:
            detail += f" (+{len(violations) - 1} more)"
        return detail
    if entry["status"] == "skipped":
        return entry.get("skip_reason", "").replace("_", " ")
    return ""


def _presentation_rows(
    report: dict[str, Any], registry: CheckRegistry
) -> tuple[list, list]:
    """Shape the report's outcomes for the template.

    Args:
        report: The lint-report-v1 document.
        registry: Committee definitions for names, categories, and fixes.

    Returns:
        (categories, failures): category-grouped row lists in checklist
        order, and failed checks with their violations and suggested fixes.
    """
    by_id = {entry["check_id"]: entry for entry in report["outcomes"]}
    categories: list = []
    failures: list = []
    for definition in registry.active():
        entry = by_id.get(definition.id)
        if entry is None:
            continue
        row = {
            "check_id": definition.id,
            "name": definition.name,
            "level": definition.level.value[0],
            "weight": definition.weight,
            "status": entry["status"],
            "detail": _outcome_detail(entry),
        }
        if not categories or categories[-1][0] != definition.category:
            categories.append((definition.category, []))
        categories[-1][1].append(row)
        if entry["status"] == "failed":
            failures.append(
                {
                    "check_id": definition.id,
                    "name": definition.name,
                    "violations": entry.get("violations", []),
                    "suggested_fix": definition.suggested_fix,
                }
            )
    return categories, failures


def render_pdf(
    report: dict[str, Any], registry: CheckRegistry, output_path: Path
) -> None:
    """Render a lint-report-v1 document as a branded PDF.

    Args:
        report: The lint-report-v1 document (the single data source).
        registry: Committee definitions for presentation strings.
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
    html = template.render(
        report=report,
        categories=categories,
        failures=failures,
        logo_base64=_logo_base64(),
    )
    from .chrome_pdf import ChromeNotFoundError, render_html_to_pdf

    try:
        render_html_to_pdf(html, output_path)
    except ChromeNotFoundError as exc:
        raise PdfRenderError(f"{PDF_UNAVAILABLE_HINT} (cause: {exc})")
