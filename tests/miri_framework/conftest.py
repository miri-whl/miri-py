"""Wiring for the framework test tree — THE Stage-F swap point.

Everything under tests/miri_framework/ tests `miri_framework` and must
survive the lift into the miri-framework repository. Two product
dependencies remain, both deliberately concentrated here and in
`support.py` rather than scattered through the tests:

1. **Configuration.** The engine refuses to run unwired; today the
   wiring comes from miri_py's shipped miri.yaml. At Stage F this
   fixture points at a framework-native test family (a minimal
   definitions/rules/schemas tree in this test tree's own fixtures)
   and the miri_py import below is deleted.
2. **Artifact fixtures** — see `support.py`.

Nothing else under this directory may import miri_py; keeping that true
is what makes the lift a directory move instead of a rewrite.
"""

from __future__ import annotations

from miri_framework.config import configure_from_package

configure_from_package("miri_py")
