"""Our policy about the committee's checks, loaded from data — loudly.

The committee owns each check's definition (``checks/data/``, vendored
at a pinned SHA). *This* package owns what miri-py decides about those
checks — which check reads the artifact another creates, which subset
forms the ``core`` conformance profile, which checks carry a normative
offline fallback. Until phase 0.6 Stage A those decisions were dict and
frozenset literals in ``pdf_report.py``, ``constants.py`` and
``runner.py``: policy about the standard, spelled as Python, invisible
to any other implementation and guarded only by hand-enumerated tests.

The loading rule is the whole safety story, learned twice over. The
archived rule engine's profile lookup raised, was swallowed, and left
13 of 16 rules silently unreachable for releases; the archived
categoriser's ``codes=["SEC-002", "SEC-005"]`` matched nothing for as
long as it existed. So a policy file that names an unknown or inactive
check, a check that is its own prerequisite, or a prerequisite cycle
**refuses to load**, naming the file and the ids. Nothing here degrades
quietly.

No id is spelled in this module — the ids live in the YAML beside it,
which is the sanctioned home the check-id audit exempts by design.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Final

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ..artifact import ArtifactContext
from ..config import current
from .registry import CheckRegistry, get_registry

#: The files this package loads, and the keys each declares.
FILE_RELATIONS: Final[str] = "relations.yaml"
FILE_PROFILES: Final[str] = "profiles.yaml"
FILE_CAPABILITIES: Final[str] = "capabilities.yaml"

KEY_PREREQUISITES: Final[str] = "prerequisites"
KEY_METADATA_ARTIFACT_CHECKS: Final[str] = "metadata_artifact_checks"
KEY_VACUOUS_PASS_NOTES: Final[str] = "vacuous_pass_notes"
KEY_CONDITIONAL_DOCUMENTS: Final[str] = "conditional_documents"
KEY_VACUOUS_ARTIFACT: Final[str] = "artifact"
KEY_VACUOUS_NOTE: Final[str] = "note"
KEY_CORE_PROFILE: Final[str] = "core"
KEY_OFFLINE_FALLBACKS: Final[str] = "offline_fallbacks"
KEY_DECLARED_EXCLUSIONS: Final[str] = "declared_exclusions"


class CheckPolicyError(Exception):
    """A policy file failed validation; the run must not continue."""


class VacuousPassNote(BaseModel):
    """Why a bare "pass" on this check can mislead, and over what.

    Attributes:
        artifact: The substance-inventory row whose ABSENCE makes the
            pass vacuous.
        note: The Detail text that says so.
    """

    model_config = ConfigDict(frozen=True)

    artifact: str = ""
    note: str = ""


class DeclaredExclusion(BaseModel):
    """Checks a declaration in the artifact takes out of scope.

    Standard 0.10.0 made five MIRI-PY checks apply to a library only, and
    a wheel says it is not one by declaring `artifact_kind: "tool"` in
    `lifecycle.json`. The kind is read from the declaration and never
    inferred. Being data, the condition is settled before any capability,
    as the precedence rule asks, for a declarative rule as much as a
    native one.

    Attributes:
        document: The metadata document holding the declaration.
        field: The top-level field read.
        equals: The value that excludes.
        reason: What a reader is told, the standard's "the exclusion and
            its reason".
        checks: The checks it excludes.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    document: str
    field: str
    equals: str
    reason: str
    checks: frozenset[str]

    def applies(self, context: ArtifactContext) -> bool:
        """Whether the artifact makes this declaration.

        Args:
            context: The artifact.

        Returns:
            True only when the document parses and the field holds the
            value. An absent or unreadable document declares nothing, so
            the checks stay in scope and judge it themselves.
        """
        document, _problem = context.document(self.document)
        return document is not None and document.get(self.field) == self.equals


class CheckPolicy(BaseModel):
    """What miri-py decides about the committee's checks.

    Attributes:
        prerequisites: Failed-check cascade edges — child id to the
            parent whose artifact it reads. Presentation uses this to
            trace failures to root causes.
        metadata_artifact_checks: Checks whose failure means the
            metadata artifacts are missing; the report shows the one
            regenerate command when any is a failure root.
        core_profile: The check ids making up the ``core`` conformance
            profile. Core-conforming = every MUST in this set passes.
        declared_exclusions: Checks an artifact's own declaration takes
            out of scope, settled before any capability.
        offline_fallbacks: Checks with a normative offline fallback —
            the runner hands them to their implementation even when a
            declared capability is missing, because the standard says
            what such a run must do.
        vacuous_pass_notes: Checks that legitimately pass when their
            subject artifact is absent (they fire only on a shipped
            file that is wrong); the report annotates such passes so
            "pass" is never read as "present and valid".
        conditional_documents: Check id to the artifact whose
            obligation it governs. When such a check reports its
            condition unmet, the substance row must not demand the
            document anyway.
    """

    model_config = ConfigDict(frozen=True)

    prerequisites: dict[str, str] = Field(default_factory=dict)
    metadata_artifact_checks: frozenset[str] = Field(default_factory=frozenset)
    core_profile: frozenset[str] = Field(default_factory=frozenset)
    offline_fallbacks: frozenset[str] = Field(default_factory=frozenset)
    vacuous_pass_notes: dict[str, VacuousPassNote] = Field(default_factory=dict)
    conditional_documents: dict[str, str] = Field(default_factory=dict)
    declared_exclusions: tuple[DeclaredExclusion, ...] = Field(default=())

    def exclusion_for(self, check_id: str, context: ArtifactContext) -> str:
        """Why the artifact's own declarations take a check out of scope.

        Args:
            check_id: The check about to run.
            context: The artifact.

        Returns:
            The reason, or an empty string when nothing excludes it.
        """
        for exclusion in self.declared_exclusions:
            if check_id in exclusion.checks and exclusion.applies(context):
                return exclusion.reason
        return ""

    def cascade_root(self, check_id: str, failed_ids: frozenset[str]) -> str:
        """The furthest failed prerequisite a failed check traces to.

        Args:
            check_id: The failed check to trace.
            failed_ids: Every failed check id in the run.

        Returns:
            The root cause — ``check_id`` itself when no failed
            prerequisite precedes it.
        """
        current = check_id
        while self.prerequisites.get(current) in failed_ids:
            current = self.prerequisites[current]
        return current


def _read(directory: Path, filename: str, expected_keys: frozenset[str]) -> dict:
    """One policy file's mapping, with its shape checked.

    Args:
        directory: The policy directory.
        filename: The file to read.
        expected_keys: Exactly the top-level keys the file may declare.

    Returns:
        The parsed mapping.

    Raises:
        CheckPolicyError: When the file is missing, is not a mapping,
            or declares a key this loader does not know — an unknown
            key is a decision nothing would ever read.
    """
    path = directory / filename
    if not path.is_file():
        raise CheckPolicyError(f"{path} is missing; policy cannot load")
    document = yaml.safe_load(path.read_text())
    if not isinstance(document, dict):
        raise CheckPolicyError(
            f"{path} must be a mapping, not {type(document).__name__}"
        )
    unknown = sorted(set(document) - expected_keys)
    if unknown:
        raise CheckPolicyError(
            f"{path} declares {unknown}, which this loader does not read - "
            "a policy key nothing reads is a decision that silently does "
            "not apply"
        )
    return document


def _require_active(ids: frozenset[str], registry: CheckRegistry, source: str) -> None:
    """Refuse ids the registry does not define as active.

    Args:
        ids: The ids a policy file names.
        registry: The vendored registry.
        source: Which file and key named them, for the error.

    Raises:
        CheckPolicyError: On the first unknown or inactive id.
    """
    active = frozenset(definition.id for definition in registry.active())
    unresolved = sorted(ids - active)
    if unresolved:
        raise CheckPolicyError(
            f"{source} names {unresolved}, which the vendored registry does "
            "not define as active - the membership test would never match, "
            "and the policy would silently not apply"
        )


def load_policy(registry: CheckRegistry, directory: Path | None = None) -> CheckPolicy:
    """Load and validate the policy directory.

    Args:
        registry: The registry every id must resolve against.
        directory: Where to read from; the installed package's own
            policy directory when None. Tests point this at fixtures.

    Returns:
        The validated policy.

    Raises:
        CheckPolicyError: On any unknown id, a check listed as its own
            prerequisite, or a prerequisite cycle.
    """
    if directory is None:
        directory = current().policy_dir

    relations = _read(
        directory,
        FILE_RELATIONS,
        frozenset(
            {
                KEY_PREREQUISITES,
                KEY_METADATA_ARTIFACT_CHECKS,
                KEY_VACUOUS_PASS_NOTES,
                KEY_CONDITIONAL_DOCUMENTS,
            }
        ),
    )
    profiles = _read(directory, FILE_PROFILES, frozenset({KEY_CORE_PROFILE}))
    capabilities = _read(
        directory,
        FILE_CAPABILITIES,
        frozenset({KEY_OFFLINE_FALLBACKS, KEY_DECLARED_EXCLUSIONS}),
    )
    try:
        declared_exclusions = tuple(
            DeclaredExclusion.model_validate(entry)
            for entry in capabilities.get(KEY_DECLARED_EXCLUSIONS) or []
        )
    except ValidationError as error:
        raise CheckPolicyError(
            f"{FILE_CAPABILITIES}:{KEY_DECLARED_EXCLUSIONS}: {error}"
        ) from error

    prerequisites: dict[str, str] = relations.get(KEY_PREREQUISITES) or {}
    policy = CheckPolicy(
        prerequisites=prerequisites,
        metadata_artifact_checks=frozenset(
            relations.get(KEY_METADATA_ARTIFACT_CHECKS) or []
        ),
        core_profile=frozenset(profiles.get(KEY_CORE_PROFILE) or []),
        offline_fallbacks=frozenset(capabilities.get(KEY_OFFLINE_FALLBACKS) or []),
        declared_exclusions=declared_exclusions,
        conditional_documents={
            check_id: str((entry or {}).get(KEY_VACUOUS_ARTIFACT, ""))
            for check_id, entry in (
                relations.get(KEY_CONDITIONAL_DOCUMENTS) or {}
            ).items()
        },
        vacuous_pass_notes={
            check_id: VacuousPassNote.model_validate(entry)
            for check_id, entry in (relations.get(KEY_VACUOUS_PASS_NOTES) or {}).items()
        },
    )

    _require_active(
        frozenset(policy.prerequisites) | frozenset(policy.prerequisites.values()),
        registry,
        f"{FILE_RELATIONS}:{KEY_PREREQUISITES}",
    )
    _require_active(
        policy.metadata_artifact_checks,
        registry,
        f"{FILE_RELATIONS}:{KEY_METADATA_ARTIFACT_CHECKS}",
    )
    _require_active(
        policy.core_profile, registry, f"{FILE_PROFILES}:{KEY_CORE_PROFILE}"
    )
    _require_active(
        frozenset(policy.conditional_documents),
        registry,
        f"{FILE_RELATIONS}:{KEY_CONDITIONAL_DOCUMENTS}",
    )
    _require_active(
        frozenset(policy.vacuous_pass_notes),
        registry,
        f"{FILE_RELATIONS}:{KEY_VACUOUS_PASS_NOTES}",
    )
    _require_active(
        policy.offline_fallbacks,
        registry,
        f"{FILE_CAPABILITIES}:{KEY_OFFLINE_FALLBACKS}",
    )
    for exclusion in policy.declared_exclusions:
        _require_active(
            exclusion.checks,
            registry,
            f"{FILE_CAPABILITIES}:{KEY_DECLARED_EXCLUSIONS}",
        )

    for check_id, parent in policy.prerequisites.items():
        if check_id == parent:
            raise CheckPolicyError(
                f"{FILE_RELATIONS}: {check_id} lists itself as its own " "prerequisite"
            )
    for check_id in policy.prerequisites:
        seen: list[str] = []
        node: str | None = check_id
        while node in policy.prerequisites:
            if node in seen:
                raise CheckPolicyError(
                    f"{FILE_RELATIONS}: prerequisite cycle reached from "
                    f"{check_id}: {' -> '.join([*seen, node])}"
                )
            seen.append(node)
            node = policy.prerequisites[node]

    return policy


@lru_cache(maxsize=1)
def get_policy() -> CheckPolicy:
    """The validated policy for the vendored registry, loaded once.

    Returns:
        The policy.
    """
    return load_policy(get_registry())
