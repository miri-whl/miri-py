"""
miri-py: Python implementation tools for the MIRI Standard

This package provides CLI tools, libraries, and utilities to help developers
create, validate, and maintain MIRI-compliant Python packages.

The MIRI Standard enables autonomous agents to instantly understand package
capabilities through structured metadata, examples, and documentation.
"""

__version__ = "0.1.0"
__author__ = "MIRI Standard Team"
__email__ = "team@miri-standard.org"

# Main exports
from .core.validator import MiriValidator
from .core.generator import MetadataGenerator
from .core.analyzer import CodeAnalyzer
from .core.schema_loader import SchemaLoader

__all__ = [
    "MiriValidator",
    "MetadataGenerator", 
    "CodeAnalyzer",
    "SchemaLoader",
]
