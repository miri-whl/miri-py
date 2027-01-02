"""Build miri-py's website: the pages of `docs/`, in the Miri Standard site's style.

`website/site.yaml` lists what is published, in menu order. Each listed page of
`docs/` is rendered from its Markdown, the commands, the MCP tools and the
changelog are drawn from the code's own records, and the Jinja templates in
`website/templates/` lay every page out. Then every page is read back, and a
link or an anchor that leads nowhere fails the build.

    make website         build into build/website/ and serve it
    make website-build   build only

Python builds typed records and the templates write the HTML. The one HTML that
crosses from Python is markdown-it's rendering of the repository's own Markdown.
"""

from .build import build
from .config import SiteError, load_config

__all__ = ["SiteError", "build", "load_config"]
