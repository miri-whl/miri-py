"""
miri-py: Python implementation tools for the MIRI Standard

This package provides CLI tools, libraries, and utilities to help developers
create, validate, and maintain MIRI-compliant Python packages.

The MIRI Standard enables autonomous agents to instantly understand package
capabilities through structured metadata, examples, and documentation.
"""

from pathlib import Path

# Read version from VERSION file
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
