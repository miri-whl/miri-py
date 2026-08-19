"""Builder for agent-metadata/lifecycle.json (lifecycle-v1).

Generates the identity / advisory-source / update-check / support declaration
required by the MIRI Standard's Lifecycle and Security Metadata specification.
Open-source defaults follow spec §4.1 (public OSV with ecosystem PyPI, the
PyPI JSON API for update checks, a ``pkg:pypi/`` purl with the PEP 503
normalized name); private-distribution values are caller-supplied per §5.

The document is validated against the vendored lifecycle-v1.json schema
before it is returned — an invalid lifecycle.json is a build failure, never
an artifact.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from importlib import resources
from typing import Any, Final, Optional

import jsonschema

MIRI_LIFECYCLE_VERSION: Final[str] = "0.1"
SCHEMA_LIFECYCLE: Final[str] = "lifecycle-v1.json"
SCHEMAS_PACKAGE: Final[str] = "miri_py.schemas"

DISTRIBUTION_OPEN_SOURCE: Final[str] = "open-source"
DISTRIBUTION_PRIVATE: Final[str] = "private"

# Open-source defaults (Lifecycle spec §4.1).
DEFAULT_REGISTRY_URL: Final[str] = "https://pypi.org/simple/"
OSV_QUERY_URL: Final[str] = "https://api.osv.dev/v1/query"
OSV_ECOSYSTEM_PYPI: Final[str] = "PyPI"
ADVISORY_TYPE_OSV: Final[str] = "osv"
UPDATE_CHECK_TYPE_PYPI_JSON: Final[str] = "pypi-json"
PYPI_JSON_URL_TEMPLATE: Final[str] = "https://pypi.org/pypi/{name}/json"

SUPPORT_STATUS_ACTIVE: Final[str] = "active"


def normalize_name(name: str) -> str:
    """PEP 503 name normalization.

    Args:
        name: A project or distribution name.

    Returns:
        The normalized form: runs of ``-_.`` collapsed to ``-``, lowercased.
    """
    return re.sub(r"[-_.]+", "-", name).lower()


class LifecycleBuildError(Exception):
    """The built lifecycle document failed schema validation."""


class LifecycleBuilder:
    """Builds schema-valid lifecycle.json documents at generation time."""

    def __init__(self) -> None:
        """Create the builder; the schema is loaded lazily on first build."""
        self._schema: dict[str, Any] | None = None

    def _load_schema(self) -> dict[str, Any]:
        """Load the vendored lifecycle schema once per builder.

        Returns:
            The parsed lifecycle-v1.json schema.
        """
        if self._schema is None:
            schema_text = (
                resources.files(SCHEMAS_PACKAGE) / SCHEMA_LIFECYCLE
            ).read_text()
            self._schema = json.loads(schema_text)
        return self._schema

    def build(
        self,
        package_name: str,
        version: str,
        distribution: str = DISTRIBUTION_OPEN_SOURCE,
        registry: str | None = None,
        source_repository: str | None = None,
        advisory_sources: list | None = None,
        update_check: dict | None = None,
        support: dict | None = None,
        vex: str | None = None,
    ) -> dict[str, Any]:
        """Build a lifecycle.json document with open-source defaults.

        Args:
            package_name: The project name (normalized for the purl).
            version: The release version the purl pins.
            distribution: "open-source" (defaults injected per spec §4.1) or
                "private" (registry and advisory_sources must be supplied).
            registry: Index URL the artifact is published to; defaults to
                PyPI for open-source distribution.
            source_repository: Source repository URL, when known.
            advisory_sources: Overriding advisory source entries; for
                open-source distribution the public OSV entry is injected
                when omitted.
            update_check: Overriding update-check declaration; defaults to
                the PyPI JSON API for open-source distribution.
            support: Overriding support block; defaults to active status.
            vex: URL of a VEX document, when one exists.

        Returns:
            A dict validating against lifecycle-v1.json.

        Raises:
            LifecycleBuildError: When required private-distribution values
                are missing or the result fails schema validation.
        """
        normalized = normalize_name(package_name)
        if distribution == DISTRIBUTION_OPEN_SOURCE:
            registry = registry or DEFAULT_REGISTRY_URL
            advisory_sources = advisory_sources or [
                {
                    "type": ADVISORY_TYPE_OSV,
                    "ecosystem": OSV_ECOSYSTEM_PYPI,
                    "url": OSV_QUERY_URL,
                    "authoritative": True,
                }
            ]
            update_check = update_check or {
                "type": UPDATE_CHECK_TYPE_PYPI_JSON,
                "url": PYPI_JSON_URL_TEMPLATE.format(name=normalized),
            }
        else:
            if not registry or not advisory_sources or not update_check:
                raise LifecycleBuildError(
                    "private distribution requires explicit registry, "
                    "advisory_sources, and update_check (Lifecycle spec §5)"
                )

        identity: dict[str, Any] = {
            "purl": f"pkg:pypi/{normalized}@{version}",
            "distribution": distribution,
            "registry": registry,
        }
        if source_repository:
            identity["source_repository"] = source_repository

        document: dict[str, Any] = {
            "$schema": "https://miri-standard.org/schemas/lifecycle-v1.json",
            "miri_lifecycle_version": MIRI_LIFECYCLE_VERSION,
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "identity": identity,
            "advisory_sources": advisory_sources,
            "update_check": update_check,
            "support": support or {"status": SUPPORT_STATUS_ACTIVE},
        }
        if vex is not None:
            document["vex"] = vex

        try:
            jsonschema.validate(document, self._load_schema())
        except jsonschema.ValidationError as exc:
            raise LifecycleBuildError(
                f"built lifecycle.json fails schema validation: {exc.message}"
            )
        return document
