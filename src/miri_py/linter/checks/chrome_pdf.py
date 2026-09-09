"""Render self-contained HTML to PDF via headless Chrome.

Chrome/Chromium is the highest-fidelity way to print the report's HTML into a
paginated PDF: it is the same engine that draws the HTML view, so modern CSS
(flex, grid) applies verbatim. miri-py shells out to a discovered browser
binary rather than taking a heavy Python dependency (WeasyPrint plus its
Pango/Cairo system libraries) — pure pip install, no brew. Pattern adapted
from the arghos report generator.

The HTML is self-contained (inline CSS, images as ``data:`` URIs), so Chrome
reads one local ``file://`` URL and needs no network.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Final

CHROME_ENV_OVERRIDE: Final[str] = "MIRI_CHROME"

# Names to probe on PATH, in preference order (all Blink; all support
# --headless --print-to-pdf).
_CANDIDATE_NAMES: Final[tuple[str, ...]] = (
    "google-chrome",
    "google-chrome-stable",
    "chromium",
    "chromium-browser",
    "chrome",
    "microsoft-edge",
)

# Well-known app-bundle locations that are not on PATH.
_MAC_APPS: Final[tuple[str, ...]] = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
)
_WIN_APPS: Final[tuple[str, ...]] = (
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
)


class ChromeNotFoundError(RuntimeError):
    """No Chrome/Chromium binary was found, or it failed to render."""


def find_chrome() -> str | None:
    """Locate a Chrome/Chromium/Edge binary.

    Honors ``MIRI_CHROME`` (an explicit binary path) first, then PATH, then
    the platform's standard app-bundle locations.

    Returns:
        An absolute path to a usable browser binary, or None when none is
        found.
    """
    override = os.environ.get(CHROME_ENV_OVERRIDE)
    if override:
        return override if Path(override).exists() else None
    for name in _CANDIDATE_NAMES:
        found = shutil.which(name)
        if found:
            return found
    apps = (
        _MAC_APPS if sys.platform == "darwin" else _WIN_APPS if os.name == "nt" else ()
    )
    for path in apps:
        if Path(path).exists():
            return path
    return None


def render_html_to_pdf(
    document: str, pdf_path: Path, chrome: str | None = None
) -> Path:
    """Render a self-contained HTML string to ``pdf_path`` via headless Chrome.

    Args:
        document: The complete HTML document (assets inlined as data URIs).
        pdf_path: The destination PDF path.
        chrome: Browser binary to use; discovered when None.

    Returns:
        The written PDF path.

    Raises:
        ChromeNotFoundError: When no browser is found, or Chrome exits
            without producing the PDF.
    """
    binary = chrome or find_chrome()
    if not binary:
        raise ChromeNotFoundError(
            "no Chrome/Chromium/Edge found — install one, or set "
            f"{CHROME_ENV_OVERRIDE} to its binary path, to generate PDF reports"
        )
    pdf_path = pdf_path.resolve()
    with tempfile.TemporaryDirectory(prefix="miri-chrome-") as staging:
        html_path = Path(staging) / "report.html"
        html_path.write_text(document, encoding="utf-8")
        # A throwaway profile keeps this off the user's real Chrome session (a
        # running Chrome otherwise makes --headless a no-op on the profile).
        base_flags = [
            "--disable-gpu",
            "--no-first-run",
            "--no-default-browser-check",
            f"--user-data-dir={staging}/profile",
            "--no-pdf-header-footer",
            "--run-all-compositor-stages-before-draw",
            "--virtual-time-budget=10000",
            f"--print-to-pdf={pdf_path}",
            html_path.as_uri(),
        ]
        last_error = ""
        # --headless=new is current; fall back to legacy --headless.
        for headless in ("--headless=new", "--headless"):
            pdf_path.unlink(missing_ok=True)
            process = subprocess.Popen(
                [binary, headless, *base_flags],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            finished = _await_pdf(process, pdf_path, timeout=120.0)
            _terminate(process)
            if finished:
                return pdf_path
            last_error = (process.stderr.read() if process.stderr else "").strip()
    raise ChromeNotFoundError(
        f"Chrome failed to render the PDF: {last_error[:400] or 'timed out'}"
    )


def _await_pdf(process: subprocess.Popen, pdf_path: Path, timeout: float) -> bool:
    """Wait until Chrome has finished writing the PDF, or give up.

    Chrome on macOS often writes the PDF and then lingers instead of exiting,
    so waiting on process exit would burn the timeout on every render. The
    output file is polled instead, treated as done once its size holds steady
    across two polls (or the process exits first).

    Args:
        process: The running Chrome process.
        pdf_path: The PDF Chrome was told to write.
        timeout: Seconds to wait before giving up.

    Returns:
        True once a non-empty, size-stable PDF exists; False on timeout or
        when Chrome exits without producing the file.
    """
    deadline = time.monotonic() + timeout
    last_size = -1
    while time.monotonic() < deadline:
        if pdf_path.exists():
            size = pdf_path.stat().st_size
            if size > 0 and size == last_size:
                return True
            last_size = size
        elif process.poll() is not None:
            return False
        time.sleep(0.2)
    return pdf_path.exists() and pdf_path.stat().st_size > 0


def _terminate(process: subprocess.Popen) -> None:
    """Stop a Chrome process that may not exit on its own.

    Args:
        process: The process to terminate; killed if it ignores SIGTERM.
    """
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
