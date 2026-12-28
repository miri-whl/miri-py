"""`make audits`, CI and the Claude hooks hold the house rules through the runner.

Step H2 of docs/project/house-rules/plan.md moved each ast-grep-shaped gate
off its script and onto the runner in `house-rules/`, one rule per commit,
with the ceilings in `house-rules.toml`. Step H3 moved the Claude Code hooks
in `.claude/settings.json` onto `house-rules hook`. These read the files that
run the gates, as `test_ci_parity.py` does, so a second `check` line, a CI
step that loses its `--base`, a gate or hook left naming a deleted script, or
a Stop hook holding the isinstance audit at another ceiling than CI fails
here rather than in CI or in a session.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Final

import pytest
import yaml
from pydantic import BaseModel, ConfigDict, Field

ROOT: Final[Path] = Path(__file__).resolve().parents[2]
CI_WORKFLOW: Final[Path] = ROOT / ".github" / "workflows" / "ci.yml"
TEST_MAKEFILE: Final[Path] = ROOT / "make" / "test.mk"
CLAUDE_SETTINGS: Final[Path] = ROOT / ".claude" / "settings.json"
HOUSE_RULES_SETTINGS: Final[Path] = ROOT / "house-rules.toml"
AUDITS_TARGET: Final[str] = "audits"
TEST_JOB: Final[str] = "test"
CHECK_COMMAND: Final[str] = "poetry run house-rules check"
GITHUB_FORMAT: Final[str] = "--format github"
BASE_FLAG: Final[str] = "--base"
#: CI passes the pull request's target through the environment, never by
#: pasting `${{ github.base_ref }}` into the shell line.
BASE_ENV: Final[str] = "BASE_REF"
BASE_REF_EXPRESSION: Final[str] = "${{ github.base_ref }}"
CHECKOUT_ACTION: Final[str] = "actions/checkout"
FETCH_DEPTH: Final[str] = "fetch-depth"
FULL_HISTORY: Final[int] = 0
SCRIPT_PATH: Final[re.Pattern[str]] = re.compile(r"\bscripts/[\w/]+\.py\b")
#: The scripts H2 replaced with a house rule, deleted in the rule's commit.
REPLACED_SCRIPTS: Final[tuple[str, ...]] = (
    "scripts/raw_json_dict_audit.py",
    "scripts/untyped_audit.py",
    "scripts/bare_generic_audit.py",
    "scripts/claude_hooks.py",
    "scripts/house_rules_parity.py",
)
EDIT_EVENT: Final[str] = "PostToolUse"
STOP_EVENT: Final[str] = "Stop"
EDIT_MATCHER: Final[str] = "Edit|Write|MultiEdit|mcp__serena__serena_repl"
EDIT_HOOK: Final[str] = "poetry run house-rules hook edit"
STOP_HOOK: Final[str] = "poetry run house-rules hook stop"
BASEDPYRIGHT: Final[str] = "poetry run basedpyright"
#: The isinstance audit with its ceiling, wherever a gate runs it.
ISINSTANCE_GATE: Final[re.Pattern[str]] = re.compile(
    r"scripts/isinstance_audit\.py --ceiling (\d+)"
)


def _audits_recipe() -> list[str]:
    """The commands the `audits` target runs.

    Returns:
        Each recipe line, without its leading tab.
    """
    lines = TEST_MAKEFILE.read_text(encoding="utf-8").splitlines()
    start = next(
        i for i, line in enumerate(lines) if line.startswith(f"{AUDITS_TARGET}:")
    )
    recipe: list[str] = []
    for line in lines[start + 1 :]:
        if not line.startswith("\t"):
            break
        recipe.append(line.strip())
    return recipe


class CiStep(BaseModel):
    """The fields of one CI step these tests read.

    Attributes:
        run: The step's shell line, empty for an action step.
        uses: The action the step runs, empty for a shell step.
        env: The step's environment.
        with_: The action's inputs, read from the step's `with` key.
    """

    model_config = ConfigDict(frozen=True, populate_by_name=True)

    run: str = ""
    uses: str = ""
    env: dict[str, str] = {}
    with_: dict[str, str | int | bool] = Field(default_factory=dict, alias="with")


class CiJob(BaseModel):
    """The part of a CI job these tests read.

    Attributes:
        steps: The job's steps, in order.
    """

    model_config = ConfigDict(frozen=True)

    steps: tuple[CiStep, ...]


class CiWorkflow(BaseModel):
    """The part of the CI workflow these tests read.

    Attributes:
        jobs: The workflow's jobs, by name.
    """

    model_config = ConfigDict(frozen=True)

    jobs: dict[str, CiJob]


class HookCommand(BaseModel):
    """One command a Claude Code hook runs.

    Attributes:
        command: The shell line.
    """

    model_config = ConfigDict(frozen=True)

    command: str


class HookGroup(BaseModel):
    """The hooks one matcher runs on an event.

    Attributes:
        matcher: The tools the group matches, empty for an event without tools.
        hooks: The commands, in order.
    """

    model_config = ConfigDict(frozen=True)

    matcher: str = ""
    hooks: tuple[HookCommand, ...]


class ClaudeSettings(BaseModel):
    """The part of `.claude/settings.json` these tests read.

    Attributes:
        hooks: The hook groups, by event.
    """

    model_config = ConfigDict(frozen=True)

    hooks: dict[str, tuple[HookGroup, ...]]


class HouseRulesHooks(BaseModel):
    """The `[hooks]` table of `house-rules.toml`.

    Attributes:
        stop_also: What the Stop hook runs after `house-rules check`.
    """

    model_config = ConfigDict(frozen=True, populate_by_name=True)

    stop_also: tuple[str, ...] = Field(alias="stop-also")


class HouseRulesSettings(BaseModel):
    """The part of `house-rules.toml` these tests read.

    Attributes:
        hooks: Its `[hooks]` table.
    """

    model_config = ConfigDict(frozen=True)

    hooks: HouseRulesHooks


def _ci_steps() -> tuple[CiStep, ...]:
    """The CI test job's steps, in order.

    Returns:
        The steps.
    """
    workflow = CiWorkflow.model_validate(
        yaml.safe_load(CI_WORKFLOW.read_text(encoding="utf-8"))
    )
    return workflow.jobs[TEST_JOB].steps


def _check_steps() -> list[CiStep]:
    """The CI steps that run `house-rules check`.

    Returns:
        The steps.
    """
    return [step for step in _ci_steps() if CHECK_COMMAND in step.run]


def _hook_groups(event: str) -> tuple[HookGroup, ...]:
    """The hook groups `.claude/settings.json` runs on one event.

    Args:
        event: The event, such as `Stop`.

    Returns:
        The groups, in order.
    """
    settings = ClaudeSettings.model_validate_json(
        CLAUDE_SETTINGS.read_text(encoding="utf-8")
    )
    return settings.hooks[event]


def _hook_commands(event: str) -> list[str]:
    """The commands `.claude/settings.json` runs on one event.

    Args:
        event: The event, such as `Stop`.

    Returns:
        Each command, in order.
    """
    return [hook.command for group in _hook_groups(event) for hook in group.hooks]


def _stop_also() -> tuple[str, ...]:
    """What the Stop hook runs after `house-rules check`.

    Returns:
        The `[hooks] stop-also` commands in `house-rules.toml`.
    """
    settings = HouseRulesSettings.model_validate(
        tomllib.loads(HOUSE_RULES_SETTINGS.read_text(encoding="utf-8"))
    )
    return settings.hooks.stop_also


@pytest.mark.unit
class TestOneCheckRunsEveryRule:
    """One `house-rules check` line in each place, as the plan's H2 says."""

    def test_make_audits_runs_it_once(self) -> None:
        """The `audits` recipe holds the plain command exactly once."""
        assert _audits_recipe().count(CHECK_COMMAND) == 1

    def test_ci_runs_it_once_with_marks_for_the_pull_request(self) -> None:
        """CI's one step marks lines in the PR, and only the new findings there."""
        steps = _check_steps()

        assert len(steps) == 1
        assert GITHUB_FORMAT in steps[0].run
        assert BASE_FLAG in steps[0].run
        assert steps[0].env[BASE_ENV] == BASE_REF_EXPRESSION

    def test_the_checkout_fetches_the_target_branch(self) -> None:
        """`--base` reads the target branch, so the checkout keeps full history."""
        checkouts = [
            step for step in _ci_steps() if step.uses.startswith(CHECKOUT_ACTION)
        ]

        assert checkouts
        assert all(step.with_.get(FETCH_DEPTH) == FULL_HISTORY for step in checkouts)


@pytest.mark.unit
class TestNoGateNamesAMissingScript:
    """A replaced script is gone, and nothing still runs it."""

    @pytest.mark.parametrize("script", REPLACED_SCRIPTS)
    def test_the_replaced_script_is_deleted(self, script: str) -> None:
        """The rule's commit deleted the script it replaced.

        Args:
            script: The script's repo-relative path.
        """
        assert not (ROOT / script).exists()

    def test_every_script_make_audits_runs_exists(self) -> None:
        """Each `scripts/*.py` the `audits` recipe names is on disk."""
        named = SCRIPT_PATH.findall("\n".join(_audits_recipe()))

        assert named
        assert [path for path in named if not (ROOT / path).is_file()] == []

    def test_every_script_ci_runs_exists(self) -> None:
        """Each `scripts/*.py` a CI step runs is on disk."""
        runs = "\n".join(step.run for step in _ci_steps())
        named = SCRIPT_PATH.findall(runs)

        assert named
        assert [path for path in named if not (ROOT / path).is_file()] == []


@pytest.mark.unit
class TestTheClaudeHooksCallTheRunner:
    """`.claude/settings.json` runs `house-rules hook`, and its Stop hook gates as CI."""

    def test_each_edit_runs_the_edit_hook(self) -> None:
        """The PostToolUse hook matches every file-writing tool and runs `hook edit`."""
        groups = _hook_groups(EDIT_EVENT)

        assert [group.matcher for group in groups] == [EDIT_MATCHER]
        assert [EDIT_HOOK in command for command in _hook_commands(EDIT_EVENT)] == [
            True
        ]

    def test_the_end_of_a_turn_runs_the_stop_hook(self) -> None:
        """The Stop hook runs `hook stop`, and nothing else."""
        assert [STOP_HOOK in command for command in _hook_commands(STOP_EVENT)] == [
            True
        ]

    def test_no_hook_runs_a_script(self) -> None:
        """No hook names a file under `scripts/`; the runner holds the rules."""
        commands = _hook_commands(EDIT_EVENT) + _hook_commands(STOP_EVENT)

        assert [c for c in commands if SCRIPT_PATH.search(c)] == []

    def test_the_stop_hook_runs_the_type_gates(self) -> None:
        """`stop-also` keeps basedpyright and the isinstance audit in the Stop hook."""
        commands = _stop_also()

        assert BASEDPYRIGHT in commands
        assert any(ISINSTANCE_GATE.search(command) for command in commands)

    def test_the_stop_hook_holds_the_isinstance_ceiling_ci_holds(self) -> None:
        """The isinstance ceiling in `stop-also` is the one `make audits` and CI use.

        The old hook read the ceiling from `make/test.mk`; `stop-also` writes
        it out, so lowering it in one place and not the others fails here.
        """
        ci_runs = "\n".join(step.run for step in _ci_steps())
        ceilings = {
            "stop-also": ISINSTANCE_GATE.findall("\n".join(_stop_also())),
            "make audits": ISINSTANCE_GATE.findall("\n".join(_audits_recipe())),
            "ci.yml": ISINSTANCE_GATE.findall(ci_runs),
        }

        assert all(len(found) == 1 for found in ceilings.values()), ceilings
        assert len({found[0] for found in ceilings.values()}) == 1, ceilings
