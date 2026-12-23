"""Standard check implementations, keyed by MIRI-PY ID.

One module per checklist category; shared helpers in ``_shared``. Which check
ID maps to which implementation is declared in ``bindings.yaml`` (loaded by
:mod:`..bindings`), never hardcoded — this package only re-exports the
callables so binding paths stay stable across module reshuffles.

Severity always comes from the standard definition; implementations decide
only pass/fail/skip and count violations in the definition's violation_unit.
Checks not yet implemented are reported as skipped — weight forfeited, never
silently passed.
"""

from ._shared import CheckImpl
from .agent_metadata import (
    check_agent_metadata_present,
    check_build_time_generation,
    check_code_index_declared,
    check_json_hygiene,
    check_migration_guide,
    check_version_coherence,
)
from .deprecation import (
    check_inventory_derived,
    check_pep702_markers,
    check_removal_versions,
    check_replacements_resolve,
    check_support_status,
)
from .discovery import (
    check_embedded_docs,
    check_prompt_templates,
    check_templates_coherent,
)
from .examples import (
    check_error_handling_shown,
    check_example_index_coherent,
    check_quickstart_exists,
)
from .execution import (
    check_discovery_apis,
    check_examples_runnable,
    check_graceful_degradation,
    check_runtime_warnings,
)
from .freshness import (
    check_changelog_valid,
    check_dangling_claim,
    check_uncovered_delta,
    check_version_silence,
)
from .history import check_grace_period, check_no_silent_removals
from .identity import (
    check_advisory_sources,
    check_distribution_registry,
    check_private_source_rule,
    check_purl_coherence,
    check_sbom_presence,
    check_sbom_purls,
)
from .network import (
    check_publish_attestations,
    check_security_policy,
    check_vex_wellformed,
)
from .packaging import (
    check_core_metadata,
    check_declarative_build,
    check_version_scheme,
    check_wheel_structure,
)
from .tiered import (
    check_docs_tiered,
    check_error_handling_tiered,
    check_examples_tiered,
    check_manifest_tiered,
    check_quickstart_tiered,
)
from .update_check import check_update_check

__all__ = [
    "CheckImpl",
    "check_advisory_sources",
    "check_agent_metadata_present",
    "check_build_time_generation",
    "check_core_metadata",
    "check_declarative_build",
    "check_discovery_apis",
    "check_distribution_registry",
    "check_embedded_docs",
    "check_error_handling_shown",
    "check_grace_period",
    "check_example_index_coherent",
    "check_examples_runnable",
    "check_graceful_degradation",
    "check_inventory_derived",
    "check_json_hygiene",
    "check_migration_guide",
    "check_no_silent_removals",
    "check_pep702_markers",
    "check_private_source_rule",
    "check_prompt_templates",
    "check_publish_attestations",
    "check_purl_coherence",
    "check_quickstart_exists",
    "check_removal_versions",
    "check_replacements_resolve",
    "check_runtime_warnings",
    "check_sbom_presence",
    "check_sbom_purls",
    "check_security_policy",
    "check_support_status",
    "check_code_index_declared",
    "check_templates_coherent",
    "check_update_check",
    "check_vex_wellformed",
    "check_version_coherence",
    "check_version_scheme",
    "check_wheel_structure",
]
