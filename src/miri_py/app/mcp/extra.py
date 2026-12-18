"""Whether the `mcp` extra is installed, and how to add it.

The MCP SDK is an optional extra: the core install does not grow for a
server most users never start, and `miri serve` without it says how to
add it rather than failing on an import.
"""

from __future__ import annotations

from importlib.util import find_spec
from typing import Final

from ..._version import package_version
from ...features.meta import SOURCE_REPOSITORY

# The SDK's import name, which is also the extra's name.
SDK_MODULE: Final[str] = "mcp"
# The range the extra pins, repeated so the hint installs what the extra would.
SDK_REQUIREMENT: Final[str] = "mcp>=2.3,<3"
# A development checkout installs the extra through Poetry.
CHECKOUT_INSTALL: Final[str] = "poetry install --extras mcp"
INSTALL_HINT_TEMPLATE: Final[str] = (
    "miri serve needs the MCP SDK, which is an optional extra. Install miri "
    'with it: uv tool install --python 3.13 --with "{requirement}" '
    '"git+{repository}@v{version}" (in a checkout: {checkout})'
)


def install_hint() -> str:
    """How to install this version of miri with the SDK.

    Named by this release's tag, as `check-update` names one, and never by
    the bare distribution name, which no index serves.

    Returns:
        The line `miri serve` prints when the SDK is missing.
    """
    return INSTALL_HINT_TEMPLATE.format(
        requirement=SDK_REQUIREMENT,
        repository=SOURCE_REPOSITORY,
        version=package_version(),
        checkout=CHECKOUT_INSTALL,
    )


def available() -> bool:
    """Whether the MCP SDK can be imported, without importing it.

    Returns:
        True when the `mcp` extra is installed.
    """
    return find_spec(SDK_MODULE) is not None
