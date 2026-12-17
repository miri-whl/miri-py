"""Artifact fixtures for framework tests — the second Stage-F seam.

Framework tests that execute rules need a real artifact. Today that is
the python-wheel builder from the product test tree, re-exported here
so every framework test imports it from ONE place. At Stage F this
module builds artifacts for a framework-native test family (or the
shared conformance corpus) and the product import is deleted.
"""

from __future__ import annotations

from tests.unit.linter.checks.test_identity_security import (
    LIFECYCLE_MEMBER as LIFECYCLE_MEMBER,
)
from tests.unit.linter.checks.test_identity_security import (
    VALID_LIFECYCLE as VALID_LIFECYCLE,
)
from tests.unit.linter.checks.test_implementations import build_wheel as build_wheel

from miri_py.features.score.engine.context import WheelContext as WheelContext
from miri_py.features.score.engine.runner import run_checks as run_checks
