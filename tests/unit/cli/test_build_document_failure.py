"""One tree, two commands, one verdict.

`generate_all_metadata` catches each writer and RETURNS a per-document
verdict rather than raising. `miri generate` reads that with
`all(results.values())`; `miri build` only caught exceptions, so a
document that failed to write was invisible to it.

Reported as miri-py #44 against the v0.8.0 release, measured on the
reporter's own SDK: `lifecycle.json` failed, the wheel shipped without
it, exit 0. Reproduced here on a package whose `usage-patterns.json`
cannot be generated, where `miri generate --json` answered
`GENERATION_FAILED` with exit 1 and `miri build --json` answered
`ok: true` with exit 0 and an artifact.

A verdict that depends on which command asked is not a verdict. The
envelope assertions matter as much as the exit codes: a `--json` caller
that gets exit 1 and nothing parseable on stdout cannot tell a failed
build from a crashed one, and the first fix here did exactly that.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Final

import pytest
from click.testing import CliRunner

from miri_py.cli.main import miri

#: A package with no `examples/`, so usage-patterns generation refuses
#: rather than writing a document the usage-patterns check would fail.
PYPROJECT: Final[str] = """[build-system]
requires = ["setuptools>=69"]
build-backend = "setuptools.build_meta"

[project]
name = "nopatterns"
version = "1.0.0"
description = "Has no examples, so usage-patterns cannot be generated."
requires-python = ">=3.11"

[tool.setuptools]
package-dir = {"" = "src"}
packages = ["nopatterns"]
"""

SOURCE: Final[str] = '''"""Pkg."""

__all__ = ["sync"]


def sync(x: int) -> int:
    """Echo.

    Args:
        x: In.

    Returns:
        Out.
    """
    return x
'''


@pytest.fixture(name="project")
def _project(tmp_path: Path) -> Path:
    """A project whose metadata generation partly fails.

    Args:
        tmp_path: The test's directory.

    Returns:
        The project root.
    """
    (tmp_path / "src" / "nopatterns").mkdir(parents=True)
    (tmp_path / "pyproject.toml").write_text(PYPROJECT)
    (tmp_path / "src" / "nopatterns" / "__init__.py").write_text(SOURCE)
    return tmp_path


def _envelope(output: str) -> dict:
    """The machine envelope a `--json` run printed.

    Args:
        output: Captured stdout.

    Returns:
        The parsed envelope.

    Raises:
        AssertionError: When stdout holds nothing parseable, which is
            itself the defect this file guards against.
    """
    try:
        return json.loads(output)
    except json.JSONDecodeError as error:
        raise AssertionError(
            f"--json printed nothing parseable: {output[:200]!r}"
        ) from error


@pytest.mark.unit
@pytest.mark.slow
class TestBuildFailsWhenADocumentFails:
    """#44: the build cannot ship metadata it failed to write."""

    def test_the_build_exits_nonzero(self, project: Path) -> None:
        """This exited 0 and reported an artifact."""
        result = CliRunner().invoke(miri, ["build", "--project-path", str(project)])

        assert result.exit_code == 1, result.output

    def test_the_wheel_is_still_written(self, project: Path) -> None:
        """The wheel is kept, and the run still fails.

        This test first asserted the opposite, on the reasoning that a
        wheel shipping incomplete metadata should not exist. An
        existing contract test disagreed and was right: the guide
        promises a wheel after a failed verify so a maintainer can open
        and score it, and `--output-dir` is quoted in a report recipe
        that would otherwise point at nothing.

        The harm in #44 was never that the wheel existed. It was that
        the run said `ok: true`. So the failure is reported after the
        build rather than instead of it, which also lets `--verify`
        name the MUST that the missing document causes.
        """
        result = CliRunner().invoke(miri, ["build", "--project-path", str(project)])

        assert result.exit_code == 1, result.output
        assert list((project / "dist").glob("*.whl")), "nothing left to inspect"

    def test_the_failing_document_is_named(self, project: Path) -> None:
        """ "Generation failed" sends a reader to look at five files."""
        result = CliRunner().invoke(miri, ["build", "--project-path", str(project)])

        assert "usage-patterns.json" in result.output, result.output


@pytest.mark.unit
@pytest.mark.slow
class TestTheTwoCommandsAgree:
    """The invariant behind #44, asserted as an invariant."""

    def test_build_and_generate_reach_the_same_verdict(self, project: Path) -> None:
        """Neither exit code may depend on which command asked."""
        runner = CliRunner()

        generated = runner.invoke(miri, ["--json", "generate", str(project)])
        built = runner.invoke(miri, ["--json", "build", "--project-path", str(project)])

        assert generated.exit_code == built.exit_code == 1

    def test_both_emit_a_parseable_envelope(self, project: Path) -> None:
        """`--json` owes the caller an envelope on every exit.

        The first fix for #44 exited 1 and printed only Rich markup, so
        a pipeline could see the failure but not read it.

        Streams are kept apart, because the machine channel is stdout
        alone: the generator narrates progress on stderr, and a reader
        that merges them cannot parse either. The first version of this
        test merged them and failed on the narration, which is exactly
        the mistake a consumer would make.
        """
        runner = CliRunner(mix_stderr=False)

        generated = _envelope(
            runner.invoke(miri, ["--json", "generate", str(project)]).stdout
        )
        built = _envelope(
            runner.invoke(
                miri, ["--json", "build", "--project-path", str(project)]
            ).stdout
        )

        assert generated["ok"] is False
        assert built["ok"] is False
        assert built["error"]["code"] == generated["error"]["code"]

    def test_the_machine_channel_carries_only_the_envelope(self, project: Path) -> None:
        """Nothing but JSON on stdout under `--json`.

        The narration is useful and belongs on stderr. A single stray
        line on stdout makes the envelope unparseable, and the failure
        a consumer sees is a JSON error rather than the build error.
        """
        result = CliRunner(mix_stderr=False).invoke(
            miri, ["--json", "build", "--project-path", str(project)]
        )

        assert json.loads(result.stdout)["ok"] is False
