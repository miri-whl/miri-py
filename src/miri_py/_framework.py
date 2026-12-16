"""Wire the framework to this product, once, when the package is imported.

The engine is miri_framework, and it refuses to guess where family data
lives. Importing the product package wires it from miri.yaml, idempotently,
before any submodule runs. `linter.checks` used to do this, so a module that
reads the configuration at import (`service.update`) failed when it was the
first thing imported, which is how the MCP server first met it.
"""

from miri_framework.config import configure_from_package

configure_from_package("miri_py")
