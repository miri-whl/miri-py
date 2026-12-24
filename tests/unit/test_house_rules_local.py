"""miri-py's own house rules, in `house-rules-local/`, pass their own cases.

The shared rules' cases run in house-rules' own CI job. A local rule is
miri-py's alone, so its cases run here, with the ast-grep that the dev group
installs through house-rules (docs/project/house-rules/plan.md, step H1).
"""

from __future__ import annotations

import subprocess
import sysconfig
import tomllib
from pathlib import Path
from typing import Final

ROOT: Final[Path] = Path(__file__).resolve().parents[2]
LOCAL: Final[Path] = ROOT / "house-rules-local"
SETTINGS: Final[Path] = ROOT / "house-rules.toml"
AST_GREP: Final[Path] = Path(sysconfig.get_path("scripts")) / "ast-grep"
TEST_SUFFIX: Final[str] = "-test.yml"


def test_each_local_rule_passes_its_cases() -> None:
    """`ast-grep test` passes every valid and invalid case, and each snapshot."""
    ran = subprocess.run(  # noqa: S603 - the dev group's ast-grep, fixed arguments
        [str(AST_GREP), "test", "--config", str(LOCAL / "sgconfig.yml")],
        cwd=LOCAL,
        capture_output=True,
        text=True,
        check=False,
    )

    assert ran.returncode == 0, ran.stdout + ran.stderr


def test_each_local_rule_has_cases() -> None:
    """A local rule without a test file can't land untested."""
    rules = {path.stem for path in (LOCAL / "rules").glob("*.yml")}
    tested = {
        path.name.removesuffix(TEST_SUFFIX)
        for path in (LOCAL / "rule-tests").glob(f"*{TEST_SUFFIX}")
    }

    assert rules
    assert rules == tested


def test_the_settings_read_the_local_rules_folder() -> None:
    """`house-rules.toml` names the folder that holds the rules, and only it.

    ast-grep reads every YAML file under a rule folder as a rule, so naming
    `house-rules-local` itself would load the test files as rules.
    """
    settings = tomllib.loads(SETTINGS.read_text(encoding="utf-8"))

    assert settings["local-rules"] == ["house-rules-local/rules"]
