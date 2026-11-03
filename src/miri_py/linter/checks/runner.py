"""The python-wheel entry to the engine loop.

The loop itself is `miri_framework.engine.runner.run_checks`, family-agnostic
behind the ArtifactContext protocol. What is wheel-specific — and what
this module keeps — is constructing the context: the previous-release
chain and the network flag. Existing callers keep the same signature
they always had.
"""

from __future__ import annotations

from pathlib import Path

from miri_framework.engine.findings import CheckOutcome
from miri_framework.engine.registry import CheckRegistry
from miri_framework.engine.runner import (
    REQUIREMENT_SKIP_REASONS as REQUIREMENT_SKIP_REASONS,
)
from miri_framework.engine.runner import LinterCapabilities as LinterCapabilities
from miri_framework.engine.runner import run_checks as _run_engine

from .context import WheelContext


def run_checks(
    wheel_path: Path,
    registry: CheckRegistry,
    capabilities: LinterCapabilities | None = None,
    previous_wheel_path: Path | None = None,
    previous_wheel_paths: list[Path] | None = None,
) -> list[CheckOutcome]:
    """Execute every active check against the wheel at ``wheel_path``.

    Args:
        wheel_path: Path to the wheel archive to lint.
        registry: The vendored check definitions.
        capabilities: This run's operating capabilities; defaults to the
            offline, no-execution posture.
        previous_wheel_path: The prior release's wheel, enabling the
            previous-release capability for silent-removal detection.
        previous_wheel_paths: Ordered prior releases, newest first; two
            or more enable the grace-period check. Supersedes
            previous_wheel_path when given.

    Returns:
        One outcome per active check.
    """
    capabilities = capabilities or LinterCapabilities()
    chain_paths = previous_wheel_paths or (
        [previous_wheel_path] if previous_wheel_path is not None else []
    )
    if chain_paths and capabilities.previous_release is False:
        capabilities = capabilities.model_copy(update={"previous_release": True})
    previous_chain: WheelContext | None = None
    for chain_path in reversed(chain_paths):
        previous_chain = WheelContext(chain_path, previous_wheel=previous_chain)
    context = WheelContext(
        wheel_path,
        previous_wheel=previous_chain,
        network_allowed=capabilities.network,
        execution_allowed=capabilities.execution,
    )
    return _run_engine(context, registry, capabilities)
