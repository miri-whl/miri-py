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

from collections.abc import Mapping
from functools import lru_cache
from pathlib import Path
from typing import Final, TypeVar

import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    TypeAdapter,
    ValidationError,
)

from ..artifact import ArtifactContext
from ..config import current, is_configured
from ..foreign import Foreign, as_object
from ..json_types import JsonObject
from .registry import CheckRegistry, get_registry

#: The files this package loads, and the keys each declares.
FILE_RELATIONS: Final[str] = "relations.yaml"
FILE_PROFILES: Final[str] = "profiles.yaml"
FILE_CAPABILITIES: Final[str] = "capabilities.yaml"

KEY_PREREQUISITES: Final[str] = "prerequisites"
KEY_METADATA_ARTIFACT_CHECKS: Final[str] = "metadata_artifact_checks"
KEY_VACUOUS_PASS_NOTES: Final[str] = "vacuous_pass_notes"
KEY_CONDITIONAL_DOCUMENTS: Final[str] = "conditional_documents"
KEY_CORE_PROFILE: Final[str] = "core"
KEY_GOLD_REQUIRES: Final[str] = "gold_requires"
KEY_OFFLINE_FALLBACKS: Final[str] = "offline_fallbacks"
KEY_DECLARED_EXCLUSIONS: Final[str] = "declared_exclusions"

Value = TypeVar("Value")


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
            value. A document that is absent, unreadable or not an object
            declares nothing, so the checks stay in scope and judge it
            themselves.
        """
        document, _problem = context.document(self.document)
        declared = Foreign.read(document)
        return declared is not None and declared.written(self.field) == self.equals

    def excludes(self, check_id: str, context: ArtifactContext) -> bool:
        """Whether this declaration takes one check out of scope here.

        Args:
            check_id: The check about to run.
            context: The artifact.

        Returns:
            True when the check is listed and the artifact makes the
            declaration.
        """
        return check_id in self.checks and self.applies(context)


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
        gold_requires: Checks that must pass, besides the score, for the
            Gold band. One whose condition doesn't apply asks nothing.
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
    gold_requires: frozenset[str] = Field(default_factory=frozenset)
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
            if exclusion.excludes(check_id, context):
                return exclusion.reason
        return ""

    def is_core(self, check_id: str) -> bool:
        """Whether a check belongs to the ``core`` conformance profile.

        Args:
            check_id: The check.

        Returns:
            True when the profile lists it.
        """
        return check_id in self.core_profile

    def has_offline_fallback(self, check_id: str) -> bool:
        """Whether a check runs even when a capability it needs is missing.

        Args:
            check_id: The check.

        Returns:
            True when the standard says what such a run must do.
        """
        return check_id in self.offline_fallbacks

    def judges_metadata(self, check_id: str) -> bool:
        """Whether regenerating the metadata is what clears a check.

        Args:
            check_id: The check.

        Returns:
            True when its failure means the metadata artifacts are missing.
        """
        return check_id in self.metadata_artifact_checks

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


class ConditionalDocument(BaseModel):
    """The document a conditional check governs, as the file writes it.

    Attributes:
        artifact: The document's name.
    """

    model_config = ConfigDict(frozen=True)

    artifact: str = ""


#: The shape each policy key has to have.
_IDS: Final[TypeAdapter[frozenset[str]]] = TypeAdapter(frozenset[str])
_EDGES: Final[TypeAdapter[dict[str, str]]] = TypeAdapter(dict[str, str])
_NOTES: Final[TypeAdapter[dict[str, VacuousPassNote]]] = TypeAdapter(
    dict[str, VacuousPassNote]
)
_CONDITIONS: Final[TypeAdapter[dict[str, ConditionalDocument | None]]] = TypeAdapter(
    dict[str, ConditionalDocument | None]
)
_EXCLUSIONS: Final[TypeAdapter[tuple[DeclaredExclusion, ...]]] = TypeAdapter(
    tuple[DeclaredExclusion, ...]
)


def _read(directory: Path, filename: str, expected_keys: frozenset[str]) -> JsonObject:
    """One policy file's mapping, with its shape checked.

    Args:
        directory: The policy directory.
        filename: The file to read.
        expected_keys: Exactly the top-level keys the file may declare.

    Returns:
        The parsed mapping.

    Raises:
        CheckPolicyError: When the file is missing, isn't YAML or a mapping,
            or declares a key this loader does not know — an unknown
            key is a decision nothing would ever read.
    """
    path = directory / filename
    if not path.is_file():
        raise CheckPolicyError(f"{path} is missing; policy cannot load")
    try:
        written = yaml.safe_load(path.read_text())
    except yaml.YAMLError as error:
        raise CheckPolicyError(f"{path} is not valid YAML: {error}") from error
    document = as_object(written)
    if document is None:
        raise CheckPolicyError(
            f"{path} must be a mapping, not {type(written).__name__}"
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


def _valid(shape: TypeAdapter[Value], value: JsonValue, source: str) -> Value:
    """A value from a policy file, read as the type it has to have.

    Args:
        shape: The type.
        value: The value as the file gives it.
        source: Which file and key it came from, for the error.

    Returns:
        The value as that type.

    Raises:
        CheckPolicyError: When it has another shape.
    """
    try:
        return shape.validate_python(value)
    except ValidationError as error:
        raise CheckPolicyError(f"{source}: {error}") from error


def _read_policy(directory: Path) -> CheckPolicy:
    """The three policy files as one model, before any id is resolved.

    Args:
        directory: The policy directory.

    Returns:
        The policy as written.

    Raises:
        CheckPolicyError: When a file is missing or has the wrong shape.
    """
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
    profiles = _read(
        directory, FILE_PROFILES, frozenset({KEY_CORE_PROFILE, KEY_GOLD_REQUIRES})
    )
    capabilities = _read(
        directory,
        FILE_CAPABILITIES,
        frozenset({KEY_OFFLINE_FALLBACKS, KEY_DECLARED_EXCLUSIONS}),
    )
    conditional = _valid(
        _CONDITIONS,
        relations.get(KEY_CONDITIONAL_DOCUMENTS) or {},
        f"{FILE_RELATIONS}:{KEY_CONDITIONAL_DOCUMENTS}",
    )
    return CheckPolicy(
        prerequisites=_valid(
            _EDGES,
            relations.get(KEY_PREREQUISITES) or {},
            f"{FILE_RELATIONS}:{KEY_PREREQUISITES}",
        ),
        metadata_artifact_checks=_valid(
            _IDS,
            relations.get(KEY_METADATA_ARTIFACT_CHECKS) or [],
            f"{FILE_RELATIONS}:{KEY_METADATA_ARTIFACT_CHECKS}",
        ),
        core_profile=_valid(
            _IDS,
            profiles.get(KEY_CORE_PROFILE) or [],
            f"{FILE_PROFILES}:{KEY_CORE_PROFILE}",
        ),
        gold_requires=_valid(
            _IDS,
            profiles.get(KEY_GOLD_REQUIRES) or [],
            f"{FILE_PROFILES}:{KEY_GOLD_REQUIRES}",
        ),
        offline_fallbacks=_valid(
            _IDS,
            capabilities.get(KEY_OFFLINE_FALLBACKS) or [],
            f"{FILE_CAPABILITIES}:{KEY_OFFLINE_FALLBACKS}",
        ),
        declared_exclusions=_valid(
            _EXCLUSIONS,
            capabilities.get(KEY_DECLARED_EXCLUSIONS) or [],
            f"{FILE_CAPABILITIES}:{KEY_DECLARED_EXCLUSIONS}",
        ),
        conditional_documents={
            check_id: "" if condition is None else condition.artifact
            for check_id, condition in conditional.items()
        },
        vacuous_pass_notes=_valid(
            _NOTES,
            relations.get(KEY_VACUOUS_PASS_NOTES) or {},
            f"{FILE_RELATIONS}:{KEY_VACUOUS_PASS_NOTES}",
        ),
    )


def _require_known_ids(policy: CheckPolicy, registry: CheckRegistry) -> None:
    """Refuse a policy that names a check the registry doesn't have active.

    Args:
        policy: The policy as written.
        registry: The vendored registry.

    Raises:
        CheckPolicyError: On the first file and key naming an unknown id.
    """
    prerequisites = policy.prerequisites
    named: list[tuple[frozenset[str], str]] = [
        (
            frozenset(prerequisites) | frozenset(prerequisites.values()),
            f"{FILE_RELATIONS}:{KEY_PREREQUISITES}",
        ),
        (
            policy.metadata_artifact_checks,
            f"{FILE_RELATIONS}:{KEY_METADATA_ARTIFACT_CHECKS}",
        ),
        (policy.core_profile, f"{FILE_PROFILES}:{KEY_CORE_PROFILE}"),
        (policy.gold_requires, f"{FILE_PROFILES}:{KEY_GOLD_REQUIRES}"),
        (
            frozenset(policy.conditional_documents),
            f"{FILE_RELATIONS}:{KEY_CONDITIONAL_DOCUMENTS}",
        ),
        (
            frozenset(policy.vacuous_pass_notes),
            f"{FILE_RELATIONS}:{KEY_VACUOUS_PASS_NOTES}",
        ),
        (policy.offline_fallbacks, f"{FILE_CAPABILITIES}:{KEY_OFFLINE_FALLBACKS}"),
    ]
    named.extend(
        (exclusion.checks, f"{FILE_CAPABILITIES}:{KEY_DECLARED_EXCLUSIONS}")
        for exclusion in policy.declared_exclusions
    )
    for ids, source in named:
        _require_active(ids, registry, source)


def _refuse_cycles(prerequisites: Mapping[str, str]) -> None:
    """Refuse prerequisites that lead back to where they started.

    Args:
        prerequisites: Child check id to its parent's.

    Raises:
        CheckPolicyError: On a check listed as its own prerequisite, or a
            longer cycle.
    """
    for check_id, parent in prerequisites.items():
        if check_id == parent:
            raise CheckPolicyError(
                f"{FILE_RELATIONS}: {check_id} lists itself as its own prerequisite"
            )
    for check_id in prerequisites:
        seen: list[str] = []
        node = check_id
        while node in prerequisites:
            if node in seen:
                raise CheckPolicyError(
                    f"{FILE_RELATIONS}: prerequisite cycle reached from "
                    f"{check_id}: {' -> '.join([*seen, node])}"
                )
            seen.append(node)
            node = prerequisites[node]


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
    policy = _read_policy(current().policy_dir if directory is None else directory)
    _require_known_ids(policy, registry)
    _refuse_cycles(policy.prerequisites)
    return policy


@lru_cache(maxsize=1)
def get_policy() -> CheckPolicy:
    """The validated policy for the vendored registry, loaded once.

    Returns:
        The policy.
    """
    return load_policy(get_registry())


def gold_requirements() -> frozenset[str]:
    """The checks a Gold band depends on, besides the score.

    The scorer also serves a caller that brings its own registry and has no
    product, and so no policy. Nothing is required there. A product whose
    policy does not load still raises.

    Returns:
        Their ids, empty when no product is configured.
    """
    return get_policy().gold_requires if is_configured() else frozenset()
