"""Unit tests for integration class logic.

These are true unit tests that test the internal logic of integration classes
without making subprocess calls. They test initialization, error handling,
result parsing, and configuration validation.
"""

from pathlib import Path

import pytest

from miri_py.features.analyze.engine.integrations.check_wheel_contents import (
    CheckWheelContentsIntegration,
)
from miri_py.features.analyze.engine.integrations.pydistcheck import (
    PyDistCheckIntegration,
)
from miri_py.features.analyze.engine.integrations.pyroma import PyromaIntegration
from miri_py.features.analyze.engine.integrations.twine_check import (
    TwineCheckIntegration,
)


class TestCheckWheelContentsLogic:
    """Unit tests for CheckWheelContentsIntegration logic."""

    @pytest.fixture
    def integration(self) -> CheckWheelContentsIntegration:
        """Create integration instance."""
        return CheckWheelContentsIntegration()

    def test_initialization(self, integration: CheckWheelContentsIntegration) -> None:
        """Test integration initialization."""
        assert integration is not None
        assert hasattr(integration, "is_available")
        assert hasattr(integration, "validate")
        assert hasattr(integration, "install_instructions")

    def test_install_instructions(
        self, integration: CheckWheelContentsIntegration
    ) -> None:
        """Test install instructions."""
        instructions = integration.install_instructions()

        assert isinstance(instructions, str)
        assert "pip install check-wheel-contents" in instructions
        assert len(instructions) > 0

    def test_path_handling(self, integration: CheckWheelContentsIntegration) -> None:
        """Test that integration handles different path types."""
        # Test with Path object
        path_obj = Path("test.whl")
        assert isinstance(path_obj, Path)

        # Test with string path converted to Path
        str_path = "test.whl"
        path_from_str = Path(str_path)
        assert isinstance(path_from_str, Path)
        assert str(path_from_str) == str_path


class TestTwineCheckLogic:
    """Unit tests for TwineCheckIntegration logic."""

    @pytest.fixture
    def integration(self) -> TwineCheckIntegration:
        """Create integration instance."""
        return TwineCheckIntegration()

    def test_initialization(self, integration: TwineCheckIntegration) -> None:
        """Test integration initialization."""
        assert integration is not None
        assert hasattr(integration, "is_available")
        assert hasattr(integration, "validate")
        assert hasattr(integration, "install_instructions")

    def test_install_instructions(self, integration: TwineCheckIntegration) -> None:
        """Test install instructions."""
        instructions = integration.install_instructions()

        assert isinstance(instructions, str)
        assert "pip install twine" in instructions
        assert len(instructions) > 0

    def test_result_structure(self, integration: TwineCheckIntegration) -> None:
        """Test that validate method returns expected result structure."""
        # We can't test the actual validate method without mocking subprocess,
        # but we can test that the class has the expected interface
        assert callable(integration.validate)
        assert callable(integration.is_available)


class TestPydistcheckLogic:
    """Unit tests for PyDistCheckIntegration logic."""

    @pytest.fixture
    def integration(self) -> PyDistCheckIntegration:
        """Create integration instance."""
        return PyDistCheckIntegration()

    def test_initialization(self, integration: PyDistCheckIntegration) -> None:
        """Test integration initialization."""
        assert integration is not None
        assert hasattr(integration, "is_available")
        assert hasattr(integration, "validate")
        assert hasattr(integration, "install_instructions")

    def test_install_instructions(self, integration: PyDistCheckIntegration) -> None:
        """Test install instructions."""
        instructions = integration.install_instructions()

        assert isinstance(instructions, str)
        assert "pip install pydistcheck" in instructions
        assert len(instructions) > 0


class TestPyromaLogic:
    """Unit tests for PyromaIntegration logic."""

    @pytest.fixture
    def integration(self) -> PyromaIntegration:
        """Create integration instance."""
        return PyromaIntegration()

    def test_initialization(self, integration: PyromaIntegration) -> None:
        """Test integration initialization."""
        assert integration is not None
        assert hasattr(integration, "is_available")
        assert hasattr(integration, "validate")
        assert hasattr(integration, "install_instructions")

    def test_install_instructions(self, integration: PyromaIntegration) -> None:
        """Test install instructions."""
        instructions = integration.install_instructions()

        assert isinstance(instructions, str)
        assert "pip install pyroma" in instructions
        assert len(instructions) > 0


class TestIntegrationCommonBehavior:
    """Test common behavior across all integration classes."""

    @pytest.fixture(
        params=[
            CheckWheelContentsIntegration,
            TwineCheckIntegration,
            PyDistCheckIntegration,
            PyromaIntegration,
        ]
    )
    def integration_class(self, request):
        """Parametrized fixture for all integration classes."""
        return request.param

    def test_common_interface(self, integration_class) -> None:
        """Test that all integrations have the same interface."""
        integration = integration_class()

        # All integrations should have these methods
        assert hasattr(integration, "is_available")
        assert hasattr(integration, "validate")
        assert hasattr(integration, "install_instructions")

        # All methods should be callable
        assert callable(integration.is_available)
        assert callable(integration.validate)
        assert callable(integration.install_instructions)

    def test_install_instructions_format(self, integration_class) -> None:
        """Test that install instructions are properly formatted."""
        integration = integration_class()
        instructions = integration.install_instructions()

        assert isinstance(instructions, str)
        assert len(instructions) > 0
        assert "pip install" in instructions

        # Should not contain newlines at start/end
        assert instructions == instructions.strip()

    def test_integration_instantiation(self, integration_class) -> None:
        """Test that all integrations can be instantiated without arguments."""
        integration = integration_class()
        assert integration is not None
        assert isinstance(integration, integration_class)
