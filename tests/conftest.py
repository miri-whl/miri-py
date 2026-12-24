"""
Global pytest configuration and fixtures.

This file configures pytest behavior for the entire test suite,
including warning suppression and common fixtures.
"""

import os
import warnings
from collections.abc import Generator
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    # Public as pytest.TerminalReporter only from pytest 8.
    from _pytest.terminal import TerminalReporter


def pytest_configure(config: pytest.Config) -> None:
    """Configure pytest with custom settings.

    Args:
        config: The pytest configuration object.
    """
    # Set environment variable to disable Rich Jupyter detection
    os.environ["RICH_NO_JUPYTER"] = "1"

    # Suppress Rich ipywidgets warnings globally
    warnings.filterwarnings(
        "ignore",
        message='install "ipywidgets" for Jupyter support',
        category=UserWarning,
        module="rich.live",
    )


@pytest.fixture(autouse=True)
def suppress_rich_warnings() -> Generator[None, None, None]:
    """Automatically suppress Rich warnings for all tests.

    Yields:
        Nothing; the fixture only scopes the warning filter.
    """
    # Set environment to disable Rich Jupyter features
    old_jupyter = os.environ.get("RICH_NO_JUPYTER")
    os.environ["RICH_NO_JUPYTER"] = "1"

    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore",
            message='install "ipywidgets" for Jupyter support',
            category=UserWarning,
        )
        yield

    # Restore original environment
    if old_jupyter is None:
        os.environ.pop("RICH_NO_JUPYTER", None)
    else:
        os.environ["RICH_NO_JUPYTER"] = old_jupyter


#: pytest-randomly's plugin name, and the option that holds its seed.
RANDOMLY_PLUGIN = "randomly"
RANDOMLY_SEED_OPTION = "randomly_seed"


def pytest_terminal_summary(
    terminalreporter: "TerminalReporter",
    exitstatus: int,
    config: pytest.Config,
) -> None:
    """Print the order's seed last, where `-q` still shows it.

    pytest-randomly puts the seed in the report header, which `-q` hides,
    and CI runs with `-q`. A failure that depends on test order can only
    be replayed with the seed, so the summary repeats it. Under xdist the
    controller prints it once; the workers have no terminal.

    Args:
        terminalreporter: The run's terminal reporter.
        exitstatus: The run's exit status.
        config: The pytest configuration object.
    """
    if hasattr(config, "workerinput"):
        return
    if not config.pluginmanager.hasplugin(RANDOMLY_PLUGIN):
        return
    seed = config.getoption(RANDOMLY_SEED_OPTION)
    terminalreporter.write_line(f"test order: --randomly-seed={seed}")


# ---------------------------------------------------------------------------
# Conformance traceability (phase 0.3).
#
# miri-py is the SUBJECT of three check families (cli, surface, consumer) it
# does not implement a scorer for. A test pins its conformance claim with
# `@pytest.mark.conformance("MIRI-CLI-032")`; collection then verifies the id
# actually exists in a vendored family, so a claim can never silently name a
# check the standard renamed, renumbered, or withdrew.
# ---------------------------------------------------------------------------

CONFORMANCE_MARKER = "conformance"
CONFORMANCE_MAP_OPTION = "--conformance-map"


def pytest_addoption(parser: pytest.Parser) -> None:
    """Register the conformance-map output option.

    Args:
        parser: The pytest command-line parser.
    """
    parser.addoption(
        CONFORMANCE_MAP_OPTION,
        action="store",
        default=None,
        metavar="PATH",
        help="write the claimed check-id -> tests map as JSON to PATH",
    )


def pytest_collection_modifyitems(
    session: pytest.Session, config: pytest.Config, items: list[pytest.Item]
) -> None:
    """Validate conformance claims and optionally emit the coverage map.

    Args:
        session: The pytest session.
        config: The pytest config (carries the output option).
        items: The collected test items.

    Raises:
        pytest.UsageError: When a test claims a check id that no vendored
            family defines.
    """
    import json as json_module
    from pathlib import Path as PathType

    from miri_framework.config import configure_from_package
    from miri_framework.engine.families import CheckTarget, checks_for

    # Loading families needs the engine wired; this is the PRODUCT's
    # test root, so it wires the product. miri-framework/tests has its
    # own conftest for the Stage-F lift.
    configure_from_package("miri_py")

    known: dict[str, str] = {}
    for target in CheckTarget:
        for check_id in checks_for(target).ids():
            known[check_id] = target.value

    claims: dict[str, list[str]] = {}
    unknown: list[str] = []
    for item in items:
        for mark in item.iter_markers(CONFORMANCE_MARKER):
            for check_id in mark.args:
                if check_id not in known:
                    unknown.append(f"{check_id} (claimed by {item.nodeid})")
                claims.setdefault(check_id, []).append(item.nodeid)

    if unknown:
        raise pytest.UsageError(
            "conformance claims name checks no vendored family defines: "
            + "; ".join(sorted(unknown))
        )

    destination = config.getoption(CONFORMANCE_MAP_OPTION)
    if destination:
        payload = {
            "claims": {
                check_id: {"target": known[check_id], "tests": sorted(set(tests))}
                for check_id, tests in sorted(claims.items())
            }
        }
        PathType(destination).write_text(
            json_module.dumps(payload, indent=2), encoding="utf-8"
        )


@pytest.fixture(scope="session")
def own_agent_metadata() -> Path:
    """This package's own `agent-metadata/`, generated when absent.

    `agent-metadata/` is a build artifact: gitignored and produced at
    build time, because MIRI-PY-011 requires the metadata to carry a
    build-window timestamp. It is therefore absent from a clean
    checkout.

    Several tests drive it deliberately — no upstream fixture variant
    ships an `api-graph.json`, so a fixture-based graph test would skip
    and the walk would go unexercised. But "this package ships one" was
    only true on a machine where someone had already run a build, which
    is every developer's and no CI runner's: the tests passed locally
    and failed on first push.

    `api-graph.json` needs asking for twice over — `include-api-graph`
    is false in this project's own config, so neither `miri generate`
    nor `miri build` produces it here.

    Returns:
        The metadata directory, with every document present.
    """
    from pathlib import Path

    from miri_py.features.generate.engine.generator import MetadataGenerator

    repo_root = Path(__file__).resolve().parent.parent
    metadata_dir = repo_root / "src" / "miri_py" / "agent-metadata"
    required = ("sdk-manifest.json", "api-graph.json")

    if all((metadata_dir / name).exists() for name in required):
        return metadata_dir

    MetadataGenerator(project_path=repo_root).generate_all_metadata(
        include_api_graph=True
    )

    missing = [name for name in required if not (metadata_dir / name).exists()]
    if missing:
        pytest.skip(f"could not generate {', '.join(missing)} for this package")
    return metadata_dir
