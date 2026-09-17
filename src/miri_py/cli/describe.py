"""miri-py's `--describe` wiring — the DATA half (MIRI-CLI-015).

The document models, the click traversal, and the safety feature
detection live in `miri_framework.cli.describe`; this module states OUR
identity, OUR safety annotations, and where OUR vendored schema lives,
and keeps the historical dotted paths working.
"""

from __future__ import annotations

from typing import Final

import click

from miri_framework.cli.describe import (  # noqa: F401
    OSV_QUERY_URL,
    AdvisorySource,
    DescribeCommand,
    DescribeConfig,
    DescribeDocument,
    DescribeFlag,
    DescribeIdentity,
    FlagLifecycle,
    SchemaDefinitions,
    UpdateCheckPointer,
    declares_safety_fields,
)
from miri_framework.cli.describe import (
    build_describe_document as _build_describe_document,
)

from ..constants.files import ProjectDirectory
from ..core.version_manager import VersionManager
from .deprecations import RECORD

PURL_TEMPLATE: Final[str] = "pkg:pypi/miri-py@{version}"
PYPI_JSON_URL: Final[str] = "https://pypi.org/pypi/miri-py/json"

# Machine-readable safety annotations (MIRI-CLI-040/041): flags that run
# artifact code with the caller's privileges, flags that modify the
# project, and commands whose primary action writes files. Emitted only
# once the vendored cli-describe-v1 schema declares the fields (it is
# additionalProperties:false today) — feature-detected at build time so
# the upstream schema change lights them up with no code change here.
DESTRUCTIVE_FLAGS: Final[frozenset[str]] = frozenset({"--execute"})
MUTATING_FLAGS: Final[frozenset[str]] = frozenset({"--fix-auto"})
MUTATING_COMMANDS: Final[frozenset[str]] = frozenset(
    {"init", "generate", "build", "upgrade-metadata"}
)

#: The historical private spelling, still what the tests exercise.
_declares_safety_fields = declares_safety_fields

CONFIG: Final[DescribeConfig] = DescribeConfig(
    purl_template=PURL_TEMPLATE,
    update_check=UpdateCheckPointer(url=PYPI_JSON_URL),
    advisory_sources=(AdvisorySource(),),
    destructive_flags=DESTRUCTIVE_FLAGS,
    mutating_flags=MUTATING_FLAGS,
    mutating_commands=MUTATING_COMMANDS,
    version_provider=VersionManager.get_version,
)


def _schema_declares_safety_fields() -> bool:
    """Whether the vendored cli-describe-v1 schema declares destructive/mutating.

    Returns:
        True once the upstream schema's flag definition carries the
        safety fields; False while it is additionalProperties:false
        without them (emitting the fields then would fail our own
        validation gate).
    """
    import json
    from importlib import resources

    try:
        schema = json.loads(
            (
                resources.files("miri_py")
                / ProjectDirectory.SCHEMAS
                / "cli-describe-v1.json"
            ).read_text()
        )
    except (OSError, ValueError):
        return False
    return declares_safety_fields(schema)


def build_describe_document(group: click.Group) -> dict:
    """Build the introspection document from the live command group.

    Args:
        group: The root click group (the same object that renders
            --help).

    Returns:
        The cli-describe-v1 document as a JSON-ready dict.
    """
    return _build_describe_document(
        group,
        config=CONFIG,
        record=RECORD,
        with_safety=_schema_declares_safety_fields(),
    )
