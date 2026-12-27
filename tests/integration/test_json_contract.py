"""Every command's `--json` answer, recorded, so a refactor cannot change it.

Phase 0.12.0 moves each command's work out of its Click function and into
a service layer that the CLI and an MCP server will both call (the MCP
readiness audit, finding F8). The machine-output tests check each
answer's shape and none of its values, so a move that changed a field's
value would pass them. These recordings are the guard: each command runs
on a fixed project and wheel, and its answer must equal the recording.

Two modes, because not every answer is a property of the code alone:

* **exact**: the whole document, after masking what legitimately varies
  between runs and machines (the temporary folder, timestamps, durations,
  the package's own version, the interpreter).
* **shape**: the top-level fields and their types. For `doctor`, which
  reports this machine; `analyze-code`, which reports whichever outside
  tools are installed; and `check-update`, which asks the network.

A deliberate change is re-recorded, and the diff is part of review:

    MIRI_RECORD_JSON_CONTRACT=1 poetry run pytest tests/integration/test_json_contract.py
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from enum import StrEnum
from pathlib import Path
from typing import Final

import pytest
from pydantic import BaseModel, ConfigDict, Field

from miri_py._version import package_version
from tests.support.wheels import build_sample_wheel

pytestmark = [pytest.mark.integration, pytest.mark.slow]

REPO_ROOT: Final[Path] = Path(__file__).resolve().parents[2]
RECORDINGS: Final[Path] = REPO_ROOT / "tests" / "fixtures" / "json_contract"
RECORD_ENV: Final[str] = "MIRI_RECORD_JSON_CONTRACT"
COMMAND_TIMEOUT_SECONDS: Final[int] = 600

PROJECT_TOKEN: Final[str] = "{project}"
WHEEL_TOKEN: Final[str] = "{wheel}"
TMP_MASK: Final[str] = "<TMP>"
TIMESTAMP_MASK: Final[str] = "<TIMESTAMP>"
DURATION_MASK: Final[str] = "<DURATION>"
VERSION_MASK: Final[str] = "<PACKAGE_VERSION>"
#: Fields naming the STANDARD's version, never miri's. They are kept as
#: written: standard 0.12.0 and miri 0.12.0 share a number by chance,
#: and masking the first would fail its recording at miri's next bump.
UNMASKED_KEYS: Final[frozenset[str]] = frozenset({"standard_version"})
DIGEST_MASK: Final[str] = "<SHA256>"
#: Fields masked whole, whatever they hold, because no string pattern
#: catches them. `elapsed_ms` is the score run's time as an integer, so
#: the duration pattern never sees it. `sha256` is the scored wheel's
#: digest: the sample wheel's members carry the time it was built, so
#: its bytes differ on every run. Two runs on one fixed file carrying
#: one digest is tested in
#: `tests/unit/service/test_report_records_what_it_judged.py`.
MASKED_KEYS: Final[dict[str, str]] = {
    "elapsed_ms": DURATION_MASK,
    "sha256": DIGEST_MASK,
}
PYTHON_MASK: Final[str] = "<PYTHON>"
#: How a shape recording writes a field that may also be null.
NULLABLE_SHAPE: Final[str] = "{type_name}|NoneType"
NULL_TYPE: Final[str] = "NoneType"
#: The interpreter the build plan names to run the backend: this
#: machine's, spelled every way it may appear.
INTERPRETERS: Final[tuple[str, ...]] = tuple(
    sorted({sys.executable, str(Path(sys.executable).resolve())}, key=len, reverse=True)
)

TIMESTAMP: Final[re.Pattern[str]] = re.compile(
    r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?"
)
DURATION: Final[re.Pattern[str]] = re.compile(r"\d+(?:\.\d+)?\s?(?:ms|s)")

PACKAGE_INIT: Final[str] = '''"""A package with one documented callable."""


def hi() -> int:
    """Say hi.

    Returns:
        One.
    """
    return 1
'''
PYPROJECT: Final[str] = """[project]
name = "mypkg"
version = "0.1.0"
description = "A fixed project for the JSON contract recordings."

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"
"""


class Mode(StrEnum):
    """How much of an answer a recording holds."""

    EXACT = "exact"
    SHAPE = "shape"


class Case(BaseModel):
    """One recorded invocation.

    Attributes:
        name: The recording's name, also its file name.
        argv: The arguments after `miri --json`, with `{project}` and
            `{wheel}` standing for the fixtures.
        mode: Whether the whole answer or only its shape is recorded.
        nullable: In shape mode, fields that may be null on a correct run,
            each with the type it has when it is not. A field outside it
            must keep its recorded type exactly.
    """

    model_config = ConfigDict(frozen=True)

    name: str
    argv: tuple[str, ...]
    mode: Mode = Field(default=Mode.EXACT)
    nullable: dict[str, str] = Field(default_factory=dict)

    @property
    def command(self) -> str:
        """The command this case exercises, as `--describe` names it.

        Returns:
            The first argument.
        """
        return self.argv[0]


class Recording(BaseModel):
    """What a recording file holds.

    Attributes:
        argv: The invocation, with the fixture tokens left in.
        mode: exact or shape.
        exit_code: The process's exit status.
        output: The normalized answer.
    """

    model_config = ConfigDict(frozen=True)

    argv: tuple[str, ...]
    mode: Mode
    exit_code: int
    output: dict[str, object]


CASES: Final[tuple[Case, ...]] = (
    Case(name="check", argv=("check", PROJECT_TOKEN)),
    Case(name="validate", argv=("validate", PROJECT_TOKEN)),
    Case(name="score", argv=("score", WHEEL_TOKEN)),
    Case(name="changelog", argv=("changelog",)),
    Case(name="version", argv=("version",)),
    Case(name="conformance", argv=("conformance",)),
    Case(name="analyze-code", argv=("analyze-code", PROJECT_TOKEN), mode=Mode.SHAPE),
    Case(name="doctor", argv=("doctor",), mode=Mode.SHAPE),
    # `latest` and `update_available` are null when the release manifest
    # cannot be read (offline, or a runner over GitHub's rate limit), which
    # MIRI-CLI-027 makes a successful answer. Both answers are correct, so
    # the recording takes either and still fails any other type.
    Case(
        name="check-update",
        argv=("check-update",),
        mode=Mode.SHAPE,
        nullable={"latest": "str", "update_available": "bool"},
    ),
    # The plans Slice 2's confirm tokens will bind: what each writer
    # would touch, from the same setup as its run.
    Case(name="init--dry-run", argv=("init", PROJECT_TOKEN, "--dry-run")),
    Case(name="generate--dry-run", argv=("generate", PROJECT_TOKEN, "--dry-run")),
    Case(
        name="build--dry-run",
        argv=("build", "--project-path", PROJECT_TOKEN, "--dry-run"),
    ),
    # What plan_analyze_code's token binds: the tools, and which of them
    # run the project's build code.
    Case(
        name="analyze-code--dry-run",
        argv=("analyze-code", PROJECT_TOKEN, "--dry-run"),
    ),
    # Deprecated in 0.12.0; its NOT_IMPLEMENTED answer is the contract
    # until 0.14.0 removes it.
    Case(name="upgrade-metadata", argv=("upgrade-metadata", PROJECT_TOKEN)),
    # Serving takes stdout for the protocol; `--json` describes the server
    # and exits, which is the one-shot answer it has.
    Case(name="serve", argv=("serve",)),
)

#: Commands with no recording, and why. Every other command in
#: `--describe` must have one: see `test_every_command_is_recorded`.
NOT_RECORDED: Final[dict[str, str]] = {
    "consume": "consumer side; the recorded-surface tests drive it",
    "mcp": "a long-running server, not a one-shot answer",
    "trigger": "answers an event read from stdin; the plugin binding tests drive it",
}


def write_project(root: Path) -> Path:
    """Write the fixed project the recordings run against.

    Args:
        root: An empty folder.

    Returns:
        The project folder.
    """
    project = root / "proj"
    package = project / "src" / "mypkg"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text(PACKAGE_INIT)
    (project / "pyproject.toml").write_text(PYPROJECT)
    return project


def _mask(text: str, roots: tuple[str, ...]) -> str:
    """One string with everything that varies between runs masked.

    Args:
        text: A string leaf of an answer.
        roots: The temporary folder, spelled every way it may appear.

    Returns:
        The masked string.
    """
    for interpreter in INTERPRETERS:
        text = text.replace(interpreter, PYTHON_MASK)
    for root in roots:
        text = text.replace(root, TMP_MASK)
    text = TIMESTAMP.sub(TIMESTAMP_MASK, text)
    if DURATION.fullmatch(text):
        return DURATION_MASK
    if text == package_version():
        return VERSION_MASK
    return text


def normalized(value: object, roots: tuple[str, ...]) -> object:
    """An answer with every string leaf masked.

    Args:
        value: Part of a parsed answer.
        roots: The temporary folder, spelled every way it may appear.

    Returns:
        The same structure, masked.
    """
    if isinstance(value, dict):
        return {
            key: MASKED_KEYS.get(key)
            or (item if key in UNMASKED_KEYS else normalized(item, roots))
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [normalized(item, roots) for item in value]
    if isinstance(value, str):
        return _mask(value, roots)
    return value


def shape(
    answer: dict[str, object], nullable: dict[str, str] | None = None
) -> dict[str, object]:
    """The top-level fields of an answer and the type of each.

    Args:
        answer: A parsed answer.
        nullable: Fields that may be null, each with its type when it is not.
            Such a field records as `<type>|NoneType` when it holds either.

    Returns:
        Field name to JSON type name.
    """
    allowed = nullable or {}
    out: dict[str, object] = {}
    for key, value in answer.items():
        type_name = type(value).__name__
        expected = allowed.get(key)
        if expected is not None and type_name in (expected, NULL_TYPE):
            type_name = NULLABLE_SHAPE.format(type_name=expected)
        out[key] = type_name
    return out


@pytest.fixture(scope="module")
def answers(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Recording]:
    """Run every case once, through the real CLI, and normalize it.

    Args:
        tmp_path_factory: pytest's session-wide temporary folders.

    Returns:
        Case name to what it answered.
    """
    root = tmp_path_factory.mktemp("contract")
    project = write_project(root)
    wheels = root / "wheels"
    wheels.mkdir()
    wheel = build_sample_wheel(wheels)
    roots = tuple(sorted({str(root.resolve()), str(root)}, key=len, reverse=True))

    results: dict[str, Recording] = {}
    for case in CASES:
        args = [
            part.replace(PROJECT_TOKEN, str(project)).replace(WHEEL_TOKEN, str(wheel))
            for part in case.argv
        ]
        completed = subprocess.run(
            [sys.executable, "-m", "miri_py.app.cli", "--json", *args],
            capture_output=True,
            text=True,
            timeout=COMMAND_TIMEOUT_SECONDS,
            check=False,
        )
        answer = json.loads(completed.stdout)
        output = (
            shape(answer, case.nullable)
            if case.mode is Mode.SHAPE
            else normalized(answer, roots)
        )
        assert isinstance(output, dict)
        results[case.name] = Recording(
            argv=case.argv,
            mode=case.mode,
            exit_code=completed.returncode,
            output=output,
        )
    return results


@pytest.mark.parametrize("case", CASES, ids=[case.name for case in CASES])
def test_the_answer_matches_its_recording(
    case: Case, answers: dict[str, Recording]
) -> None:
    """A command's `--json` answer equals what was recorded for it.

    Args:
        case: The invocation.
        answers: What every case answered this run.
    """
    got = answers[case.name]
    path = RECORDINGS / f"{case.name}.json"

    if os.environ.get(RECORD_ENV):
        RECORDINGS.mkdir(parents=True, exist_ok=True)
        path.write_text(got.model_dump_json(indent=2) + "\n")

    assert path.is_file(), (
        f"no recording for {case.name}; record it with {RECORD_ENV}=1 and "
        "review the file before committing it"
    )
    recorded = Recording.model_validate_json(path.read_text())

    assert (
        got.exit_code == recorded.exit_code
    ), f"{case.name} exited {got.exit_code}, recorded {recorded.exit_code}"
    assert got.output == recorded.output, (
        f"{case.name} answered differently from its recording; if the change "
        f"is deliberate, re-record with {RECORD_ENV}=1 and review the diff"
    )


def test_every_command_is_recorded() -> None:
    """A command added to the CLI cannot slip past the contract.

    Each command `--describe` advertises either has a recording or a
    stated reason in `NOT_RECORDED`, and neither list names a command
    that no longer exists.
    """
    completed = subprocess.run(
        [sys.executable, "-m", "miri_py.app.cli", "--describe"],
        capture_output=True,
        text=True,
        timeout=COMMAND_TIMEOUT_SECONDS,
        check=True,
    )
    advertised = {
        command["name"] for command in json.loads(completed.stdout)["commands"]
    }
    covered = {case.command for case in CASES} | set(NOT_RECORDED)

    assert advertised == covered, (
        f"advertised but not recorded: {sorted(advertised - covered)}; "
        f"recorded but not advertised: {sorted(covered - advertised)}"
    )
