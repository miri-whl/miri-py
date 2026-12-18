"""An installed package's tool results must be readable by the console.

`StandardWHLResult`'s four external-tool fields are typed
`ExternalToolResult`. Pydantic does not coerce on assignment, so a raw
dict assigned to one of them stays a dict — and the console reads
`.available` and `.passed` off it.

That combination shipped for exactly one code path: the installed-package
branch built four dicts by hand while the wheel branch built models. No
test rendered the console for an installed package, so nothing caught it.
These tests do.
"""

from __future__ import annotations

import pytest

from miri_py.features.analyze.engine.integrations import ExternalToolResult
from miri_py.linter.models.layers import StandardWHLResult

TOOL_FIELDS = (
    "check_wheel_contents_result",
    "twine_check_result",
    "pydistcheck_result",
    "pyroma_result",
)


def _result() -> StandardWHLResult:
    """A minimal layer result.

    Returns:
        The result.
    """
    return StandardWHLResult(
        is_valid=True,
        score=1.0,
        wheel_structure_valid=True,
        metadata_complete=True,
        dependencies_valid=True,
        platform_compatible=True,
    )


@pytest.mark.unit
@pytest.mark.parametrize("field", TOOL_FIELDS)
def test_the_installed_package_branch_records_models(field: str) -> None:
    """Every tool field must hold a model the console can read."""
    from pathlib import Path

    from miri_py.core.models import AppConfig
    from miri_py.linter.models.results import PackageInfo
    from miri_py.linter.validators.standard_whl import StandardWHLValidator

    result = _result()
    StandardWHLValidator(AppConfig())._set_installed_package_integration_results(
        result,
        PackageInfo(
            name="demo",
            version="1.0.0",
            path=Path("/tmp/demo"),
            package_type="installed",
            size_bytes=0,
            created_at=None,
        ),
    )

    recorded = getattr(result, field)
    assert isinstance(recorded, ExternalToolResult), (
        f"{field} holds a {type(recorded).__name__}; the console reads "
        f"`.available` off it and would raise"
    )
    assert recorded.available is False
    assert recorded.reason


@pytest.mark.unit
@pytest.mark.parametrize("field", TOOL_FIELDS)
def test_a_recorded_result_answers_what_the_console_asks(field: str) -> None:
    """The four attributes the renderer reads must all resolve."""
    result = _result()
    setattr(result, field, ExternalToolResult(passed=None, available=False))

    recorded = getattr(result, field)
    assert recorded.available is False
    assert recorded.passed is None
    assert recorded.reason == ""
    assert recorded.issues == []


@pytest.mark.unit
def test_extra_keys_a_tool_adds_survive() -> None:
    """`agent_check` is set only on the installed-package path."""
    recorded = ExternalToolResult(
        passed=None, available=False, agent_check="structure analysis"
    )

    assert recorded.model_dump()["agent_check"] == "structure analysis"
