"""The probe modules, and the two rules that keep them runnable.

A probe runs inside the child process with the *target wheel* first on
`sys.path`, which is why `probes/` may import only the standard library:
`import miri_py` there would resolve against the wheel under analysis.
That rule is what forces the constants a probe shares with the package
to be spelled a second time, so this module pins them equal — the same
arrangement `test_preset_vocabulary.py` uses for the scoring presets and
for the same reason.

Both probes were f-strings holding Python source until this phase. The
two regression tests at the end cover what that hid: a `TypeError` on
namespace packages that made MIRI-PY-036 fail wheels it had never
examined, and a failure message taken from the wrong end of a traceback
so that every failure read alike.
"""

from __future__ import annotations

import ast
import json
import subprocess
import zipfile
from pathlib import Path

import pytest

import miri_py
from miri_framework.documents import ExpectedEntry
from miri_framework.documents.installed import (
    ENTRY_TYPE_CLASS,
    ENTRY_TYPE_FUNCTION,
    ENTRY_TYPE_MODULE,
)
from miri_py.features.score.engine import CheckRegistry, OutcomeStatus, get_registry
from miri_py.features.score.engine.context import WheelContext
from miri_py.features.score.engine.implementations.execution import (
    DISCOVERY_FUNCTIONS,
    check_discovery_apis,
)
from miri_py.features.score.engine.probes import discovery_apis, runtime_warnings
from miri_py.features.score.engine.subprocess_runner import (
    REASON_EXIT_PREFIX,
    REASON_TIMED_OUT,
    SubprocessResult,
    run_probe,
)
from tests.unit.linter.checks.test_implementations import definition_of

PROBES = (discovery_apis, runtime_warnings)

#: The vendored schemas the linter validates against.
SCHEMA_DIR = Path(miri_py.__file__).parent / "schemas"

#: Modules a probe may import. Everything here ships with CPython, so
#: none of it can be shadowed by the wheel under analysis in a way that
#: matters — unlike `miri_py`, which absolutely can be.
ALLOWED_IMPORTS = frozenset(
    {
        "__future__",
        "collections",
        "contextlib",
        "functools",
        "importlib",
        "inspect",
        "json",
        "pathlib",
        "types",
        "typing",
        "warnings",
    }
)


@pytest.fixture
def registry() -> CheckRegistry:
    """The vendored check registry."""
    return get_registry()


def _imported_roots(module) -> set[str]:
    """Top-level module names a probe imports."""
    tree = ast.parse(Path(module.__file__).read_text())
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            roots.add(node.module.split(".")[0])
    return roots


class TestProbeContract:
    """The rules that let a probe run in the child at all."""

    @pytest.mark.parametrize("probe", PROBES, ids=lambda m: m.__name__)
    def test_imports_standard_library_only(self, probe) -> None:
        """A probe importing `miri_py` would resolve against the wheel."""
        assert _imported_roots(probe) <= ALLOWED_IMPORTS

    @pytest.mark.parametrize("probe", PROBES, ids=lambda m: m.__name__)
    def test_defines_main(self, probe) -> None:
        """`run_probe` calls `main` in the child; nothing else is entry."""
        assert callable(probe.main)

    @pytest.mark.parametrize("probe", PROBES, ids=lambda m: m.__name__)
    def test_no_import_time_work(self, probe) -> None:
        """Only definitions and constants at module level.

        The probe source is exec'd in the child before `main` is called,
        and it is imported in-process here; a top-level statement would
        run in both places.
        """
        tree = ast.parse(Path(probe.__file__).read_text())
        executable = [
            node
            for node in tree.body
            if not isinstance(
                node,
                ast.Import
                | ast.ImportFrom
                | ast.FunctionDef
                | ast.ClassDef
                | ast.Assign
                | ast.AnnAssign
                | ast.Expr,  # the docstring
            )
        ]
        assert executable == []


class TestSpelledTwice:
    """Constants the stdlib-only rule forces a probe to repeat."""

    def test_the_probe_reads_the_fields_the_check_writes(self) -> None:
        """One side is a Pydantic model and the probe can't import it."""
        assert discovery_apis.SentEntry._fields == tuple(ExpectedEntry.model_fields)

    def test_entry_types_are_the_schema_vocabulary(self) -> None:
        """`type` is a closed enum in sdk-manifest-v1.json."""
        schema = json.loads((SCHEMA_DIR / "sdk-manifest-v1.json").read_text())
        declared = schema["definitions"]["api_component"]["properties"]["type"]["enum"]
        assert {ENTRY_TYPE_FUNCTION, ENTRY_TYPE_CLASS, ENTRY_TYPE_MODULE} <= set(
            declared
        )

    def test_inspected_discovery_functions_are_required_ones(self) -> None:
        """The two whose results are checked must be in the required set."""
        assert discovery_apis.FUNCTION_GET_AGENT_METADATA in DISCOVERY_FUNCTIONS
        assert discovery_apis.FUNCTION_LIST_EXAMPLES in DISCOVERY_FUNCTIONS


class TestFailureReason:
    """`SubprocessResult.failure_reason` reads a traceback's last line."""

    def test_takes_the_exception_not_the_bootstrap_frames(self) -> None:
        """The useful line of a traceback is the last one.

        Two callers took `stderr[:200]`, which is entirely bootstrap
        frames — identical for every failure — so a probe crash reported
        the same sentence whatever had gone wrong.
        """
        stderr = (
            "Traceback (most recent call last):\n"
            '  File "<string>", line 20, in <module>\n'
            '    exec(compile(_payload, "<miri-exec>", "exec"), _globals)\n'
            '  File "<miri-exec>", line 65, in <module>\n'
            "TypeError: argument should be a str, not 'NoneType'"
        )
        result = SubprocessResult(
            returncode=1, stdout="", stderr=stderr, timed_out=False
        )
        assert result.failure_reason.startswith("TypeError:")

    def test_timeout_names_itself(self) -> None:
        """A killed child leaves no traceback to read."""
        result = SubprocessResult(returncode=-1, stdout="", stderr="", timed_out=True)
        assert result.failure_reason == REASON_TIMED_OUT

    def test_silent_failure_falls_back_to_the_exit_code(self) -> None:
        """With no stderr, the exit code is all that is known."""
        result = SubprocessResult(returncode=3, stdout="", stderr="", timed_out=False)
        assert result.failure_reason == f"{REASON_EXIT_PREFIX}3"


class TestFromCompleted:
    """A child that ended by itself, read off its finished process."""

    @pytest.mark.parametrize(("exit_code", "ok"), [(0, True), (3, False)])
    def test_the_streams_and_the_exit_code_keep_their_places(
        self, exit_code: int, ok: bool
    ) -> None:
        """Output, errors and exit code each land in their own field.

        Args:
            exit_code: What the child exited with.
            ok: Whether that is a success.
        """
        result = SubprocessResult.from_completed(
            subprocess.CompletedProcess(["x"], exit_code, stdout="out", stderr="err")
        )

        assert result == SubprocessResult(
            returncode=exit_code, stdout="out", stderr="err", timed_out=False
        )
        assert result.ok is ok


def _namespace_package_wheel(tmp_path: Path) -> Path:
    """A wheel whose top-level name is a PEP 420 namespace package.

    `acme/` carries no `__init__.py`, so `acme.__file__` is None in the
    child — which is the whole point of the fixture.
    """
    root = tmp_path / "build"
    (root / "acme" / "product").mkdir(parents=True)
    (root / "acme" / "product" / "__init__.py").write_text(
        "def get_agent_metadata():\n    return {}\n\n\n"
        "def list_examples():\n    return []\n"
    )
    dist_info = root / "acme_product-1.0.0.dist-info"
    dist_info.mkdir()
    (dist_info / "METADATA").write_text(
        "Metadata-Version: 2.1\nName: acme-product\nVersion: 1.0.0\n"
    )
    (dist_info / "WHEEL").write_text(
        "Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\n"
    )
    (dist_info / "top_level.txt").write_text("acme\n")
    wheel = tmp_path / "acme_product-1.0.0-py3-none-any.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        for path in sorted(root.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(root).as_posix())
    return wheel


class TestNamespacePackage:
    """MIRI-PY-036 against a wheel whose top-level name has no `__file__`."""

    def test_probe_survives_and_reports_the_real_finding(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """`Path(package.__file__)` raised before the check ran.

        The probe died with a TypeError, so 036 answered "discovery probe
        failed" for every namespace-package wheel — a verdict about our
        probe reported as a verdict about the wheel.
        """
        wheel = _namespace_package_wheel(tmp_path)
        outcome = check_discovery_apis(
            WheelContext(wheel, execution_allowed=True),
            registry.get("MIRI-PY-036"),
        )
        assert outcome.status is OutcomeStatus.FAILED
        message = " ".join(v.message for v in outcome.violations)
        assert "probe failed" not in message
        assert "missing or not callable" in message


class TestALargeIndex:
    """MIRI-PY-036 hands its probe the index in a file."""

    def test_an_index_past_the_argument_limit_is_checked(self, tmp_path: Path) -> None:
        """Linux stops one argument at 128 KB, and an index can be longer.

        Args:
            tmp_path: Where the wheel is built.
        """
        wheel = tmp_path / "demo-1.0.0-py3-none-any.whl"
        absent = {f"absent_{at}_{'x' * 90}": {"type": "function"} for at in range(2000)}
        with zipfile.ZipFile(wheel, "w") as archive:
            archive.writestr("demo/__init__.py", "")
            archive.writestr(
                "demo/agent-metadata/sdk-manifest.json",
                json.dumps({"api_index": absent}),
            )
            archive.writestr(
                "demo-1.0.0.dist-info/METADATA",
                "Metadata-Version: 2.1\nName: demo\nVersion: 1.0.0\n",
            )
        outcome = check_discovery_apis(
            WheelContext(wheel, execution_allowed=True),
            definition_of(check_discovery_apis),
        )
        message = " ".join(v.message for v in outcome.violations)
        assert "probe failed" not in message
        assert message.count("does not resolve") == len(absent)


class TestRunProbe:
    """Arguments reach `main` without being interpolated into source."""

    def test_arguments_arrive_as_json(self, tmp_path: Path) -> None:
        """No f-string, so nothing in the wheel can be spelled into code."""
        result = run_probe(runtime_warnings, tmp_path, [["no_such_root.thing"]])
        assert result.ok, result.stderr
        assert json.loads(result.stdout) == [
            ["no_such_root.thing", runtime_warnings.DETAIL_NO_MODULE_PREFIX]
        ]

    def test_attribute_walk_failure_is_distinguished(self, tmp_path: Path) -> None:
        """An importable prefix with a missing attribute is its own reason.

        `acme/` with no `__init__.py` imports as a PEP 420 namespace
        package, so the prefix resolves and the *attribute* is what is
        absent -- a different finding from "nothing imports".
        """
        (tmp_path / "acme").mkdir()
        result = run_probe(runtime_warnings, tmp_path, [["acme.nonexistent"]])
        assert result.ok, result.stderr
        ((_, reason),) = json.loads(result.stdout)
        assert reason.startswith(runtime_warnings.DETAIL_UNRESOLVABLE_PREFIX)
        assert reason != runtime_warnings.DETAIL_NO_MODULE_PREFIX
