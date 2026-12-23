"""Served its own repository, miri still refuses to write into its judge (J1).

When the project is miri itself, its rules, scoring code, schemas and
wiring lie inside the served folder, so the link check passes them. An
agent that could regenerate metadata into `policy/rules/` could pass any
wheel. These cases serve this repository, as `miri serve` run from it
would, and ask for exactly that.
"""

from __future__ import annotations

import sysconfig
from pathlib import Path
from typing import Any, Final

import pytest

pytest.importorskip("mcp")

from tests.support.mcp_client import document  # noqa: E402

pytestmark = [pytest.mark.integration]

REPO_ROOT: Final[Path] = Path(__file__).resolve().parents[2]
#: Bad input: the standard's code for a plan that may not be made.
BAD_INPUT: Final[str] = "VALIDATION"
#: What the refusal names as the place.
JUDGE: Final[str] = "what decides a score"
RULES: Final[str] = "src/miri_py/features/score/engine/policy/rules/python-wheel"


def _refused(arguments: dict[str, Any]) -> dict[str, Any]:
    """Plan generate on this repository, and check no token came back.

    Args:
        arguments: plan_generate's arguments.

    Returns:
        The refusal.
    """
    body = document(REPO_ROOT, "plan_generate", arguments)
    assert body["ok"] is False, body
    assert body["error"]["code"] == BAD_INPUT, body
    assert "confirm" not in body
    return body


class TestServingMiriItself:
    """The judge inside the served folder is still the judge."""

    @pytest.mark.parametrize(
        "output_dir",
        [RULES, "src/miri_py/features/score/engine", "src/miri_py/schemas"],
    )
    def test_the_rules_and_scoring_code_are_refused(self, output_dir: str) -> None:
        """Metadata into the rules folder is the attack the issue names."""
        body = _refused({"output_dir": output_dir})
        assert JUDGE in body["error"]["message"]

    def test_the_installed_checks_are_refused(self) -> None:
        """The standard's definitions, wherever the interpreter installed them."""
        purelib = Path(sysconfig.get_paths()["purelib"]).resolve()
        if not purelib.is_relative_to(REPO_ROOT):
            pytest.skip("the environment is not inside this repository")
        checks = purelib / "miri_standard_checks"
        _refused({"output_dir": str(checks.relative_to(REPO_ROOT))})

    def test_its_own_metadata_is_planned(self) -> None:
        """Refusing the judge leaves miri free to regenerate its own metadata."""
        body = document(REPO_ROOT, "plan_generate", {})
        assert body["ok"] is True, body
        assert body["confirm"]
