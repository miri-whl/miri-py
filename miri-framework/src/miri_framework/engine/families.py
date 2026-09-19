"""Access to every vendored check family, by target.

The standard defines four independent families — `python-wheel`, `cli`,
`surface`, `consumer` — each on its own 100-point scale. miri-py
*implements* a scorer for `python-wheel` only; the other three are
families miri-py is the SUBJECT of (our CLI, our context server, our
consumer). They are vendored so conformance tests can cite a check by id
and assert against its real level and weight instead of restating the
standard in prose that silently goes stale.

The mirror is written only by ``scripts/sync_checks.py``; every family
verifies its own content hash on load, so a hand-edit fails loudly here
rather than quietly changing what we claim to satisfy.
"""

from __future__ import annotations

import json
from enum import StrEnum
from functools import cache
from typing import Final

import yaml
from pydantic import BaseModel, ConfigDict, Field

from ..config import current
from ..constants import PROVENANCE_FILENAME
from .models import CheckDefinition, CheckProvenance
from .registry import CheckRegistryError, _mirror_content_hash

REQUIREMENT_LEVEL_MUST: Final[str] = "MUST"
FAMILY_TOTAL_WEIGHT: Final[int] = 100


class CheckTarget(StrEnum):
    """The four targets the standard scores, and their mirror locations.

    ``python-wheel`` lives at the historical mirror root; the others live
    in ``data/<target>/``.
    """

    PYTHON_WHEEL = "python-wheel"
    CLI = "cli"
    SURFACE = "surface"
    CONSUMER = "consumer"

    @property
    def subdir(self) -> str:
        """The family's subdirectory under ``data/``.

        Returns:
            Empty string for python-wheel (the historical root), else the
            target name.
        """
        return "" if self is CheckTarget.PYTHON_WHEEL else self.value


class CheckFamily(BaseModel):
    """One vendored family: its definitions and its provenance."""

    model_config = ConfigDict(frozen=True)

    target: CheckTarget = Field(default=CheckTarget.PYTHON_WHEEL)
    # `default_factory=CheckProvenance` could only ever raise:
    # `CheckProvenance` declares seven required fields, so calling it
    # with no arguments is a `ValidationError`. The one construction
    # site always passes a provenance, so the default was never
    # reached — it was a trap, not a default.
    provenance: CheckProvenance
    checks: dict[str, CheckDefinition] = Field(default_factory=dict)

    def get(self, check_id: str) -> CheckDefinition:
        """Look up one definition by id.

        Args:
            check_id: A committee check id belonging to this family.

        Returns:
            The standard's definition.

        Raises:
            KeyError: When the family has no such check — which is the
                point: a conformance test naming a stale id fails.
        """
        return self.checks[check_id]

    def ids(self) -> tuple[str, ...]:
        """Every active check id, sorted.

        Returns:
            The family's check ids.
        """
        return tuple(sorted(self.checks))

    def must_ids(self) -> tuple[str, ...]:
        """Every MUST-level check id, sorted.

        A single MUST failure caps any family's score below Silver, so
        these are the ids conformance work must clear first.

        Returns:
            The MUST-level check ids.
        """
        return tuple(
            sorted(
                check_id
                for check_id, definition in self.checks.items()
                if definition.level.value == REQUIREMENT_LEVEL_MUST
            )
        )

    def total_weight(self) -> int:
        """Sum of the family's active weights.

        Returns:
            The total, which the standard fixes at 100 per family.
        """
        # `withdrawn` arrived with 0.6.0: an id stays forever, its
        # weight leaves. Summing everything counted MIRI-PY-016 twice
        # over — once as history, once as weight.
        return sum(
            definition.weight
            for definition in self.checks.values()
            if definition.is_active
        )


@cache
def load_family(target: CheckTarget) -> CheckFamily:
    """Load one vendored check family, verifying its integrity.

    Args:
        target: Which family to load.

    Returns:
        The family, cached after first load.

    Raises:
        CheckRegistryError: When the mirror does not match its recorded
            content hash, or its weights do not sum to 100.
    """
    data_dir = current().definitions_dir
    if target.subdir:
        data_dir = data_dir / target.subdir

    checks: dict[str, CheckDefinition] = {}
    for entry in sorted(data_dir.iterdir(), key=lambda item: item.name):
        if not entry.name.endswith(".yaml"):
            continue
        definition = CheckDefinition.model_validate(yaml.safe_load(entry.read_text()))
        checks[definition.id] = definition

    provenance = CheckProvenance.model_validate(
        json.loads((data_dir / PROVENANCE_FILENAME).read_text())
    )
    actual_hash = _mirror_content_hash(data_dir)
    if actual_hash != provenance.content_sha256:
        raise CheckRegistryError(
            f"vendored {target.value} mirror does not match its provenance "
            f"record (content sha256 {actual_hash[:12]}… != recorded "
            f"{provenance.content_sha256[:12]}…); the mirror is written only "
            "by scripts/sync_checks.py — re-run the sync instead of editing "
            "data/ by hand"
        )

    family = CheckFamily(target=target, provenance=provenance, checks=checks)
    if family.total_weight() != FAMILY_TOTAL_WEIGHT:
        raise CheckRegistryError(
            f"{target.value}: active weights sum to {family.total_weight()}, "
            f"expected {FAMILY_TOTAL_WEIGHT}"
        )
    return family


def checks_for(target: CheckTarget) -> CheckFamily:
    """The vendored family for one target.

    Args:
        target: Which family to load.

    Returns:
        The family (cached).
    """
    return load_family(target)
