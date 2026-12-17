"""The CLI offers exactly the health methods the engine implements.

Moved out of the framework test tree: this pins the PRODUCT's
score_cmd source against the engine's HEALTH_METHODS, so it lives with
the product.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from miri_framework.constants import HEALTH_METHODS

pytestmark = pytest.mark.unit

METHODS = sorted(HEALTH_METHODS)


class TestMethodChoiceIsTheEngineList:
    def test_the_parametrisation_is_the_cli_s_own_list(self) -> None:
        """These cases come from what `--method` accepts, not a copy.

        `score_cmd` builds its `click.Choice` from `HEALTH_METHODS`, so
        a method can only be offered by appearing here too.
        """
        from miri_py.features.score.cli import score as score_cmd

        source = Path(score_cmd.__file__).read_text()
        assert "click.Choice(list(HEALTH_METHODS))" in source
        assert METHODS
