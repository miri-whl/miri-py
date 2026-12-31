"""The policy loader refuses what would have failed silently.

Three tables of check ids — the core profile, the metadata-artifact
set, and the prerequisite graph — lived as Python literals guarded by
`test_check_id_tables.py`, which pinned them against the registry by
hand. The tables are `checks/policy/*.yaml` now and the pinning moved
into the loader itself, so it holds at runtime for every consumer, not
only under pytest. What this file verifies is the loader's refusals:
each is planted into a fixture copy and must raise `CheckPolicyError`
naming the problem, because the archived engine's version of this —
a lookup error swallowed into a fallback — left 13 of 16 rules
unreachable for releases and nothing said a word.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml
from pydantic import JsonValue

from miri_framework.engine import CheckRegistry, get_registry
from miri_framework.engine.policy import (
    FILE_CAPABILITIES,
    FILE_PROFILES,
    FILE_RELATIONS,
    KEY_CONDITIONAL_DOCUMENTS,
    KEY_CORE_PROFILE,
    KEY_DECLARED_EXCLUSIONS,
    KEY_GOLD_REQUIRES,
    KEY_METADATA_ARTIFACT_CHECKS,
    KEY_OFFLINE_FALLBACKS,
    KEY_PREREQUISITES,
    KEY_VACUOUS_PASS_NOTES,
    CheckPolicyError,
    get_policy,
    load_policy,
)

pytestmark = pytest.mark.unit

from miri_framework.config import current

POLICY_DIR = current().policy_dir


@pytest.fixture(scope="module")
def registry() -> CheckRegistry:
    """The vendored registry."""
    return get_registry()


@pytest.fixture
def policy_copy(tmp_path: Path) -> Path:
    """A mutable copy of the shipped policy, for planting defects."""
    for filename in (FILE_RELATIONS, FILE_PROFILES, FILE_CAPABILITIES):
        shutil.copy(POLICY_DIR / filename, tmp_path / filename)
    return tmp_path


def _rewrite(directory: Path, filename: str, mutate) -> None:
    """Apply a mutation to one policy file's parsed mapping."""
    path = directory / filename
    document = yaml.safe_load(path.read_text())
    mutate(document)
    path.write_text(yaml.safe_dump(document))


class TestTheShippedPolicyLoads:
    """The wheel's own policy passes every refusal it ships with."""

    def test_loads_and_is_not_vacuous(self, registry: CheckRegistry) -> None:
        """Empty tables would make every membership test quietly false."""
        policy = load_policy(registry)
        assert policy.prerequisites
        assert policy.metadata_artifact_checks
        assert policy.core_profile
        assert policy.offline_fallbacks

    def test_get_policy_is_the_same_answer(self) -> None:
        """The cached accessor serves the validated policy."""
        assert get_policy() == load_policy(get_registry())

    def test_a_real_chain_walks_to_its_root(self, registry: CheckRegistry) -> None:
        """019 -> 018 -> 006 is a real chain in the shipped data.

        With all three failed, the child traces past its parent to the
        grandparent — the walk terminates at the root, not one level up.
        """
        policy = load_policy(registry)
        child = next(
            check_id
            for check_id, parent in policy.prerequisites.items()
            if parent in policy.prerequisites
        )
        parent = policy.prerequisites[child]
        grandparent = policy.prerequisites[parent]
        failed = frozenset({child, parent, grandparent})
        assert policy.cascade_root(child, failed) == grandparent


class TestRefusals:
    """Each planted defect is refused by name, never absorbed."""

    def test_an_unknown_id_is_refused(
        self, registry: CheckRegistry, policy_copy: Path
    ) -> None:
        """The SEC-002 class: an id no vendored family defines."""
        planted = "MIRI-PY-999"  # id-audit: deliberate-unknown

        def mutate(document: dict) -> None:
            document[KEY_CORE_PROFILE].append(planted)

        _rewrite(policy_copy, FILE_PROFILES, mutate)
        with pytest.raises(CheckPolicyError, match=planted):
            load_policy(registry, policy_copy)

    def test_a_self_prerequisite_is_refused(
        self, registry: CheckRegistry, policy_copy: Path
    ) -> None:
        """A check cannot cascade from itself."""

        def mutate(document: dict) -> None:
            some_id = sorted(document[KEY_PREREQUISITES])[0]
            document[KEY_PREREQUISITES][some_id] = some_id

        _rewrite(policy_copy, FILE_RELATIONS, mutate)
        with pytest.raises(CheckPolicyError, match="its own"):
            load_policy(registry, policy_copy)

    def test_a_cycle_is_refused(
        self, registry: CheckRegistry, policy_copy: Path
    ) -> None:
        """Following prerequisites must reach a root, not loop."""

        def mutate(document: dict) -> None:
            graph = document[KEY_PREREQUISITES]
            child = sorted(graph)[0]
            root = graph[child]
            while root in graph:
                root = graph[root]
            graph[root] = child

        _rewrite(policy_copy, FILE_RELATIONS, mutate)
        with pytest.raises(CheckPolicyError, match="cycle"):
            load_policy(registry, policy_copy)

    def test_an_unknown_key_is_refused(
        self, registry: CheckRegistry, policy_copy: Path
    ) -> None:
        """A key nothing reads is a decision that silently does not apply."""

        def mutate(document: dict) -> None:
            document["experimental_profile"] = ["x"]

        _rewrite(policy_copy, FILE_PROFILES, mutate)
        with pytest.raises(CheckPolicyError, match="experimental_profile"):
            load_policy(registry, policy_copy)

    def test_a_missing_file_is_refused(
        self, registry: CheckRegistry, policy_copy: Path
    ) -> None:
        """Absent policy is not empty policy."""
        (policy_copy / FILE_CAPABILITIES).unlink()
        with pytest.raises(CheckPolicyError, match=FILE_CAPABILITIES):
            load_policy(registry, policy_copy)

    @pytest.mark.parametrize(
        ("filename", "key", "value"),
        [
            (FILE_RELATIONS, KEY_PREREQUISITES, {"a": None}),
            (FILE_RELATIONS, KEY_METADATA_ARTIFACT_CHECKS, [{"document": "x"}]),
            (FILE_RELATIONS, KEY_CONDITIONAL_DOCUMENTS, {"a": "x"}),
            (FILE_RELATIONS, KEY_VACUOUS_PASS_NOTES, {"a": None}),
            (FILE_PROFILES, KEY_CORE_PROFILE, 3),
            (FILE_PROFILES, KEY_GOLD_REQUIRES, 3),
            (FILE_CAPABILITIES, KEY_OFFLINE_FALLBACKS, "x"),
            (FILE_CAPABILITIES, KEY_DECLARED_EXCLUSIONS, [{"document": "x"}]),
        ],
    )
    def test_a_value_of_the_wrong_shape_is_refused(
        self,
        registry: CheckRegistry,
        policy_copy: Path,
        filename: str,
        key: str,
        value: JsonValue,
    ) -> None:
        """The error names the file and the key, whichever key it is."""
        path = policy_copy / filename
        document = yaml.safe_load(path.read_text())
        path.write_text(yaml.safe_dump({**document, key: value}))

        with pytest.raises(CheckPolicyError, match=f"{filename}:{key}"):
            load_policy(registry, policy_copy)

    def test_a_file_that_is_not_yaml_is_refused(
        self, registry: CheckRegistry, policy_copy: Path
    ) -> None:
        """A typo in the YAML is reported like any other defect."""
        (policy_copy / FILE_PROFILES).write_text("core: [")

        with pytest.raises(CheckPolicyError, match=FILE_PROFILES):
            load_policy(registry, policy_copy)
