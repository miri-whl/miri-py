"""Shim - the doctor rendering crossed to the framework.

Existing dotted paths keep working; new code imports from
miri_framework.cli.doctor directly.
"""

from miri_framework.cli.doctor import display_results  # noqa: F401
