"""Registry over the vendored MIRI Standard check definitions.

The registry is the single runtime access point for check identity, level,
weight, severity, and violation units. It loads the vendored data/ mirror
(written only by scripts/sync_checks.py) and re-verifies the checklist
invariants at load time so a corrupted or hand-edited mirror fails loudly.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator
from importlib import resources
from importlib.resources.abc import Traversable

import yaml

from .constants import (
    DATA_DIR_NAME,
    EXPECTED_ACTIVE_CHECKS,
    EXPECTED_TOTAL_WEIGHT,
    PROVENANCE_FILENAME,
    SCHEMA_FILENAME,
)
from .models import CheckDefinition, CheckProvenance


class CheckRegistryError(Exception):
    """The vendored check mirror is missing, invalid, or violates invariants."""


def _mirror_content_hash(data_dir: Traversable) -> str:
    """Recompute the provenance content hash over the vendored mirror.

    Mirrors scripts/sync_checks.py exactly: sha256 over the check schema
    text, then each definition's filename and content in sorted order.

    Args:
        data_dir: The vendored data directory (importlib resources traversable).

    Returns:
        The hex digest of the mirror content.
    """
    digest = hashlib.sha256()
    digest.update((data_dir / SCHEMA_FILENAME).read_text().encode("utf-8"))
    entries = sorted(
        (entry for entry in data_dir.iterdir() if entry.name.endswith(".yaml")),
        key=lambda item: item.name,
    )
    for entry in entries:
        digest.update(entry.name.encode("utf-8"))
        digest.update(entry.read_text().encode("utf-8"))
    return digest.hexdigest()


class CheckRegistry:
    """Immutable lookup of canonical check definitions by stable ID."""

    def __init__(self, checks: dict[str, CheckDefinition], provenance: CheckProvenance):
        """Hold verified definitions and their provenance; use load() to build."""
        self._checks = checks
        self.provenance = provenance

    @classmethod
    def load(cls) -> CheckRegistry:
        """Load the vendored mirror from package data and verify invariants.

        Returns:
            A registry over all vendored definitions.

        Raises:
            CheckRegistryError: When a file is invalid, IDs collide or
                mismatch filenames, or the checklist invariants fail.
        """
        data_dir = resources.files(__package__) / DATA_DIR_NAME
        checks: dict[str, CheckDefinition] = {}
        for entry in sorted(data_dir.iterdir(), key=lambda item: item.name):
            if not entry.name.endswith(".yaml"):
                continue
            definition = CheckDefinition.model_validate(
                yaml.safe_load(entry.read_text())
            )
            if definition.id in checks:
                raise CheckRegistryError(f"duplicate check id: {definition.id}")
            if f"{definition.id}.yaml" != entry.name:
                raise CheckRegistryError(
                    f"filename {entry.name} does not match id {definition.id}"
                )
            checks[definition.id] = definition

        provenance_text = (data_dir / PROVENANCE_FILENAME).read_text()
        provenance = CheckProvenance.model_validate(json.loads(provenance_text))

        # The mirror is written only by scripts/sync_checks.py; any local
        # edit breaks the recorded content hash and must fail loudly here
        # rather than silently linting against definitions the standard
        # never published.
        actual_hash = _mirror_content_hash(data_dir)
        if actual_hash != provenance.content_sha256:
            raise CheckRegistryError(
                "vendored check mirror does not match its provenance record "
                f"(content sha256 {actual_hash[:12]}… != recorded "
                f"{provenance.content_sha256[:12]}…); the mirror is written "
                "only by scripts/sync_checks.py — re-run the sync instead of "
                "editing data/ by hand"
            )

        registry = cls(checks, provenance)
        errors = registry.verify_invariants()
        if errors:
            raise CheckRegistryError(
                "vendored check mirror violates checklist invariants: "
                + "; ".join(errors)
            )
        return registry

    def get(self, check_id: str) -> CheckDefinition:
        """Look up a definition by stable ID.

        Args:
            check_id: A MIRI-PY check ID.

        Returns:
            The standard definition.

        Raises:
            CheckRegistryError: When the ID is not in the mirror.
        """
        try:
            return self._checks[check_id]
        except KeyError:
            raise CheckRegistryError(f"unknown check id: {check_id}") from None

    def __contains__(self, check_id: str) -> bool:
        """Whether a check ID exists in the vendored mirror."""
        return check_id in self._checks

    def __iter__(self) -> Iterator[CheckDefinition]:
        """Iterate all definitions, active and withdrawn."""
        return iter(self._checks.values())

    def __len__(self) -> int:
        """Total number of vendored definitions."""
        return len(self._checks)

    def active(self) -> list[CheckDefinition]:
        """All checks that currently contribute to conformance.

        Returns:
            Definitions with active status, in mirror order.
        """
        return [check for check in self if check.is_active]

    def total_active_weight(self) -> int:
        """Sum of active weights; the checklist requires exactly 100.

        Returns:
            The total conformance weight of all active checks.
        """
        return sum(check.weight for check in self.active())

    def verify_invariants(self) -> list[str]:
        """Re-check the checklist invariants.

        Returns:
            Human-readable error strings; empty when all invariants hold.
        """
        errors: list[str] = []
        active = self.active()
        if len(active) != EXPECTED_ACTIVE_CHECKS:
            errors.append(
                f"expected {EXPECTED_ACTIVE_CHECKS} active checks, found {len(active)}"
            )
        total = self.total_active_weight()
        if total != EXPECTED_TOTAL_WEIGHT:
            errors.append(
                f"active weights sum to {total}, expected {EXPECTED_TOTAL_WEIGHT}"
            )
        withdrawn_without_version = [
            check.id
            for check in self
            if not check.is_active and check.withdrawn_in is None
        ]
        if withdrawn_without_version:
            errors.append(
                "withdrawn checks missing withdrawn_in: "
                + ", ".join(withdrawn_without_version)
            )
        return errors


_registry: CheckRegistry | None = None


def get_registry() -> CheckRegistry:
    """Process-wide registry instance, loaded on first use.

    Returns:
        The singleton CheckRegistry for this process.
    """
    global _registry
    if _registry is None:
        _registry = CheckRegistry.load()
    return _registry
