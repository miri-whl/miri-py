"""
miri-py: Python implementation tools for the MIRI Standard

This package provides CLI tools, libraries, and utilities to help developers
create, validate, and maintain MIRI-compliant Python packages.

The MIRI Standard enables autonomous agents to instantly understand package
capabilities through structured metadata, examples, and documentation.
"""

from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

# Installed distributions carry the version in their metadata; only a
# development checkout that was never pip-installed falls back to the
# repository's VERSION file. Import must never require repo files.
try:
    __version__ = version("miri-py")
except PackageNotFoundError:
    __version__ = (Path(__file__).parent.parent.parent / "VERSION").read_text().strip()
__author__ = "MIRI Standard Team"
__email__ = "team@miri-standard.org"

from .core.analyzer import CodeAnalyzer
from .core.generator import MetadataGenerator
from .core.schema_loader import SchemaLoader

# Main exports
from .core.validator import MiriValidator

__all__ = [
    "MiriValidator",
    "MetadataGenerator",
    "CodeAnalyzer",
    "SchemaLoader",
]

# MIRI discovery APIs (generated)
from ._miri import (  # noqa: F401,E402
    get_agent_metadata,
    get_docs_dir,
    get_examples_dir,
    get_templates_dir,
    get_usage_guide,
    list_examples,
    show_quickstart,
)
