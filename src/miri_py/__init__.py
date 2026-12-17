"""
miri-py: Python implementation tools for the MIRI Standard

This package provides CLI tools, libraries, and utilities to help developers
create, validate, and maintain MIRI-compliant Python packages.

The MIRI Standard enables autonomous agents to instantly understand package
capabilities through structured metadata, examples, and documentation.

This package ships agent metadata: run `miri consume miri_py`.
"""

# First, before any submodule runs: it wires the framework (see _framework)
# and answers for the module paths the layout move retired (see _aliases).
from . import _aliases, _framework  # noqa: F401
from ._version import package_version

# The version is declared once, in `pyproject.toml`. See `_version`.
__version__ = package_version()
__author__ = "MIRI Standard Team"
__email__ = "miri@patitur.com"

# Main exports
from .features.generate import CodeAnalyzer, MetadataGenerator
from .features.validate import MiriValidator, SchemaLoader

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
