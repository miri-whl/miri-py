"""Render a docs page to a PDF beside it, through headless Chrome.

Write-ups such as `docs/project/mcp-readiness-audit.md` ship with a PDF
copy for readers outside the docs site. This renders the Markdown to one
self-contained HTML page (images inlined as data URIs) and prints it with
the same Chrome path `miri score --format pdf` uses, so there is one PDF
engine in the repo.

Run:
    poetry run python scripts/render_doc_pdf.py docs/project/mcp-readiness-audit.md
"""

from __future__ import annotations

import argparse
import base64
import html
import mimetypes
import re
import sys
from pathlib import Path
from typing import Final

import markdown

from miri_framework.reporting.chrome_pdf import (
    ChromeNotFoundError,
    render_html_to_pdf,
)

MARKDOWN_EXTENSIONS: Final[list[str]] = ["tables", "fenced_code", "toc", "sane_lists"]
IMAGE_SOURCE: Final[re.Pattern[str]] = re.compile(r'(<img\b[^>]*\bsrc=")([^"]+)(")')
FIRST_HEADING: Final[re.Pattern[str]] = re.compile(r"^#\s+(.+)$", re.MULTILINE)
EXIT_NO_BROWSER: Final[int] = 2

STYLE: Final[str] = """
@page { size: A4; margin: 18mm 16mm; }
body { font: 10.5pt/1.5 -apple-system, "Segoe UI", Helvetica, Arial, sans-serif;
       color: #1d1d1f; }
h1 { font-size: 20pt; line-height: 1.25; margin: 0.4em 0 0.6em; }
h2 { font-size: 14pt; margin: 1.6em 0 0.5em; padding-bottom: 0.2em;
     border-bottom: 2px solid #c8102e; break-after: avoid; }
h3 { font-size: 11.5pt; margin: 1.3em 0 0.4em; break-after: avoid; }
p, li { orphans: 3; widows: 3; }
code { font: 9pt "SF Mono", Menlo, Consolas, monospace; background: #f3f3f5;
       padding: 0.05em 0.3em; border-radius: 3px; }
pre { background: #f6f6f8; border: 1px solid #e1e1e6; border-radius: 4px;
      padding: 0.7em 0.9em; overflow: hidden; break-inside: avoid; }
pre code { background: none; padding: 0; font-size: 8.3pt; line-height: 1.35; }
table { border-collapse: collapse; width: 100%; margin: 0.8em 0; font-size: 9pt;
        break-inside: auto; }
th, td { border: 1px solid #d9d9de; padding: 0.35em 0.5em; vertical-align: top;
         text-align: left; }
th { background: #f3f3f5; }
tr { break-inside: avoid; }
a { color: #c8102e; text-decoration: none; }
img { margin-bottom: 0.4em; max-width: 100%; }
p > img:only-child { display: block; margin: 0.6em auto; break-inside: avoid; }
"""


def _inlined_images(body: str, base: Path) -> str:
    """The HTML with each relative image replaced by a data URI.

    Chrome prints a staged copy of the page, so a relative path would no
    longer resolve.

    Args:
        body: The rendered HTML body.
        base: The folder the Markdown page sits in.

    Returns:
        The body, with every readable local image inlined.
    """

    def _inline(match: re.Match[str]) -> str:
        source = match.group(2)
        path = (base / source).resolve()
        if source.startswith(("data:", "http:", "https:")) or not path.is_file():
            return match.group(0)
        kind = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        encoded = base64.b64encode(path.read_bytes()).decode("ascii")
        return f"{match.group(1)}data:{kind};base64,{encoded}{match.group(3)}"

    return IMAGE_SOURCE.sub(_inline, body)


def page_html(source: Path) -> str:
    """One self-contained HTML document for a Markdown page.

    Args:
        source: The Markdown file.

    Returns:
        The HTML document, with styles and images inlined.
    """
    text = source.read_text(encoding="utf-8")
    heading = FIRST_HEADING.search(text)
    title = html.escape(heading.group(1) if heading else source.stem)
    body = markdown.markdown(text, extensions=MARKDOWN_EXTENSIONS)
    body = _inlined_images(body, source.parent)
    return (
        "<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'>"
        f"<title>{title}</title><style>{STYLE}</style></head>"
        f"<body>{body}</body></html>"
    )


def main() -> int:
    """Render each named page to a PDF beside it.

    Returns:
        0 on success, 2 when no Chrome-family browser is installed.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("pages", nargs="+", type=Path, help="Markdown files")
    arguments = parser.parse_args()
    for source in arguments.pages:
        target = source.with_suffix(".pdf")
        try:
            render_html_to_pdf(page_html(source), target)
        except ChromeNotFoundError as error:
            print(f"render_doc_pdf: {error}", file=sys.stderr)
            return EXIT_NO_BROWSER
        print(f"wrote {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
