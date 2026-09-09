"""Every shipped rule definition must actually load.

Twelve of this package's sixteen rules did not, for a whole release.
Each failed on one field — `category`, spelled `file_structure` where the
enum says `files` and `miri_metadata` where it says `miri-metadata` — and
the loader caught the ValidationError, matched it against two substrings,
and logged "Schema mismatch (non-critical)" at DEBUG.

Nothing above DEBUG ever said a check had stopped running. `miri lint`
reported a score computed from four rules while sixteen were shipped, and
the report gave no sign of the difference.

These tests are the gate that makes that impossible: a definition that
does not parse fails here, by name, with the reason.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from miri_py.linter.rules.models import RuleCategory, RuleSet

DEFINITIONS = Path(__file__).resolve().parents[4] / (
    "src/miri_py/linter/rules/definitions"
)


def _definition_files() -> list[Path]:
    """Every shipped rule definition.

    Returns:
        The JSON files, sorted.
    """
    return sorted(DEFINITIONS.rglob("*.json"))


@pytest.mark.unit
def test_the_definitions_directory_is_where_we_think_it_is() -> None:
    """A wrong path would make every test below vacuously pass."""
    assert DEFINITIONS.is_dir()
    assert _definition_files(), "no rule definitions found"


@pytest.mark.unit
@pytest.mark.parametrize("definition", _definition_files(), ids=lambda p: p.stem)
def test_every_definition_parses(definition: Path) -> None:
    """A definition that will not parse is a check that does not run."""
    try:
        RuleSet.model_validate(json.loads(definition.read_text()))
    except ValidationError as error:
        first = error.errors()[0]
        location = ".".join(str(part) for part in first["loc"])
        pytest.fail(
            f"{definition.name} does not load — its rules will not run. "
            f"First problem at {location}: {first['msg']}"
        )


@pytest.mark.unit
def test_every_declared_category_is_one_the_enum_names() -> None:
    """The mismatch that dropped twelve rules, asserted directly.

    Parsing already covers this, but the failure reads as a wall of
    enum members. This says the actual thing: a category nobody declared
    routes nowhere.
    """
    declared = {member.value for member in RuleCategory}
    for definition in _definition_files():
        payload = json.loads(definition.read_text())
        for rule in payload.get("rules", []):
            assert rule["category"] in declared, (
                f"{definition.name} rule {rule.get('code')} declares category "
                f"{rule['category']!r}, which RuleCategory does not name — "
                "the rule will be dropped at load"
            )


@pytest.mark.unit
def test_the_linter_registers_every_shipped_rule() -> None:
    """End to end: shipped on disk means enabled in the registry.

    The per-file test above proves each file parses. This proves nothing
    is lost between parsing and the registry — a duplicate code, a
    disabled default, a directory the loader does not walk.
    """
    from miri_py.core.models import AppConfig
    from miri_py.linter.main import MIRILinter

    on_disk = sum(
        len(json.loads(f.read_text()).get("rules", [])) for f in _definition_files()
    )
    registered = MIRILinter(AppConfig()).rule_registry.get_enabled_rules()

    assert (
        len(registered) == on_disk
    ), f"{on_disk} rules are shipped but {len(registered)} are enabled"


@pytest.mark.unit
def test_a_broken_definition_is_reported_not_swallowed(tmp_path, caplog) -> None:
    """The behaviour that hid the bug, now asserted against.

    A rule file that does not parse must produce a WARNING naming the
    file. It used to produce a DEBUG line calling the failure
    "non-critical", which is how the drop went unnoticed.
    """
    import logging

    from miri_py.linter.rules.loader import RuleLoader
    from miri_py.linter.rules.registry import RuleRegistry

    broken = tmp_path / "broken.json"
    broken.write_text(
        json.dumps(
            {
                "name": "Broken",
                "version": "1.0",
                "rules": [
                    {
                        "code": "BRK-001",
                        "name": "Broken rule",
                        "category": "not_a_category",
                        "severity": "error",
                        "description": "d",
                        "message": "m",
                    }
                ],
            }
        )
    )

    loader = RuleLoader(RuleRegistry())
    with caplog.at_level(logging.WARNING):
        rules = loader.load_rules_from_directory(tmp_path)

    assert rules == []
    assert any(
        "broken.json" in record.message and record.levelno >= logging.WARNING
        for record in caplog.records
    ), "a rule file that did not load was not reported at WARNING or above"


@pytest.mark.unit
def test_the_linter_finds_the_definitions_it_ships() -> None:
    """The loader must reach the directory, not just parse it.

    Every test above computes the definitions path from this file. That
    proves the JSON is well-formed, and proves nothing about whether
    MIRILinter can find it: `_load_built_in_rules` resolves
    BUILTIN_RULES_DIR against its own module's location and, on a miss,
    logs a warning and returns — leaving a linter with zero rules that
    still scores packages and still reports success.

    Moving that method into `linting/` put it one package deeper and did
    exactly that. Nothing failed; the suite stayed green. This asserts
    the count the loader actually ends up with.
    """
    from miri_py.core.models import AppConfig
    from miri_py.linter.main import MIRILinter

    loaded = MIRILinter(AppConfig()).rule_registry.get_enabled_rules()

    assert loaded, (
        "MIRILinter loaded no rules — it cannot find its own definitions "
        "directory. Check BUILTIN_RULES_DIR against the module that "
        "resolves it."
    )
    assert len(loaded) == len(
        {
            rule.code
            for definition in _definition_files()
            for rule in RuleSet.model_validate(json.loads(definition.read_text())).rules
        }
    ), "the linter loaded a different number of rules than are shipped"
