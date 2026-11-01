"""The hooks we publish must name commands that exist.

`.pre-commit-hooks.yaml` is a contract with other repositories: they
pin a `rev` and pre-commit installs this package into an isolated
virtualenv. A hook naming a command that does not exist, or passing a
flag the command dropped, fails in *their* repository — where we never
see it, and where the failure looks like our tool being broken.

This is the defect class `tests/unit/test_make_targets.py` guards for
make: a recipe is only as good as the binary it names, and nothing
related the two. Here the same gap runs one repository further away.

The manifest is also where the two-engine split is encoded. A hook moved
onto the wrong stage — wheel verification on `pre-commit` — would make
every commit build a wheel, which is how a gate gets switched off. The
stage assertions are deliberate, not incidental.
"""

from __future__ import annotations

import shlex
from pathlib import Path
from typing import Any, Final

import pytest
import yaml
from click.testing import CliRunner

from miri_py.cli.main import miri

#: Repository root, from this file rather than the working directory.
ROOT: Final[Path] = Path(__file__).resolve().parents[3]

MANIFEST: Final[Path] = ROOT / ".pre-commit-hooks.yaml"

#: The fast source-level hook, and the slow artifact-level one.
VALIDATE_HOOK: Final[str] = "miri-validate"
WHEEL_HOOK: Final[str] = "miri-verify-wheel"

#: Building a wheel on every commit is how a hook gets disabled.
COMMIT_STAGE: Final[str] = "pre-commit"
PUSH_STAGE: Final[str] = "pre-push"


def _hooks() -> dict[str, dict[str, Any]]:
    """The published manifest, keyed by hook id.

    Returns:
        Each hook's definition.
    """
    loaded = yaml.safe_load(MANIFEST.read_text())
    return {hook["id"]: hook for hook in loaded}


@pytest.mark.unit
class TestEveryHookNamesARealCommand:
    """A hook entry is a command line; it has to resolve."""

    def test_the_manifest_exists(self) -> None:
        """Without this file nobody can consume us as a hook at all."""
        assert MANIFEST.is_file(), f"{MANIFEST} is missing"

    @pytest.mark.parametrize("hook_id", [VALIDATE_HOOK, WHEEL_HOOK])
    def test_the_entry_resolves_to_a_registered_command(self, hook_id: str) -> None:
        """`entry: miri <command> ...` — the command must be registered."""
        entry = shlex.split(_hooks()[hook_id]["entry"])

        assert entry[0] == "miri", f"{hook_id} does not invoke miri: {entry}"
        assert entry[1] in miri.commands, (
            f"{hook_id} runs `{' '.join(entry)}`, but `{entry[1]}` is not a "
            f"registered command — this fails in the consumer's repository"
        )

    @pytest.mark.parametrize("hook_id", [VALIDATE_HOOK, WHEEL_HOOK])
    def test_the_entry_is_accepted_by_that_command(self, hook_id: str) -> None:
        """Flags rot. `--verify` outliving its option would exit 2 here.

        Asserted through `--help` on the subcommand rather than by
        running it, because running means building a wheel.
        """
        entry = shlex.split(_hooks()[hook_id]["entry"])
        flags = [token for token in entry[2:] if token.startswith("--")]

        rendered = CliRunner().invoke(miri, [entry[1], "--help"]).output

        unknown = [flag for flag in flags if flag not in rendered]
        assert (
            not unknown
        ), f"{hook_id} passes flags `{entry[1]}` does not take: {unknown}"


@pytest.mark.unit
class TestTheStagesEncodeTheSplit:
    """Fast source check on commit; slow artifact check on push."""

    def test_the_source_check_runs_on_commit(self) -> None:
        """It is the only one cheap enough to."""
        assert _hooks()[VALIDATE_HOOK]["stages"] == [COMMIT_STAGE]

    def test_wheel_verification_does_not_run_on_commit(self) -> None:
        """Building per commit is how a gate gets switched off.

        Asserted as an exclusion rather than an equality so moving it to
        `manual` stays allowed — what must not happen is `pre-commit`.
        """
        stages = _hooks()[WHEEL_HOOK]["stages"]

        assert COMMIT_STAGE not in stages, (
            "wheel verification is on the commit stage; it builds a wheel, "
            "and a hook that slow gets disabled rather than fixed"
        )
        assert PUSH_STAGE in stages, f"{WHEEL_HOOK} never runs: {stages}"


@pytest.mark.unit
class TestTheSourceHookDoesNotOverclaim:
    """`miri validate` does not run the checks engine."""

    def test_its_description_does_not_promise_conformance(self) -> None:
        """The engine reads a wheel archive; source has no wheel.

        A consumer who reads a green commit hook as a conforming wheel
        has been misled by us, so the description has to say which
        question it answers.
        """
        description = _hooks()[VALIDATE_HOOK]["description"].lower()

        assert "conformance" in description, (
            "the description must say what it does NOT assess; otherwise a "
            "passing hook reads as a passing wheel"
        )
