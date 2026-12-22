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
    Distribution,
    FlagLifecycle,
    SchemaDefinitions,
    UpdateCheckPointer,
    declares_safety_fields,
)
from miri_framework.cli.describe import (
    build_describe_document as _build_describe_document,
)

from ....constants.cli import (
    PURL_TEMPLATE,
    SBOM_URL_TEMPLATE,
    SECURITY_POLICY_URL,
)
from ....constants.effects import (
    DESTRUCTIVE_COMMANDS,
    DESTRUCTIVE_FLAGS,
    MUTATING_COMMANDS,
    MUTATING_FLAGS,
)
from ....constants.files import ProjectDirectory
from ....core.deprecations import RECORD
from ....core.version_manager import VersionManager
from ..service.identity import ADVISORY_SOURCES, UPDATE_CHECK

# Machine-readable safety annotations (MIRI-CLI-040/041), feature-detected
# against the vendored cli-describe-v1 schema so an upstream change lights
# them up with no code change here. The sets live in `constants.effects`,
# where the MCP server reads them too, so both fronts say the same thing.

#: The historical private spelling, still what the tests exercise.
_declares_safety_fields = declares_safety_fields

CONFIG: Final[DescribeConfig] = DescribeConfig(
    purl_template=PURL_TEMPLATE,
    distribution=Distribution.PRIVATE,
    sbom_template=SBOM_URL_TEMPLATE,
    update_check=UPDATE_CHECK,
    advisory_sources=ADVISORY_SOURCES,
    security_policy=SECURITY_POLICY_URL,
    destructive_flags=DESTRUCTIVE_FLAGS,
    destructive_commands=DESTRUCTIVE_COMMANDS,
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
