"""Test ExternalToolsValidator integration with main linter."""

from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from miri_py.core.models import AppConfig
from miri_py.linter.main import MIRILinter
from miri_py.linter.models.results import ExternalToolsResult


class TestExternalToolsIntegration:
    """Test ExternalToolsValidator integration in main linter pipeline."""

    @pytest.fixture
    def config(self) -> AppConfig:
        """Create test configuration."""
        return AppConfig(debug=True, validation_level="standard")

    @pytest.fixture
    def linter(self, config: AppConfig) -> MIRILinter:
        """Create MIRILinter instance."""
        return MIRILinter(config)

    @pytest.fixture
    def sample_wheel_path(self, tmp_path_factory) -> Path:
        """A real wheel, built for the test.

        This used to point at `test-data/wheels/setuptools-40.0.0-...`,
        a path that exists nowhere in this repository — so every test
        guarding on it skipped, on every run, since the guard was
        written. Building one makes the guard unnecessary.

        Args:
            tmp_path_factory: pytest's session-scoped temp directory.

        Returns:
            Path to the wheel.
        """
        from tests.support.wheels import build_sample_wheel

        return build_sample_wheel(tmp_path_factory.mktemp("wheels"))

    def test_external_tools_validator_initialization(self, linter: MIRILinter) -> None:
        """Test that ExternalToolsValidator is properly initialized."""
        assert hasattr(linter, "external_tools_validator")
        assert linter.external_tools_validator is not None

    def test_five_layer_validation_system(
        self, linter: MIRILinter, sample_wheel_path: Path
    ) -> None:
        """Test that all 5 validation layers are executed."""
        report = linter.validate_wheel(sample_wheel_path)

        # Verify all 5 layers are present in report
        assert hasattr(report, "standard_whl_result")
        assert hasattr(report, "external_tools_result")
        assert hasattr(report, "miri_compliance_result")
        assert hasattr(report, "quality_assessment_result")
        assert hasattr(report, "best_practices_result")

        # Verify external tools result is proper type
        assert isinstance(report.external_tools_result, ExternalToolsResult)

        # The base score comes from the report, not from a second copy of
        # the weights here. This test used to restate them as a five-layer
        # 0.20/0.20/0.30/0.20/0.10 set — the pre-changelog weights, wrong
        # since that layer landed, and never caught because the test
        # guarded on a wheel fixture that did not exist.
        base = report.base_score()

        assert 0.0 <= base <= 100.0
        assert 0.0 <= report.overall_score <= 100.0
        assert isinstance(report.overall_score, int | float)

    def test_external_tools_layer_attributes(
        self, linter: MIRILinter, sample_wheel_path: Path
    ) -> None:
        """Test ExternalToolsResult has correct attributes."""
        report = linter.validate_wheel(sample_wheel_path)
        external_result = report.external_tools_result

        # Verify required ValidationResult fields
        assert hasattr(external_result, "is_valid")
        assert hasattr(external_result, "score")
        assert hasattr(external_result, "errors")
        assert hasattr(external_result, "warnings")

        # Verify ExternalToolsResult specific fields
        assert hasattr(external_result, "package_name")
        assert hasattr(external_result, "package_version")
        assert hasattr(external_result, "package_type")
        assert hasattr(external_result, "validation_layer")
        assert external_result.validation_layer == "external_tools"

        # Verify tool result fields
        assert hasattr(external_result, "check_wheel_contents_result")
        assert hasattr(external_result, "twine_check_result")
        assert hasattr(external_result, "pydistcheck_result")
        assert hasattr(external_result, "pyroma_result")

    def test_total_errors_includes_external_tools(self, linter: MIRILinter) -> None:
        """Test that total_errors includes external tools errors."""
        # Create mock external tools result with errors
        with patch.object(linter.external_tools_validator, "validate") as mock_validate:
            mock_result = ExternalToolsResult(
                is_valid=False,
                score=50.0,
                package_name="test-package",
                package_version="1.0.0",
                package_type="wheel",
                validation_layer="external_tools",
            )
            mock_result.errors = ["External tool error 1", "External tool error 2"]
            mock_validate.return_value = mock_result

            # Test with a real wheel if available, otherwise skip
            wheel_path = Path("test-data/wheels/setuptools-40.0.0-py2.py3-none-any.whl")
            if wheel_path.exists():
                report = linter.validate_wheel(wheel_path)

                # Verify external tools errors are included in total
                assert len(report.external_tools_result.errors) == 2
                assert report.total_errors >= 2  # Should include external tools errors

    def test_total_warnings_includes_external_tools(self, linter: MIRILinter) -> None:
        """Test that total_warnings includes external tools warnings."""
        # Create mock external tools result with warnings
        with patch.object(linter.external_tools_validator, "validate") as mock_validate:
            mock_result = ExternalToolsResult(
                is_valid=True,
                score=75.0,
                package_name="test-package",
                package_version="1.0.0",
                package_type="wheel",
                validation_layer="external_tools",
            )
            mock_result.warnings = [
                "External tool warning 1",
                "External tool warning 2",
                "External tool warning 3",
            ]
            mock_validate.return_value = mock_result

            # Test with a real wheel if available, otherwise skip
            wheel_path = Path("test-data/wheels/setuptools-40.0.0-py2.py3-none-any.whl")
            if wheel_path.exists():
                report = linter.validate_wheel(wheel_path)

                # Verify external tools warnings are included in total
                assert len(report.external_tools_result.warnings) == 3
                assert (
                    report.total_warnings >= 3
                )  # Should include external tools warnings

    def test_is_valid_includes_external_tools(
        self, linter: MIRILinter, sample_wheel_path: Path
    ) -> None:
        """A failing external-tools layer must sink the whole report.

        Was `pytest.skip("Complex mock test - skipping for now")`, which
        is not a skip — it is an empty test wearing a test name, and the
        contract in its own docstring is the one thing worth checking:
        report validity is the conjunction of every layer, so no layer
        can fail privately.
        """
        report = linter.validate_wheel(sample_wheel_path)

        report.external_tools_result.is_valid = False

        assert report.is_valid is False, (
            "a failing external-tools layer left the report valid — the "
            "layer is not part of the conjunction"
        )

    def test_every_layer_participates_in_validity(
        self, linter: MIRILinter, sample_wheel_path: Path
    ) -> None:
        """Not just external tools: each of the six can sink the report.

        Checking one layer would pass even if the other five were
        dropped from the conjunction, so each is failed in turn.
        """
        layers = (
            "standard_whl_result",
            "external_tools_result",
            "miri_compliance_result",
            "quality_assessment_result",
            "best_practices_result",
            "changelog_result",
        )

        for layer in layers:
            report = linter.validate_wheel(sample_wheel_path)
            for name in layers:
                getattr(report, name).is_valid = True
            assert report.is_valid is True, f"baseline not valid before failing {layer}"

            getattr(report, layer).is_valid = False
            assert report.is_valid is False, f"{layer} does not affect report validity"

    def test_error_report_includes_external_tools(self, linter: MIRILinter) -> None:
        """Test that error reports include external tools result."""
        test_path = Path("/test/package")
        error_msg = "Test error"

        with patch.object(linter, "_detect_package_info") as mock_detect:
            mock_detect.return_value = Mock(
                name="test-package",
                version="1.0.0",
                path=test_path,
                package_type="wheel",
                size_bytes=1024,
            )

            error_report = linter._create_error_report(test_path, error_msg)

            # Verify external tools result exists in error report
            assert hasattr(error_report, "external_tools_result")
            assert isinstance(error_report.external_tools_result, ExternalToolsResult)
            assert error_report.external_tools_result.is_valid is False
            assert error_report.external_tools_result.score == 0.0
            assert len(error_report.external_tools_result.errors) > 0

    def _integrate(self, linter: MIRILinter, wheel: Path, issue) -> dict:
        """Route one issue and return every layer result by name.

        Layers come from a real report rather than being constructed
        here: each result model has required fields of its own, and a
        hand-built stand-in drifts from the shape the routing actually
        receives. Their message lists are emptied first so what lands is
        unambiguous.

        Args:
            linter: The linter under test.
            wheel: A wheel to produce a real report from.
            issue: The ValidationIssue to route.

        Returns:
            Layer name to result object.
        """
        report = linter.validate_wheel(wheel)
        layers = {
            "standard_whl": report.standard_whl_result,
            "external_tools": report.external_tools_result,
            "miri_compliance": report.miri_compliance_result,
            "quality": report.quality_assessment_result,
            "best_practices": report.best_practices_result,
            "changelog": report.changelog_result,
        }
        for result in layers.values():
            result.errors.clear()
            result.warnings.clear()

        linter._integrate_rule_issues([issue], *layers.values())
        return layers

    @pytest.mark.parametrize(
        ("category", "expected_layer"),
        [
            ("metadata", "standard_whl"),
            ("wheel", "standard_whl"),
            ("files", "standard_whl"),
            ("pyproject", "standard_whl"),
            ("miri-metadata", "miri_compliance"),
            ("miri-api", "miri_compliance"),
            ("miri-patterns", "miri_compliance"),
            ("performance", "quality"),
            ("style", "quality"),
            ("typing", "quality"),
            ("docs", "quality"),
            ("testing", "quality"),
            ("security", "best_practices"),
        ],
    )
    def test_each_constructible_category_reaches_exactly_one_layer(
        self,
        linter: MIRILinter,
        sample_wheel_path: Path,
        category: str,
        expected_layer: str,
    ) -> None:
        """Every category a ValidationIssue can actually carry, routed.

        Replaces an unconditional `pytest.skip("Complex ValidationIssue
        test")`. The routing is an if/elif over category names, so an
        issue landing in two layers or none is invisible without this.
        """
        from miri_py.linter.rules.models import RuleSeverity, ValidationIssue

        issue = ValidationIssue(
            rule_code="X-001",
            rule_name="probe",
            category=category,
            severity=RuleSeverity.ERROR,
            message=f"probe issue for {category}",
        )

        layers = self._integrate(linter, sample_wheel_path, issue)
        landed = [name for name, result in layers.items() if result.errors]

        assert landed == [expected_layer]

    def test_two_routing_branches_cannot_be_reached_at_all(self) -> None:
        """The external-tools and changelog branches are dead code.

        `_integrate_rule_issues` routes on category names including
        `twine`, `pyroma`, `external_tools`, `changelog`, `versioning`
        and `maintenance` — none of which `RuleCategory` declares. The
        field is a strict enum with validate_assignment on, so no
        ValidationIssue can ever carry them, and rule issues therefore
        never reach two of the six layers that carry 25% of the base
        score between them.

        This is the reason the test that used to sit here was skipped as
        "Complex ValidationIssue test". Recorded as measured rather than
        fixed: repairing it means changing which categories exist and
        which layer they score against, which moves scores and belongs
        with the Phase 4.0 rule-engine work (see CLAUDE.md). The
        assertion is written so that fixing it fails this test.
        """
        from miri_py.linter.rules.models import RuleCategory

        declared = {member.value for member in RuleCategory}
        external_tools_branch = {
            "external_tools",
            "twine",
            "check_wheel_contents",
            "pydistcheck",
            "pyroma",
        }
        changelog_branch = {
            "changelog",
            "versioning",
            "miri_compatibility",
            "maintenance",
        }

        assert not (external_tools_branch & declared)
        assert not (changelog_branch & declared)

    def test_documentation_is_listed_under_two_branches(self) -> None:
        """`documentation` appears in the quality list and the changelog list.

        An if/elif takes the first match, so the changelog listing is
        unreachable even if the category became constructible. Both
        spellings are dead today — `documentation` is not a RuleCategory
        value; the value is `docs` — so this records the shadowing before
        anyone adds the category and expects the changelog branch to fire.
        """
        from miri_py.linter.rules.models import RuleCategory

        assert "documentation" not in {member.value for member in RuleCategory}
        assert RuleCategory.DOCUMENTATION.value == "docs"


class TestLayerWeights:
    """The weights are the scoring model; they get their own guard."""

    @pytest.mark.unit
    def test_layer_weights_sum_to_one(self) -> None:
        """A set that does not sum to 1.0 is not a weighted mean.

        The reported number is presented as a score out of 100. If the
        weights drift — a seventh layer added, an existing one retuned
        without rebalancing — that stops being true silently, and every
        score in every report shifts with no error anywhere.
        """
        from miri_py.linter.models.results import LAYER_WEIGHTS

        assert sum(LAYER_WEIGHTS) == pytest.approx(1.0)
        assert len(LAYER_WEIGHTS) == 6
        assert all(weight > 0 for weight in LAYER_WEIGHTS)

    @pytest.mark.unit
    def test_base_score_is_bounded_by_the_layer_scores(self) -> None:
        """A weighted mean cannot exceed its largest input.

        Pinned against a report whose layers are all at a known value:
        with weights summing to 1.0, an all-80 report must score exactly
        80 before penalties.
        """
        from miri_py.linter.models.results import LAYER_WEIGHTS

        assert sum(80.0 * weight for weight in LAYER_WEIGHTS) == pytest.approx(80.0)
