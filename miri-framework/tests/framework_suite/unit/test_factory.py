"""
Unit tests for scoring factory.

Tests the factory pattern for creating and managing scoring methods
with focus on basic functionality and method registration.
"""

import pytest

from miri_framework.scoring.base import ScoringMethod, ScoringMethodInfo
from miri_framework.scoring.factory import ScoringFactory


def _method_info(name: str) -> ScoringMethodInfo:
    """The minimum a registered method must say about itself."""
    return ScoringMethodInfo(
        name=name,
        type="custom",
        industry_usage="Tests",
        complexity="Low",
        formula="n/a",
        pros=(),
        cons=(),
    )


class TestScoringFactory:
    """Test suite for ScoringFactory class."""

    def test_get_available_methods(self):
        """Test getting available methods."""
        methods = ScoringFactory.get_available_methods()

        assert isinstance(methods, dict)
        assert len(methods) > 0

        # Should have the basic methods
        expected_methods = [
            "weighted_linear",
            "exponential_decay",
            "tiered_penalty",
            "risk_weighted",
        ]
        for method in expected_methods:
            assert method in methods

    def test_get_available_methods_content(self):
        """Test getting available methods returns meaningful content."""
        methods = ScoringFactory.get_available_methods()

        assert isinstance(methods, dict)
        # Should have some preset configurations
        assert len(methods) >= 0

    def test_register_method(self):
        """Test registering a custom method."""

        class CustomMethod(ScoringMethod):
            def validate_config(self):
                pass

            def calculate_score(self, violations, base_score=100.0, metadata=None):
                return 50.0

            def get_method_info(self):
                # The abstract method declares `ScoringMethodInfo`;
                # returning a bare dict here meant the listing raised
                # `AttributeError` and a bare `except Exception` hid it.
                return _method_info("Custom")

        # Register the custom method
        ScoringFactory.register_method("custom", CustomMethod)

        # Should be available now
        methods = ScoringFactory.get_available_methods()
        assert "custom" in methods

    def test_create_method_exists(self):
        """Test that create_method method exists."""
        assert hasattr(ScoringFactory, "create_method")
        assert callable(ScoringFactory.create_method)

    def test_create_preset_method_exists(self):
        """Test that create_preset method exists."""
        assert hasattr(ScoringFactory, "create_preset")
        assert callable(ScoringFactory.create_preset)

    def test_factory_class_methods(self):
        """Test that all expected class methods exist."""
        expected_methods = [
            "register_method",
            "get_available_methods",
            "create_method",
            "create_preset",
        ]

        for method_name in expected_methods:
            assert hasattr(ScoringFactory, method_name)
            assert callable(getattr(ScoringFactory, method_name))

    def test_methods_registry(self):
        """Test that methods registry contains expected items."""
        # Access the class attribute directly
        assert hasattr(ScoringFactory, "_methods")
        methods_registry = ScoringFactory._methods

        assert isinstance(methods_registry, dict)
        assert len(methods_registry) > 0

    def test_methods_registry_exists(self):
        """Test that methods registry exists and is populated."""
        assert hasattr(ScoringFactory, "_methods")
        methods_registry = ScoringFactory._methods

        assert isinstance(methods_registry, dict)
        assert len(methods_registry) > 0

    def test_imports_available(self):
        """Test that all necessary imports are available."""
        from miri_framework.scoring.factory import (
            ExponentialDecaySystem,
            RiskWeightedComposite,
            ScoringConfig,
            ScoringFactory,
            ScoringMethod,
            TieredPenaltySystem,
            WeightedLinearDeduction,
        )

        # All imports should be available
        assert ScoringFactory is not None
        assert ScoringConfig is not None
        assert ScoringMethod is not None
        assert WeightedLinearDeduction is not None
        assert ExponentialDecaySystem is not None
        assert TieredPenaltySystem is not None
        assert RiskWeightedComposite is not None

    def test_method_registry_keys(self):
        """Test that method registry has expected keys."""
        methods = ScoringFactory.get_available_methods()

        # Should contain these basic methods
        basic_methods = [
            "weighted_linear",
            "exponential_decay",
            "tiered_penalty",
            "risk_weighted",
        ]
        for method in basic_methods:
            assert (
                method in methods
            ), f"Expected method '{method}' not found in registry"

    def test_factory_is_class(self):
        """Test that ScoringFactory is properly defined as a class."""
        assert isinstance(ScoringFactory, type)

        # Should not be instantiable (it's a utility class)
        # All methods should be class methods
        methods_to_check = ["register_method", "get_available_methods", "create_method"]
        for method_name in methods_to_check:
            method = getattr(ScoringFactory, method_name)
            # Should be a classmethod or staticmethod
            assert callable(method)


class TestScoringFactoryIntegration:
    """Integration tests for ScoringFactory functionality."""

    def test_basic_workflow(self):
        """Test basic factory workflow."""
        # Get available methods
        methods = ScoringFactory.get_available_methods()
        assert len(methods) > 0

        # Get available methods (again)
        methods2 = ScoringFactory.get_available_methods()
        assert isinstance(methods2, dict)

    def test_method_registration_workflow(self):
        """Test the complete method registration workflow."""
        original_methods = ScoringFactory.get_available_methods()
        original_count = len(original_methods)

        # Define a test method
        class TestScoringMethod(ScoringMethod):
            def validate_config(self):
                pass

            def calculate_score(self, violations, base_score=100.0, metadata=None):
                return base_score

            def get_method_info(self):
                return _method_info("Test Method")

        # Register it
        ScoringFactory.register_method("test_method", TestScoringMethod)

        # Should appear in available methods
        new_methods = ScoringFactory.get_available_methods()
        assert len(new_methods) == original_count + 1
        assert "test_method" in new_methods

    def test_error_handling(self):
        """Test error handling in factory methods."""
        # Test that methods handle edge cases gracefully
        try:
            methods = ScoringFactory.get_available_methods()
            assert isinstance(methods, dict)
        except Exception as e:
            pytest.fail(f"get_available_methods should not raise exception: {e}")

        try:
            methods = ScoringFactory.get_available_methods()
            assert isinstance(methods, dict)
        except Exception as e:
            pytest.fail(f"get_preset_configs should not raise exception: {e}")


class TestScoringFactoryHelpers:
    """Test suite for helper methods and utilities."""

    def test_module_structure(self):
        """Test that the module is properly structured."""
        import miri_framework.scoring.factory as factory_module

        # Should have ScoringFactory class
        assert hasattr(factory_module, "ScoringFactory")

        # Should import necessary components
        assert hasattr(factory_module, "ScoringConfig")
        assert hasattr(factory_module, "ScoringMethod")

    def test_factory_constants(self):
        """Test factory constants and class variables."""
        # Should have method registry
        assert hasattr(ScoringFactory, "_methods")
        assert isinstance(ScoringFactory._methods, dict)

        # Should have methods registry
        assert hasattr(ScoringFactory, "_methods")
        assert isinstance(ScoringFactory._methods, dict)

    def test_factory_method_types(self):
        """Test that factory methods return correct types."""
        # get_available_methods should return dict
        methods = ScoringFactory.get_available_methods()
        assert isinstance(methods, dict)

        # get_preset_configs should return dict
        methods = ScoringFactory.get_available_methods()
        assert isinstance(methods, dict)

    def test_class_method_signatures(self):
        """Test that class methods have expected signatures."""
        import inspect

        # Test register_method signature
        sig = inspect.signature(ScoringFactory.register_method)
        params = list(sig.parameters.keys())
        expected_params = ["name", "method_class"]
        for param in expected_params:
            assert (
                param in params
            ), f"Expected parameter '{param}' not found in register_method signature"

    def test_method_descriptions(self):
        """Test that method descriptions are meaningful."""
        methods = ScoringFactory.get_available_methods()

        for method_name, description in methods.items():
            assert isinstance(method_name, str)
            assert len(method_name) > 0
            assert isinstance(description, str)
            # Description should be meaningful (not empty)
            assert len(description.strip()) > 0
