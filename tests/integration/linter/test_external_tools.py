"""Integration tests for external tool integrations.

These tests verify that our integration classes properly interact with
external tools like check-wheel-contents, twine, pydistcheck, and pyroma.
They mock subprocess calls to test the integration layer.
"""

from pathlib import Path
from unittest.mock import Mock, patch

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


@pytest.mark.integration
class TestCheckWheelContentsIntegration:
    """Integration tests for CheckWheelContentsIntegration."""

    @pytest.fixture
    def integration(self) -> CheckWheelContentsIntegration:
        """Create integration instance."""
        return CheckWheelContentsIntegration()

    @patch("shutil.which")
    def test_is_available_tool_exists(
        self, mock_which: Mock, integration: CheckWheelContentsIntegration
    ) -> None:
        """Test is_available when tool exists."""
        mock_which.return_value = "/usr/local/bin/check-wheel-contents"

        result = integration.is_available()

        assert result is True
        mock_which.assert_called_once_with("check-wheel-contents")

    @patch("shutil.which")
    def test_is_available_tool_not_exists(
        self, mock_which: Mock, integration: CheckWheelContentsIntegration
    ) -> None:
        """Test is_available when tool doesn't exist."""
        mock_which.return_value = None

        result = integration.is_available()

        assert result is False

    @patch("subprocess.run")
    @patch("shutil.which")
    def test_validate_success(
        self,
        mock_which: Mock,
        mock_run: Mock,
        integration: CheckWheelContentsIntegration,
    ) -> None:
        """Test validate with successful check."""
        mock_which.return_value = "/usr/local/bin/check-wheel-contents"
        mock_run.return_value = Mock(
            returncode=0,
            stdout="checking test.whl\n",
            stderr="",
        )

        wheel_path = Path("test.whl")
        result = integration.validate(wheel_path)

        assert result.passed is True
        assert result.issues == []
        mock_run.assert_called_once_with(
            ["check-wheel-contents", str(wheel_path)],
            capture_output=True,
            text=True,
            timeout=30,
        )

    @patch("subprocess.run")
    @patch("shutil.which")
    def test_validate_failure(
        self,
        mock_which: Mock,
        mock_run: Mock,
        integration: CheckWheelContentsIntegration,
    ) -> None:
        """Test validate with failed check."""
        mock_which.return_value = "/usr/local/bin/check-wheel-contents"
        mock_run.return_value = Mock(
            returncode=1,
            stdout="ERROR: Missing required file\nWARNING: Suspicious file found",
            stderr="",
        )

        wheel_path = Path("test.whl")
        result = integration.validate(wheel_path)

        assert result.passed is False
        assert len(result.issues) == 2
        assert "ERROR: Missing required file" in result.issues
        assert "WARNING: Suspicious file found" in result.issues


@pytest.mark.integration
class TestTwineCheckIntegration:
    """Integration tests for TwineCheckIntegration."""

    @pytest.fixture
    def integration(self) -> TwineCheckIntegration:
        """Create integration instance."""
        return TwineCheckIntegration()

    @patch("shutil.which")
    def test_is_available_tool_exists(
        self, mock_which: Mock, integration: TwineCheckIntegration
    ) -> None:
        """Test is_available when twine exists."""
        mock_which.return_value = "/usr/local/bin/twine"

        result = integration.is_available()

        assert result is True

    @patch("subprocess.run")
    @patch("shutil.which")
    def test_validate_success(
        self, mock_which: Mock, mock_run: Mock, integration: TwineCheckIntegration
    ) -> None:
        """Test validate with successful check."""
        mock_which.return_value = "/usr/local/bin/twine"
        mock_run.return_value = Mock(
            returncode=0, stdout="Checking distribution test.whl: Passed", stderr=""
        )

        wheel_path = Path("test.whl")
        result = integration.validate(wheel_path)

        assert result.passed is True
        assert result.issues == []
        mock_run.assert_called_once_with(
            ["twine", "check", str(wheel_path)],
            capture_output=True,
            text=True,
            timeout=60,
        )

    @patch("subprocess.run")
    @patch("shutil.which")
    def test_validate_failure(
        self, mock_which: Mock, mock_run: Mock, integration: TwineCheckIntegration
    ) -> None:
        """Test validate with failed check."""
        mock_which.return_value = "/usr/local/bin/twine"
        mock_run.return_value = Mock(
            returncode=1,
            stdout="Checking distribution test.whl: FAILED\n"
            "`long_description` has syntax errors in markup\n"
            "Missing required metadata field: author",
            stderr="",
        )

        wheel_path = Path("test.whl")
        result = integration.validate(wheel_path)

        assert result.passed is False
        assert len(result.issues) >= 1
        assert any("syntax errors" in issue for issue in result.issues)


@pytest.mark.integration
class TestPydistcheckIntegration:
    """Integration tests for PyDistCheckIntegration."""

    @pytest.fixture
    def integration(self) -> PyDistCheckIntegration:
        """Create integration instance."""
        return PyDistCheckIntegration()

    @patch("shutil.which")
    def test_is_available_tool_exists(
        self, mock_which: Mock, integration: PyDistCheckIntegration
    ) -> None:
        """Test is_available when pydistcheck exists."""
        mock_which.return_value = "/usr/local/bin/pydistcheck"

        result = integration.is_available()

        assert result is True

    @patch("subprocess.run")
    @patch("shutil.which")
    def test_validate_success(
        self, mock_which: Mock, mock_run: Mock, integration: PyDistCheckIntegration
    ) -> None:
        """Test validate with successful check."""
        mock_which.return_value = "/usr/local/bin/pydistcheck"
        mock_run.return_value = Mock(
            returncode=0,
            stdout="All checks passed for test.whl",
            stderr="",
        )

        wheel_path = Path("test.whl")
        result = integration.validate(wheel_path)

        assert result.passed is True
        assert result.issues == []


@pytest.mark.integration
class TestPyromaIntegration:
    """Integration tests for PyromaIntegration."""

    @pytest.fixture
    def integration(self) -> PyromaIntegration:
        """Create integration instance."""
        return PyromaIntegration()

    @patch("shutil.which")
    def test_is_available_tool_exists(
        self, mock_which: Mock, integration: PyromaIntegration
    ) -> None:
        """Test is_available when pyroma exists."""
        mock_which.return_value = "/usr/local/bin/pyroma"

        result = integration.is_available()

        assert result is True

    @patch("subprocess.run")
    @patch("shutil.which")
    def test_validate_success(
        self, mock_which: Mock, mock_run: Mock, integration: PyromaIntegration
    ) -> None:
        """Test validate with wheel file (should return not available)."""
        mock_which.return_value = "/usr/local/bin/pyroma"

        wheel_path = Path("test.whl")
        result = integration.validate(wheel_path)

        # Pyroma doesn't support wheel files
        assert result.passed is False
        assert result.available is False
        assert "pyroma only supports source distributions" in result.reason
        assert "Wheel files not supported by pyroma" in result.issues

        # subprocess.run should not be called for wheel files
        mock_run.assert_not_called()

    @patch("subprocess.run")
    @patch("shutil.which")
    def test_validate_with_warnings(
        self, mock_which: Mock, mock_run: Mock, integration: PyromaIntegration
    ) -> None:
        """Test validate with wheel file (should return not available)."""
        mock_which.return_value = "/usr/local/bin/pyroma"

        wheel_path = Path("test.whl")
        result = integration.validate(wheel_path)

        # Pyroma doesn't support wheel files
        assert result.passed is False
        assert result.available is False
        assert "pyroma only supports source distributions" in result.reason
        assert "Wheel files not supported by pyroma" in result.issues

        # subprocess.run should not be called for wheel files
        mock_run.assert_not_called()
