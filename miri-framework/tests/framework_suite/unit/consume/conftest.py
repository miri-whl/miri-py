"""The driven-suite harness for Consumer conformance.

Producer conformance can be checked by inspecting an artifact. Consumer
conformance cannot: the obligations are about what a consumer *says*, so
the only way to check them is to run one and read its output.

**The surface under this suite is recorded, not live.** Consumer
Conformance §6 clause 2 forbids driving the reference consumer against
the reference surface when the two share code under test, and ours do —
`BriefBuilder` defaults to the `MetadataProvider` this same project
ships. Driving it live made every consumer verdict depend on our surface
being right, so a shared mistake would have been invisible from both
sides while the suite stayed green. `RecordedSurface` replaces it with
envelopes authored from the Discovery Contract.

The *surface* is still tested live, against the same fixtures, in
`tests/unit/mcp/`. Splitting the two is the point: each suite tests one
implementation against the contract rather than against the other.

Asserting on rendered text is deliberate too. The standard's goldens
state their expectations as regexes over consumer output, because the
failure they guard against is a consumer that computes the right answer
internally and then tells the user something else.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any, Final

import pytest
from click.testing import CliRunner
from pydantic import BaseModel, ConfigDict, Field
from tests.support.consumption import golden, golden_patterns  # noqa: F401
from tests.support.recorded_surface import RecordedSurface

from miri_py.cli.main import miri

# Wide enough that Rich does not wrap a sentence mid-phrase. The goldens
# match with `[^\n]{0,40}` windows, so a wrap inserted by the renderer
# would hide a phrase the check looks for and the test would pass for a
# reason unrelated to what the consumer said.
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
def use_variant(monkeypatch) -> Callable[[str], str]:
    """Point `miri consume` at one variant's recorded surface.

    Args:
        monkeypatch: pytest's patcher.

    Returns:
        A callable taking a variant name and returning the package name
        to pass to the command.
    """
    from miri_framework.consume import BriefBuilder
    from miri_py.features.consume.service import consume as consume_service

    def _use(variant: str) -> str:
        surface = RecordedSurface(variant)

        def _bound(provider=None) -> BriefBuilder:
            """Build a consumer bound to the recorded surface.

            Args:
                provider: Ignored; the recording is the surface.

            Returns:
                The consumer under test, unmodified.
            """
            return BriefBuilder(provider=surface)

        monkeypatch.setattr(consume_service, "BriefBuilder", _bound)
        return surface.recording.package

    return _use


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
