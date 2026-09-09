"""Rules must run the validator they name, and discriminate.

Every shipped rule declares `validator_class`. `_execute_single_rule`
ignored that field and branched on `category` with inline heuristics
instead — and the `files`/`pyproject` branch appended an issue
*unconditionally*, without looking at the package. That was harmless only
while twelve of sixteen rules failed to load. The moment they loaded, it
produced eight guaranteed false positives on every package: run against
this repository, which has a README, a LICENSE and a pyproject.toml, it
reported each of them missing.

The first cut of the fix replaced that with eight false *negatives*: the
validators select which check to run from `rule_code` in the config, and
without it every check silently declined. And when the config was right,
`FileExistenceValidator` raised on constructing its finding, because two
of its five `ValidationIssue` sites omitted the required `rule_name` and
`category` — so those validators would have crashed on their first real
detection, which is likely why nothing ever dispatched to them.

Both failure modes look identical from a passing test suite: no issues
reported. These tests assert the only thing that separates a working
check from either — that it says something different about two packages
that differ.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from miri_py.core.models import AppConfig
from miri_py.linter.main import MIRILinter

REPO_ROOT = Path(__file__).resolve().parents[4]


@pytest.fixture()
def linter() -> MIRILinter:
    """A linter with the built-in rules loaded.

    Returns:
        The linter.
    """
    return MIRILinter(AppConfig())


@pytest.fixture()
def bare_package(tmp_path: Path) -> Path:
    """A source tree with code and none of the expected files.

    Args:
        tmp_path: pytest's temp directory.

    Returns:
        The package directory — no README, LICENSE, or pyproject.toml.
    """
    package = tmp_path / "bare"
    (package / "thing").mkdir(parents=True)
    (package / "thing" / "__init__.py").write_text("x = 1\n")
    return package


def _codes_fired(linter: MIRILinter, path: Path) -> set[str]:
    """Which rule codes report an issue against a package.

    Args:
        linter: The linter.
        path: The package to check.

    Returns:
        The set of rule codes that fired.
    """
    info = linter._detect_package_info(path)
    return {
        rule.code
        for rule in linter.rule_registry.get_enabled_rules()
        if linter._execute_single_rule(rule, info)
    }


class TestDiscrimination:
    """The property that separates a check from a constant."""

    @pytest.mark.unit
    def test_a_missing_readme_is_reported(
        self, linter: MIRILinter, bare_package: Path
    ) -> None:
        assert "FILE-001" in _codes_fired(linter, bare_package)

    @pytest.mark.unit
    def test_a_present_readme_is_not_reported(self, linter: MIRILinter) -> None:
        """This repository has a README; saying otherwise was the bug."""
        assert "FILE-001" not in _codes_fired(linter, REPO_ROOT)

    @pytest.mark.unit
    def test_the_two_packages_produce_different_answers(
        self, linter: MIRILinter, bare_package: Path
    ) -> None:
        """The single assertion that catches both failure modes.

        Always-fire and always-silent both pass a test that only looks at
        one package. Only a comparison distinguishes them.
        """
        bare = _codes_fired(linter, bare_package)
        real = _codes_fired(linter, REPO_ROOT)

        assert bare != real, (
            "every rule reported the same thing about a bare directory and "
            "a fully-populated project — the checks are not looking at the "
            "package"
        )

    @pytest.mark.unit
    def test_this_project_satisfies_every_structural_rule(
        self, linter: MIRILinter, own_agent_metadata
    ) -> None:
        """Dogfooding, with one honest exception.

        This asserted a clean sheet, which was true only while MIRI-003
        was dead — it declared no `check_type`, so its validator declined
        every check. Wired up, it reports 31 public functions whose
        docstrings carry Args and Returns but no usage example. That is
        the rule doing its job, not a false positive, so it is named here
        rather than assumed away.

        Everything else must stay silent: this project has a README, a
        LICENSE, a pyproject.toml, and a conformant sdk-manifest.
        """
        fired = _codes_fired(linter, REPO_ROOT)

        assert fired <= {
            "MIRI-003"
        }, f"a structural rule fired against this project: {sorted(fired)}"


class TestValidatorDispatch:
    """The declared validator is the one that runs."""

    @pytest.mark.unit
    def test_every_rule_names_a_validator_that_resolves(
        self, linter: MIRILinter
    ) -> None:
        """A rule naming an unreachable class falls back silently.

        The fallback logs a warning, but the rule still runs through the
        category placeholder — so this asserts the declarations are
        actually good rather than relying on the fallback.
        """
        import importlib

        for rule in linter.rule_registry.get_enabled_rules():
            declared = getattr(rule, "validator_class", "")
            assert declared, f"{rule.code} declares no validator_class"
            module_name, _, class_name = declared.rpartition(".")
            module = importlib.import_module(module_name)
            assert hasattr(
                module, class_name
            ), f"{rule.code} names {declared}, which does not exist"

    @pytest.mark.unit
    def test_the_rule_code_travels_into_the_validator(
        self, linter: MIRILinter, bare_package: Path
    ) -> None:
        """Validators select their check from `rule_code` in the config.

        `FileExistenceValidator._should_check_readme` reads it directly.
        Omitting it makes every check decline, which is indistinguishable
        from a clean package.
        """
        rule = next(
            r for r in linter.rule_registry.get_enabled_rules() if r.code == "FILE-001"
        )
        info = linter._detect_package_info(bare_package)
        issues = linter._execute_single_rule(rule, info)

        assert issues, "FILE-001 declined to run — its rule_code did not arrive"
        assert issues[0].rule_code == "FILE-001"

    @pytest.mark.unit
    def test_a_finding_is_well_formed_enough_to_construct(
        self, linter: MIRILinter, bare_package: Path
    ) -> None:
        """Two of five construction sites omitted required fields.

        A validator that raises while building its own finding reports
        nothing, and a caller cannot tell that from a clean result.
        """
        rule = next(
            r for r in linter.rule_registry.get_enabled_rules() if r.code == "FILE-001"
        )
        issue = linter._execute_single_rule(
            rule, linter._detect_package_info(bare_package)
        )[0]

        assert issue.rule_name
        assert issue.category
        assert issue.severity
        assert issue.message


class TestCheckTypeWiring:
    """A validator runs the check its rule asks for, by name."""

    @pytest.mark.unit
    def test_every_multi_check_rule_declares_a_check_type(
        self, linter: MIRILinter
    ) -> None:
        """The validators branch on it; without it they decline silently.

        `MiriMetadataValidator` and `WheelStructureValidator` dispatch on
        `validator_config["check_type"]` and fall through to nothing when
        it is absent. Between them the four validators implement thirty
        named checks, and for a while not one rule declared which of them
        it wanted — so MIRI-001..004 and WHL-001..004 loaded, ran, and
        reported nothing about a wheel with no agent-metadata at all.

        `FileExistenceValidator` is exempt: it selects on `rule_code`.
        """
        for rule in linter.rule_registry.get_enabled_rules():
            if rule.code.startswith("FILE-"):
                continue
            assert rule.validator_config.get("check_type"), (
                f"{rule.code} declares no check_type — its validator will "
                "decline every check and report nothing"
            )

    @pytest.mark.unit
    def test_a_wheel_without_agent_metadata_is_reported(
        self, linter: MIRILinter, tmp_path: Path
    ) -> None:
        """The case the MIRI rules exist for."""
        from tests.support.wheels import build_sample_wheel

        wheel = build_sample_wheel(tmp_path)
        fired = _codes_fired(linter, wheel)

        assert "MIRI-001" in fired, "no complaint about a missing sdk-manifest"
        assert "MIRI-002" in fired, "no complaint about missing usage-patterns"


class TestManifestRequirementsComeFromTheSchema:
    """MIRI-001 checked for fields the standard does not define."""

    @pytest.mark.unit
    def test_the_required_fields_are_the_schema_s(self) -> None:
        """They were hardcoded as name/version/capabilities.

        sdk-manifest-v1 requires none of those three. The check therefore
        reported this project's own conformant manifest as missing a
        required field, and would have said the same of every conformant
        manifest anywhere.
        """
        from miri_py.linter.rules.validators.miri_metadata import (
            _manifest_required_fields,
        )

        required = _manifest_required_fields()

        assert "api_index" in required
        assert "sdk_version" in required
        assert (
            "name" not in required
        ), "back to a hardcoded field list that the schema does not define"

    @pytest.mark.unit
    def test_our_own_manifest_satisfies_them(self, own_agent_metadata) -> None:
        """Dogfooding the fix: the false positive is gone and stays gone.

        Takes `own_agent_metadata` because the manifest is a gitignored
        build artifact. Reading it directly passed on any machine where
        a build had been run and failed everywhere else.
        """
        import json

        from miri_py.linter.rules.validators.miri_metadata import (
            _manifest_required_fields,
        )

        manifest = json.loads(
            (REPO_ROOT / "src/miri_py/agent-metadata/sdk-manifest.json").read_text()
        )

        missing = [f for f in _manifest_required_fields() if f not in manifest]
        assert missing == [], f"our own manifest is missing {missing}"


class TestFindingWording:
    """Messages reach people; AST class names do not read as English."""

    @pytest.mark.unit
    def test_a_function_is_called_a_function(self) -> None:
        """`type(node).__name__.lower()` rendered "Public functiondef"."""
        import ast

        from miri_py.linter.rules.validators.api_documentation import _node_kind

        module = ast.parse("def f(): pass\nasync def g(): pass\nclass C: pass\n")
        kinds = [_node_kind(node) for node in module.body]

        assert kinds == ["function", "async function", "class"]
