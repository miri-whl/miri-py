"""
Global pytest configuration and fixtures.

This file configures pytest behavior for the entire test suite,
including warning suppression and common fixtures.
"""

import os
import warnings

import pytest


def pytest_configure(config):
    """Configure pytest with custom settings."""
    # Set environment variable to disable Rich Jupyter detection
    os.environ["RICH_NO_JUPYTER"] = "1"

    # Suppress Rich ipywidgets warnings globally
    warnings.filterwarnings(
        "ignore",
        message='install "ipywidgets" for Jupyter support',
        category=UserWarning,
        module="rich.live",
    )


@pytest.fixture(autouse=True)
def suppress_rich_warnings():
    """Automatically suppress Rich warnings for all tests."""
    # Set environment to disable Rich Jupyter features
    old_jupyter = os.environ.get("RICH_NO_JUPYTER")
    os.environ["RICH_NO_JUPYTER"] = "1"

    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore",
            message='install "ipywidgets" for Jupyter support',
            category=UserWarning,
        )
        yield

    # Restore original environment
    if old_jupyter is None:
        os.environ.pop("RICH_NO_JUPYTER", None)
    else:
        os.environ["RICH_NO_JUPYTER"] = old_jupyter
