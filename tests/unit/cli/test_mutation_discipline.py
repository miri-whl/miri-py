"""Mutation and process discipline (MIRI-CLI-005/007/012/013/039).

These checks are about what happens around the answer rather than in it:
whether a failure is legible, whether a preview can be trusted, whether
two identical runs agree, and whether the tool behaves when it is not
attached to a terminal.

Several are verified through a real subprocess rather than click's
`CliRunner`. The runner shares the parent process, so it cannot show what
a redirected stream actually receives — and "what lands on a pipe" is
precisely the property these checks describe.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
from click.testing import CliRunner

from miri_framework.cli.output import EXIT_CONFLICT
from miri_py.cli.main import miri

#: These exercise the real product end to end: scoring a built wheel
#: with every vendored check, or spawning the CLI as a child process.
#: They are integration tests that happened to live under `unit/`, and
#: seven such files were 112 seconds of a 134-second "unit" run while
#: the other ~2,900 tests took 22. Marked `slow` so the fast gate
#: skips them; CI runs the whole suite with no marker filter, so
#: nothing loses coverage.
pytestmark = [pytest.mark.slow]


# Commands `--describe` marks mutating; every one must offer a preview.
# `upgrade-metadata` left the list in 0.12.0: it is a deprecated stub that
# writes nothing, so marking it mutating overstated it.
MUTATING_COMMANDS = ("init", "generate", "build")


@pytest.fixture()
def runner():
    return CliRunner(mix_stderr=False)


@pytest.fixture()
def sample_project(tmp_path: Path) -> Path:
    """A minimal installable project to generate and build against.

    Args:
        tmp_path: pytest's per-test temporary directory.

    Returns:
        The project root.
    """
    project = tmp_path / "proj"
    (project / "mypkg").mkdir(parents=True)
    (project / "pyproject.toml").write_text(
        '[project]\nname = "mypkg"\nversion = "0.1.0"\ndescription = "t"\n'
    )
    (project / "mypkg" / "__init__.py").write_text(
        'def hello(name: str) -> str:\n    """Greet."""\n    return f"hi {name}"\n'
    )
    examples = project / "mypkg" / "examples"
    examples.mkdir()
    (examples / "quickstart.py").write_text(
        '"""Quickstart: call the package once and print what came back."""\n\n\ndef main() -> None:\n    """Run the example."""\n    print("ok")\n\n\nif __name__ == "__main__":\n    main()\n'
    )
    return project


def _run(*argv: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
    """Invoke the CLI as a real subprocess with both streams redirected.

    Args:
        *argv: Arguments after `miri`.
        cwd: Working directory for the run.

    Returns:
        The completed process.
    """
    return subprocess.run(
        [sys.executable, "-m", "miri_py.cli.main", *argv],
        capture_output=True,
        text=True,
        cwd=cwd,
    )


class TestStructuredErrors:
    """MIRI-CLI-013: a failure is a payload, not prose."""

    @pytest.mark.conformance("MIRI-CLI-013")
    def test_a_bad_enum_value_is_rejected_not_coerced(self, runner):
        """A value outside a documented set fails rather than being accepted.

        The check names this clause first for a reason: without it a CLI
        that never rejects anything passes every other clause by never
        failing, and its callers cannot tell a real answer from a
        silently coerced one.
        """
        result = runner.invoke(miri, ["consume", "miri_py", "--task", "9.9", "--json"])
        assert result.exit_code != 0

    @pytest.mark.conformance("MIRI-CLI-013")
    def test_an_unimplemented_surface_answers_with_a_code(self, runner, tmp_path):
        """A stub reports NOT_IMPLEMENTED, never an empty success."""
        result = runner.invoke(miri, ["upgrade-metadata", str(tmp_path), "--json"])
        payload = json.loads(result.stdout)
        assert payload["ok"] is False
        assert payload["error"]["code"] == "NOT_IMPLEMENTED"
        assert result.exit_code != 0

    @pytest.mark.conformance("MIRI-CLI-013")
    def test_a_missing_path_answers_with_a_code(self, runner, tmp_path):
        """A path that cannot exist is answered, not accepted."""
        result = runner.invoke(miri, ["score", str(tmp_path / "nope.whl"), "--json"])
        assert result.exit_code != 0
        if result.stdout.strip():
            payload = json.loads(result.stdout)
            assert payload["ok"] is False
            assert payload["error"]["code"]

    @pytest.mark.conformance("MIRI-CLI-013")
    def test_every_error_code_is_documented(self):
        """A code that appears nowhere in the contract cannot be branched on."""
        from miri_framework.cli.output import ErrorCode

        readme = Path("README.md").read_text()
        undocumented = [code.value for code in ErrorCode if code.value not in readme]
        assert (
            undocumented == []
        ), f"error codes missing from the README table: {undocumented}"


class TestDryRun:
    """MIRI-CLI-039: a preview that can be trusted."""

    @pytest.mark.conformance("MIRI-CLI-039")
    def test_every_mutating_command_offers_a_preview(self, runner):
        """A command marked mutating in --describe accepts --dry-run."""
        described = json.loads(runner.invoke(miri, ["--describe"]).stdout)
        by_name = {command["name"]: command for command in described["commands"]}

        missing = []
        for name in MUTATING_COMMANDS:
            command = by_name[name]
            assert command["mutating"] is True, f"{name} is not marked mutating"
            if "--dry-run" not in {flag["name"] for flag in command["flags"]}:
                missing.append(name)
        assert missing == [], f"mutating commands with no --dry-run: {missing}"

    @pytest.mark.conformance("MIRI-CLI-039")
    def test_generate_dry_run_changes_nothing(self, runner, sample_project):
        """Running the preview leaves the tree exactly as it was."""
        before = sorted(str(p) for p in sample_project.rglob("*"))
        result = runner.invoke(
            miri, ["generate", str(sample_project), "--dry-run", "--json"]
        )
        payload = json.loads(result.stdout)

        assert payload["dry_run"] is True
        assert payload["planned"], "a preview that plans nothing is not a preview"
        assert payload["written"] == []
        assert sorted(str(p) for p in sample_project.rglob("*")) == before

    @pytest.mark.conformance("MIRI-CLI-039")
    def test_the_preview_and_the_run_agree(self, runner, sample_project):
        """Everything the plan names is written, and nothing else is.

        Both arms of the check at once: a dry run that promises work the
        real run skips is as wrong as a real run that does work the dry
        run never mentioned.
        """
        planned = json.loads(
            runner.invoke(
                miri, ["generate", str(sample_project), "--dry-run", "--json"]
            ).stdout
        )["planned"]
        expected = {Path(entry["path"]) for entry in planned}

        before = {p for p in sample_project.rglob("*") if p.is_file()}
        runner.invoke(miri, ["generate", str(sample_project), "--json"])
        after = {p for p in sample_project.rglob("*") if p.is_file()}

        unwritten = {path for path in expected if not path.exists()}
        assert unwritten == set(), f"planned but never written: {unwritten}"

        unplanned = {path for path in after - before if path not in expected}
        assert unplanned == set(), f"written but never planned: {unplanned}"

    @pytest.mark.conformance("MIRI-CLI-039")
    def test_build_dry_run_names_the_command_it_would_run(self, runner, sample_project):
        """The preview reports the exact invocation, and builds nothing."""
        result = runner.invoke(
            miri,
            ["build", "--project-path", str(sample_project), "--dry-run", "--json"],
        )
        payload = json.loads(result.stdout)

        assert payload["dry_run"] is True
        assert payload["plan"]["build_command"][-2:] == [
            "--outdir",
            str(sample_project / "dist"),
        ]
        assert payload["artifacts"] == []
        assert not (sample_project / "dist").exists()

    @pytest.mark.conformance("MIRI-CLI-039")
    def test_the_preview_shares_the_planner(self):
        """The plan comes from the generator, not from a second listing.

        The check's last clause is about construction, not behaviour: two
        implementations of the same sequence diverge eventually, so the
        preview and the run must read one. `GenerateJob` makes the plan
        once and the run executes that plan, so this fails if the job
        lists documents itself or runs anything but the plan it made.
        """
        from miri_py.features.generate import service as generate_module
        from miri_py.features.generate.engine.generator import MetadataGenerator

        assert hasattr(MetadataGenerator, "plan_metadata")
        source = Path(generate_module.__file__).read_text()
        assert source.count("plan_metadata(") == 1
        assert "execute_plan(" in source
        # The old copy re-listed each generator call by name; the job
        # names none of them.
        assert "generate_sdk_manifest" not in source
        assert "generate_lifecycle" not in source


class TestDeterministicOrdering:
    """MIRI-CLI-012: same inputs, same order."""

    @pytest.mark.conformance("MIRI-CLI-012")
    def test_repeated_runs_emit_identical_order(self, runner):
        """Two invocations agree element for element."""
        for argv in (
            ["--describe"],
            ["changelog", "--json"],
        ):
            first = json.loads(runner.invoke(miri, argv).stdout)
            second = json.loads(runner.invoke(miri, argv).stdout)
            assert first == second, f"{argv} is not order-stable"

    @pytest.mark.conformance("MIRI-CLI-012")
    def test_ordering_does_not_track_the_locale(self, sample_project):
        """Collation settings do not reorder output.

        The check names LC_ALL and LC_COLLATE explicitly: sorting through
        the locale makes a caller's environment part of the contract.
        """
        import os

        environment = dict(os.environ)
        first = subprocess.run(
            [sys.executable, "-m", "miri_py.cli.main", "changelog", "--json"],
            capture_output=True,
            text=True,
            env={**environment, "LC_ALL": "C"},
        ).stdout
        second = subprocess.run(
            [sys.executable, "-m", "miri_py.cli.main", "changelog", "--json"],
            capture_output=True,
            text=True,
            env={**environment, "LC_ALL": "en_US.UTF-8"},
        ).stdout
        assert json.loads(first) == json.loads(second)


class TestTerminalDiscipline:
    """MIRI-CLI-005/007: behaving when nothing is watching."""

    @pytest.mark.conformance("MIRI-CLI-005")
    def test_no_escape_bytes_reach_a_redirected_stream(self):
        """Piped output carries no SGR colour or cursor movement."""
        for argv in (["version"], ["--describe"], ["changelog"]):
            completed = _run(*argv)
            assert "\x1b" not in completed.stdout, f"{argv} coloured a pipe"
            assert "\x1b" not in completed.stderr, f"{argv} coloured stderr"

    @pytest.mark.conformance("MIRI-CLI-007")
    def test_a_closed_pipe_is_not_a_crash(self):
        """`miri --describe | head -1` leaves no traceback behind.

        A plain SIGPIPE death is acceptable; a Python traceback on stderr
        is not, because it tells a caller something went wrong when
        nothing did.
        """
        producer = subprocess.Popen(
            [sys.executable, "-m", "miri_py.cli.main", "--describe"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        consumer = subprocess.Popen(
            ["head", "-1"], stdin=producer.stdout, stdout=subprocess.PIPE
        )
        assert producer.stdout is not None
        producer.stdout.close()
        consumer.communicate()
        _, stderr = producer.communicate()

        text = stderr.decode(errors="replace")
        assert "Traceback" not in text, f"closed pipe produced a traceback: {text}"
        assert "BrokenPipeError" not in text


class TestSafeRetries:
    """MIRI-CLI-042: a mutation that can be repeated safely."""

    @pytest.mark.conformance("MIRI-CLI-042")
    def test_every_mutating_command_offers_a_version_guard(self, runner):
        """A mutating command accepts an optimistic-lock guard."""
        described = json.loads(runner.invoke(miri, ["--describe"]).stdout)
        by_name = {command["name"]: command for command in described["commands"]}

        missing = [
            name
            for name in MUTATING_COMMANDS
            if "--expected-version"
            not in {flag["name"] for flag in by_name[name]["flags"]}
        ]
        assert missing == [], f"mutating commands with no version guard: {missing}"

    @pytest.mark.conformance("MIRI-CLI-042")
    def test_a_stale_expectation_is_refused(self, runner, sample_project):
        """A guard that no longer holds stops the write and says so."""
        runner.invoke(miri, ["generate", str(sample_project), "--json"])

        result = runner.invoke(
            miri,
            ["generate", str(sample_project), "--expected-version", "9.9.9", "--json"],
        )
        payload = json.loads(result.stdout)

        assert payload["ok"] is False
        assert payload["error"]["code"] == "CONFLICT"
        assert payload["error"]["retryable"] is False
        # A conflict is not a failure: the caller re-reads and retries,
        # which is a different action from fixing something.
        assert result.exit_code == EXIT_CONFLICT

    @pytest.mark.conformance("MIRI-CLI-042")
    def test_a_current_expectation_proceeds(self, runner, sample_project):
        """The guard is a lock, not a blanket refusal."""
        runner.invoke(miri, ["generate", str(sample_project), "--json"])

        result = runner.invoke(
            miri,
            ["generate", str(sample_project), "--expected-version", "0.1.0", "--json"],
        )
        assert json.loads(result.stdout)["ok"] is True

    @pytest.mark.conformance("MIRI-CLI-042")
    def test_a_first_run_is_never_a_conflict(self, runner, sample_project):
        """With nothing on disk there is nothing to have changed."""
        result = runner.invoke(
            miri,
            ["generate", str(sample_project), "--expected-version", "9.9.9", "--json"],
        )
        assert json.loads(result.stdout)["ok"] is True

    @pytest.mark.conformance("MIRI-CLI-042")
    def test_repeating_a_generate_is_idempotent(self, runner, sample_project):
        """Running the same generate twice yields one set of documents.

        The check's behavioural clause is about an identical create
        producing two resources. Metadata generation is a rewrite rather
        than a create, so the property to hold is that the second run
        leaves the same file set — only the `generated_at` stamps move,
        which they must (MIRI-PY-011 requires build-time freshness).
        """
        runner.invoke(miri, ["generate", str(sample_project), "--json"])
        first = {p for p in sample_project.rglob("*") if p.is_file()}
        runner.invoke(miri, ["generate", str(sample_project), "--json"])
        second = {p for p in sample_project.rglob("*") if p.is_file()}

        assert first == second


class TestGracefulCancellation:
    """MIRI-CLI-043: an interrupt does not corrupt what it interrupts."""

    @pytest.mark.conformance("MIRI-CLI-043")
    def test_metadata_is_written_atomically(self, tmp_path):
        """Static evidence: writes go to a temporary and are renamed.

        The check names in-place rewriting (open, truncate, write) as
        evidence that any interrupt window corrupts. `os.replace` closes
        the window — a reader sees the old file or the new one.

        Located through the function rather than by module path. This
        test used to read `generator.__file__`, which made it a test of
        where the writer lives: moving it to `generation/atomic.py`
        failed the conformance check without anything about the
        behaviour changing. `getsourcefile` follows the function.
        """
        import inspect

        from miri_py.features.generate.engine.generation.atomic import (
            atomic_write_json,
            atomic_write_text,
        )

        writer_module = inspect.getsourcefile(atomic_write_text)
        assert writer_module is not None
        source = Path(writer_module).read_text()
        assert "os.replace" in source
        assert inspect.getsourcefile(atomic_write_json) == writer_module

        # No write path may bypass the helper: every module that writes a
        # generated document must go through it, so none of them may call
        # `.write_text(` directly.
        generation = Path(writer_module).parent
        for module in sorted(generation.glob("*.py")):
            if module.name == "atomic.py":
                continue
            assert (
                ".write_text(" not in module.read_text()
            ), f"{module.name} writes without the atomic helper"
        assert "json.dump(" not in source

    @pytest.mark.conformance("MIRI-CLI-043")
    def test_an_interrupt_leaves_the_original_intact(self, tmp_path):
        """A cancelled write neither truncates the target nor leaves residue."""
        from unittest.mock import patch

        from miri_py.features.generate.engine.generation.atomic import atomic_write_text

        target = tmp_path / "lifecycle.json"
        target.write_text('{"original": true}')

        with patch("os.fsync", side_effect=KeyboardInterrupt("ctrl-c")):
            with pytest.raises(KeyboardInterrupt):
                atomic_write_text(target, '{"replacement": "much longer content"}')

        assert target.read_text() == '{"original": true}'
        residue = [p.name for p in tmp_path.iterdir() if p.name != "lifecycle.json"]
        assert residue == [], f"interrupt left residue that blocks re-runs: {residue}"

    @pytest.mark.conformance("MIRI-CLI-043")
    def test_a_rerun_after_an_interrupt_succeeds(self, tmp_path):
        """Leftovers from a cancelled run do not change the next one."""
        from unittest.mock import patch

        from miri_py.features.generate.engine.generation.atomic import atomic_write_text

        target = tmp_path / "doc.json"
        target.write_text("{}")
        with patch("os.fsync", side_effect=KeyboardInterrupt("ctrl-c")):
            with pytest.raises(KeyboardInterrupt):
                atomic_write_text(target, '{"a": 1}')

        atomic_write_text(target, '{"a": 1}')
        assert target.read_text() == '{"a": 1}'


class TestMachineStreamPurity:
    """MIRI-CLI-011, re-checked where it actually broke.

    The first version of this sweep exercised only `--dry-run`, so it
    never saw the generator's progress `print()` calls land on stdout
    during a real run. Machine mode is checked here against commands that
    genuinely mutate.
    """

    @pytest.mark.conformance("MIRI-CLI-011")
    def test_a_real_mutation_keeps_stdout_pure(self, sample_project):
        """`generate --json` emits one JSON document and nothing else."""
        completed = _run("generate", str(sample_project), "--json")
        payload = json.loads(completed.stdout)
        assert payload["ok"] is True
        assert "\x1b" not in completed.stdout

    @pytest.mark.conformance("MIRI-CLI-011")
    def test_diagnostics_go_to_stderr(self, sample_project):
        """Progress chatter is diagnostics; it belongs on the other stream."""
        completed = _run("generate", str(sample_project), "--json")
        assert completed.stderr.strip(), (
            "the generator reports progress; if stdout is clean and stderr "
            "is empty the output went nowhere, which is a different bug"
        )
