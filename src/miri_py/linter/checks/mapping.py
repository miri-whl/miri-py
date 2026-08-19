"""Mapping of legacy internal rule codes onto standard check IDs.

The linter predates the MIRI Standard checklist and carries 134 internal rule
codes (``PEP427-NNN``, ``FILE-NNN``, ``MIRI-NNN``, …). Findings are reported by
stable ``MIRI-PY-NNN`` IDs; the legacy codes become implementation detail
behind them. Every legacy code has exactly one explicit disposition:

- ``CONFORMANCE``: corresponds to (part of) a numbered checklist check —
  findings from this rule report under that check ID.
- ``EXTENSION_CANDIDATE``: useful quality signal with no checklist analogue —
  earmarked for a future weight-0 ``MIRI-PYX-NNN`` extension check
  (health-only, per the maintainers' response §3.3).
- ``INTERNAL``: an implementation opinion (layout, packaging hygiene) that is
  neither a checklist requirement nor a proposed extension; kept for local
  diagnostics only and never reported under a standard ID.

The coverage test asserts that every code declared in
``rules/definitions/**/*.json`` appears here, so a new internal rule cannot be
added without deciding its disposition.
"""

from __future__ import annotations

from enum import Enum
from typing import Final, Optional

from pydantic import BaseModel, ConfigDict

from .registry import CheckRegistry


class LegacyDisposition(str, Enum):
    """How a legacy rule code relates to the standard checklist."""

    CONFORMANCE = "conformance"
    EXTENSION_CANDIDATE = "extension_candidate"
    INTERNAL = "internal"


class LegacyMapping(BaseModel):
    """The disposition of one legacy rule code.

    Attributes:
        legacy_code: The internal rule code (e.g. PEP427-013).
        disposition: How the code relates to the standard checklist.
        check_id: The MIRI-PY check it reports under, for conformance codes.
    """

    model_config = ConfigDict(frozen=True)

    legacy_code: str
    disposition: LegacyDisposition
    check_id: str | None = None


def _spread(prefix: str, numbers: list[int], check_id: str) -> dict[str, str]:
    """Expand ``prefix`` + zero-padded numbers into a code→check mapping.

    Args:
        prefix: Legacy code prefix (e.g. "PEP427").
        numbers: Rule numbers to expand.
        check_id: The MIRI-PY check they all report under.

    Returns:
        A mapping of full legacy codes to the check ID.
    """
    return {f"{prefix}-{number:03d}": check_id for number in numbers}


# --- CONFORMANCE: legacy code → MIRI-PY check ID -----------------------------

_CONFORMANCE: Final[dict[str, str]] = {
    # Wheel structure, dist-info, RECORD (PEP 427/491) → 001
    **_spread(
        "PEP427",
        [
            1,
            2,
            3,
            10,
            11,
            12,
            13,
            14,
            20,
            21,
            22,
            23,
            24,
            25,
            26,
            27,
            30,
            31,
            32,
            33,
            34,
            40,
            41,
            42,
            43,
            44,
            45,
            46,
            50,
            51,
            52,
            53,
            54,
            60,
            61,
            62,
            63,
            64,
        ],
        "MIRI-PY-001",
    ),
    **_spread("WHL", [1, 2, 3], "MIRI-PY-001"),
    # Core metadata validity (PEP 566/503) → 002
    **_spread("PEP566", [1, 2, 3, 4, 6, 7, 8, 10, 11], "MIRI-PY-002"),
    # Dependency declarations are part of core metadata → 002
    **_spread("PEP508", [1, 2, 3, 4, 7], "MIRI-PY-002"),
    "PEP639-001": "MIRI-PY-002",  # missing license info is a metadata gap
    # Version scheme (PEP 440) → 003
    **_spread("PEP440", [1, 2, 3, 4, 5, 6, 8], "MIRI-PY-003"),
    "PEP566-005": "MIRI-PY-003",  # METADATA version field parses canonically
    # Declarative build config (PEP 621/517/518) → 004
    **_spread("PEP517", [1, 2, 3, 4, 5, 6, 7, 8], "MIRI-PY-004"),
    **_spread("PEP518", [1, 2, 3, 4], "MIRI-PY-004"),
    **_spread("PEP621", [1, 2, 3, 4, 5, 6, 7, 8], "MIRI-PY-004"),
    "FILE-005": "MIRI-PY-004",  # pyproject.toml present
    # Agent metadata files → 007/008/009
    "MIRI-001": "MIRI-PY-007",  # sdk-manifest.json
    "MIRI-002": "MIRI-PY-008",  # usage-patterns.json
    "MIRI-004": "MIRI-PY-009",  # migration-guide.json
    "MIRI-UPGRADE-001": "MIRI-PY-009",
    # Version coherence across files → 012
    "PEP440-007": "MIRI-PY-012",
    # Embedded docs directory → 037
    "FILE-007": "MIRI-PY-037",
    "STRUCT-004": "MIRI-PY-037",
}

# --- EXTENSION_CANDIDATE: quality signals for future MIRI-PYX checks ---------

_EXTENSION_CANDIDATES: Final[frozenset] = frozenset(
    {
        # Packaging quality without a checklist analogue
        "WHL-004",  # wheel size
        "PEP440-009",  # version-increment semantics
        "PEP508-005",  # unpinned dependency
        "PEP508-006",  # over-restrictive constraint
        # License clarity (PEP 639) beyond bare presence
        "PEP639-002",
        "PEP639-003",
        "PEP639-004",
        "PEP639-005",
        "PEP639-006",
        "PEP639-007",
        # Project hygiene
        "FILE-001",
        "FILE-002",
        "FILE-003",
        "FILE-008",
        # Changelog quality
        "CHANGELOG-001",
        "CHANGELOG-002",
        "CHANGELOG-003",
        "CHANGELOG-004",
        # Security scanning (MUST route via advisory_sources when proposed
        # as PYX, per the maintainers' response §3.3)
        "SEC-001",
        "SEC-002",
        "SEC-003",
        "SEC-004",
        "SEC-005",
        "SEC-006",
        # Docstring/API-doc quality
        "MIRI-003",
        # Upgrade documentation quality beyond the migration guide
        "MIRI-UPGRADE-002",
        "MIRI-UPGRADE-003",
        "MIRI-UPGRADE-004",
        "MIRI-UPGRADE-005",
        # OpenAPI documentation quality
        "MIRI-OPENAPI-001",
        "MIRI-OPENAPI-002",
        "MIRI-OPENAPI-003",
        "MIRI-OPENAPI-004",
    }
)

# --- INTERNAL: implementation opinions, never reported under standard IDs ----

_INTERNAL: Final[frozenset] = frozenset(
    {
        "FILE-004",  # MANIFEST.in
        "FILE-006",  # __init__.py presence (covered structurally elsewhere)
        "STRUCT-001",
        "STRUCT-002",
        "STRUCT-003",
        "STRUCT-005",
        "STRUCT-006",
        "STRUCT-007",
        "STRUCT-008",
    }
)


def map_legacy(legacy_code: str) -> LegacyMapping:
    """The disposition of a legacy rule code.

    Args:
        legacy_code: An internal rule code.

    Returns:
        Its declared disposition.

    Raises:
        KeyError: When the code has no declared disposition.
    """
    if legacy_code in _CONFORMANCE:
        return LegacyMapping(
            legacy_code=legacy_code,
            disposition=LegacyDisposition.CONFORMANCE,
            check_id=_CONFORMANCE[legacy_code],
        )
    if legacy_code in _EXTENSION_CANDIDATES:
        return LegacyMapping(
            legacy_code=legacy_code,
            disposition=LegacyDisposition.EXTENSION_CANDIDATE,
        )
    if legacy_code in _INTERNAL:
        return LegacyMapping(
            legacy_code=legacy_code, disposition=LegacyDisposition.INTERNAL
        )
    raise KeyError(
        f"legacy rule code {legacy_code!r} has no declared disposition; "
        "add it to miri_py.linter.checks.mapping"
    )


def check_id_for(legacy_code: str) -> str | None:
    """The MIRI-PY check a legacy code reports under.

    Args:
        legacy_code: An internal rule code.

    Returns:
        The check ID for conformance codes; None otherwise.
    """
    return map_legacy(legacy_code).check_id


def legacy_codes_for(check_id: str) -> list[str]:
    """All legacy codes that report under the given standard check.

    Args:
        check_id: A MIRI-PY check ID.

    Returns:
        Sorted legacy codes mapped to it.
    """
    return sorted(code for code, mapped in _CONFORMANCE.items() if mapped == check_id)


def all_mapped_codes() -> set:
    """Every legacy code with a declared disposition.

    Returns:
        The union of conformance, extension-candidate, and internal codes.
    """
    return set(_CONFORMANCE) | set(_EXTENSION_CANDIDATES) | set(_INTERNAL)


def verify_mapping(registry: CheckRegistry) -> list[str]:
    """Cross-check the mapping against the vendored registry.

    Args:
        registry: The vendored definitions to verify targets against.

    Returns:
        Human-readable error strings; empty when the mapping is consistent.
    """
    errors: list[str] = []
    for code, check_id in _CONFORMANCE.items():
        if check_id not in registry:
            errors.append(f"{code} maps to unknown check {check_id}")
        elif not registry.get(check_id).is_active:
            errors.append(f"{code} maps to withdrawn check {check_id}")
    overlaps = (
        (set(_CONFORMANCE) & _EXTENSION_CANDIDATES)
        | (set(_CONFORMANCE) & _INTERNAL)
        | (_EXTENSION_CANDIDATES & _INTERNAL)
    )
    if overlaps:
        errors.append(f"codes with multiple dispositions: {sorted(overlaps)}")
    return errors
