"""The driven-suite harness for Consumer conformance.

Producer conformance can be checked by inspecting an artifact. Consumer
conformance cannot: the obligations are about what a consumer *says*, so
the only way to check them is to run one against a package and read its
output. That is what this harness does — install a fixture variant, run
`miri consume` end to end, and hand the test the rendered text and the
machine payload together.

Asserting on rendered text is unusual and deliberate. The standard's
goldens state their expectations as regexes over consumer output, because
the failure mode they guard against is a consumer that computes the right
answer internally and then tells the user something else. A test that read
only the model would pass a consumer whose output contradicted it.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any, Final

import pytest
from click.testing import CliRunner
from pydantic import BaseModel, ConfigDict, Field

from miri_py.cli.main import miri
from tests.support.consumption import golden, make_installer  # noqa: F401

# Width wide enough that Rich does not wrap a sentence mid-phrase. The
# goldens match with `[^\n]{0,40}` windows, so a wrap inserted by the
# renderer would hide a phrase the check is looking for — the test would
# then pass for a reason unrelated to what the consumer said.
CONSOLE_WIDTH: Final[str] = "200"


class ConsumeRun(BaseModel):
    """One end-to-end `miri consume` invocation.

    Attributes:
        text: The human rendering, exactly as a user sees it.
        payload: The `--json` payload, parsed.
    """

    model_config = ConfigDict(frozen=True)

    text: str = Field(default="")
    payload: dict[str, Any] = Field(default_factory=dict)
    exit_code: int = Field(default=0)

    def json_text(self) -> str:
        """The machine payload as a single searchable string.

        Returns:
            The re-serialized payload, for assertions that a forbidden
            string is absent from *both* renderings.
        """
        return json.dumps(self.payload)


@pytest.fixture()
def install_variant(tmp_path: Path, monkeypatch) -> Callable[[str], str]:
    """Install fixture variants into a throwaway environment.

    Args:
        tmp_path: pytest's per-test temporary directory.
        monkeypatch: pytest's patcher.

    Returns:
        A callable taking a variant name and returning its import name.
    """
    return make_installer(tmp_path, monkeypatch)


@pytest.fixture()
def run_consume(monkeypatch) -> Callable[..., ConsumeRun]:
    """Drive `miri consume` and capture both renderings.

    Args:
        monkeypatch: pytest's patcher, used to fix the console width.

    Returns:
        A callable taking the package and any extra CLI arguments.
    """
    monkeypatch.setenv("COLUMNS", CONSOLE_WIDTH)
    monkeypatch.setenv("TERM", "dumb")
    runner = CliRunner()

    def _run(package: str, *args: str) -> ConsumeRun:
        human = runner.invoke(miri, ["consume", package, *args])
        machine = runner.invoke(miri, ["consume", package, *args, "--json"])
        payload: dict[str, Any] = {}
        if machine.output.strip():
            try:
                payload = json.loads(machine.output)
            except ValueError:
                payload = {}
        return ConsumeRun(text=human.output, payload=payload, exit_code=human.exit_code)

    return _run
