"""Every structural check's verdict on a corpus of wheels, pinned.

This is the proof bar the refactor was verified against: 1686 lines with
methods at nesting depth 11 became a 172-line dispatch plus five modules,
and the RECORD family was lifted onto `WheelArchive` — with **zero**
difference across all 182 cases at each step.

It stays because the remaining families have not been flattened yet. A
structural refactor that changes a verdict is a bug, and the only way to
know is to compare every check against every wheel before and after.

The corpus is built here rather than committed as binaries: eight
wheels, each shaped to reach a different branch. Eight of the twenty-six
checks are still not exercised by it — recorded in the golden as empty
results, so at minimum a change that makes one of them start firing is
visible.
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from miri_py.linter.rules.validators.config import ValidatorConfig
from miri_py.linter.rules.validators.wheel_structure import (
    WheelStructureCheck,
    WheelStructureValidator,
)

GOLDEN = (
    Path(__file__).resolve().parents[5] / "fixtures" / "wheel_corpus" / "golden.json"
)

CORPUS: dict[str, dict[str, str] | None] = {
    "good-1.0-py3-none-any.whl": {
        "pkg/__init__.py": "",
        "pkg/mod.py": "x = 1\n",
        "good-1.0.dist-info/": "",
        "good-1.0.dist-info/METADATA": "Metadata-Version: 2.1\nName: good\n",
        "good-1.0.dist-info/WHEEL": "Wheel-Version: 1.0\n",
        "good-1.0.dist-info/RECORD": "pkg/__init__.py,sha256=AAAA,0\ngood-1.0.dist-info/RECORD,,\n",
        "good-1.0.dist-info/top_level.txt": "pkg\n",
        "good-1.0.dist-info/INSTALLER": "pip\n",
    },
    "nodi-1.0-py3-none-any.whl": {"pkg/__init__.py": ""},
    "bd-1.0-py3-none-any.whl": {
        "pkg/__init__.py": "",
        "bd-1.0.dist-info/": "",
        "bd-1.0.dist-info/METADATA": "Metadata-Version: 2.1\n",
        "bd-1.0.dist-info/RECORD": "pkg/__init__.py,md5=zz,0\nbd-1.0.dist-info/RECORD,xxx,\nbroken line\n",
        "bd-1.0.data/": "",
        "bd-1.0.data/scripts/run.sh": "#!/bin/sh\n",
        "bd-1.0.data/nonsense/f.txt": "x",
    },
    "corrupt-1.0-py3-none-any.whl": None,  # not a zip
    "nopy-1.0-py3-none-any.whl": {
        "nopy-1.0.dist-info/": "",
        "nopy-1.0.dist-info/METADATA": "Metadata-Version: 2.1\n",
        "nopy-1.0.data/": "",
        "nopy-1.0.data/weird/x.txt": "x",
        "docs/guide.md": "# guide\n",
        "nopy-1.0.dist-info/docs/other.md": "# other\n",
    },
    "twin-9-py3-none-any.whl": {
        "pkg/__init__.py": "",
        "twin-9.dist-info/": "",
        "twin-9.dist-info/METADATA": "Metadata-Version: 2.1\n",
        "twin-9.dist-info/entry_points.txt": "[console_scripts]\nbad line without equals\n",
        "twin-9.dist-info/REQUESTED": "",
        "other.dist-info/": "",
        "other.dist-info/METADATA": "Metadata-Version: 2.1\n",
        "BADNAME.dist-info/": "",
    },
    # Three files under ONE invalid subdirectory. The structure check
    # used to report each file, so this wheel distinguishes "reports per
    # directory" from "reports per member" — the defect the DataTree
    # rewrite fixed.
    "dup-1.0-py3-none-any.whl": {
        "pkg/__init__.py": "",
        "dup-1.0.dist-info/": "",
        "dup-1.0.dist-info/METADATA": "Metadata-Version: 2.1\n",
        "dup-1.0.data/": "",
        "dup-1.0.data/nonsense/a.txt": "a",
        "dup-1.0.data/nonsense/b.txt": "b",
        "dup-1.0.data/nonsense/c.txt": "c",
    },
    # One data file inside a NESTED package. The package-data checks
    # tested every file against every package directory, so this file —
    # inside both pkg and pkg/sub — was counted twice and listed twice.
    "nested-1.0-py3-none-any.whl": {
        "pkg/__init__.py": "",
        "pkg/sub/__init__.py": "",
        "pkg/sub/config.yaml": "a: 1",
        "nested-1.0.dist-info/": "",
        "nested-1.0.dist-info/METADATA": "Metadata-Version: 2.1\n",
    },
    "mixed-1.0-py3-none-any.whl": {
        "pkg/__init__.py": "",
        "pkg/data/config.yaml": "a: 1\n",
        "pkg/assets/logo.png": "\x89PNG",
        "pkg/bin/tool.exe": "MZ",
        "mixed-1.0.data/": "",
        "mixed-1.0.data/data/thing.txt": "x",
        "mixed-1.0.data/purelib/pkg/extra.py": "y = 2\n",
        "mixed-1.0.dist-info/": "",
        "mixed-1.0.dist-info/METADATA": "Metadata-Version: 2.1\n",
        "mixed-1.0.dist-info/RECORD": "pkg/__init__.py,sha256=AAAA,0\n",
    },
}


@pytest.fixture(scope="module")
def corpus(tmp_path_factory) -> Path:
    """Build the wheel corpus once.

    Args:
        tmp_path_factory: pytest's session temp factory.

    Returns:
        The directory holding the wheels.
    """
    directory = tmp_path_factory.mktemp("wheel_corpus")
    for name, members in CORPUS.items():
        target = directory / name
        if members is None:
            target.write_bytes(b"not a zip at all")
            continue
        with zipfile.ZipFile(target, "w") as archive:
            for member, body in members.items():
                archive.writestr(member, body)
    return directory


def _verdicts(corpus: Path) -> dict[str, list[str]]:
    """Run every check against every wheel.

    Args:
        corpus: The wheel directory.

    Returns:
        "wheel::check" to sorted rendered issues.
    """
    validator = WheelStructureValidator()
    results: dict[str, list[str]] = {}
    for wheel in sorted(corpus.glob("*.whl")):
        for check in WheelStructureCheck:
            try:
                issues = validator.validate(
                    wheel,
                    {},
                    ValidatorConfig.model_validate({"check_type": check.value}),
                )
                rendered = sorted(
                    f"{issue.severity}|{issue.rule_code}|{issue.message}"
                    for issue in issues
                )
            except Exception as error:  # noqa: BLE001 - a raise IS the finding
                rendered = [f"RAISED|{type(error).__name__}|{error}"]
            results[f"{wheel.name}::{check.value}"] = rendered
    return results


@pytest.mark.unit
def test_no_check_changed_its_verdict(corpus: Path) -> None:
    """The refactor must not move a single answer.

    A structural change that alters a verdict is a bug, whatever the
    diff looks like. Regenerate the golden only when a behaviour change
    is intended, and say so in the commit.
    """
    expected = json.loads(GOLDEN.read_text())
    actual = _verdicts(corpus)

    differing = {
        key: (expected[key], actual.get(key))
        for key in expected
        if expected[key] != actual.get(key)
    }

    assert differing == {}, f"{len(differing)} check verdicts changed: " + "; ".join(
        sorted(differing)[:5]
    )


@pytest.mark.unit
def test_the_corpus_still_covers_what_it_covered(corpus: Path) -> None:
    """A shrinking corpus silently weakens the golden.

    The count is asserted rather than the identity, so adding a wheel is
    easy and losing one is loud.
    """
    exercised = {
        key.split("::")[1] for key, value in _verdicts(corpus).items() if value
    }

    assert len(exercised) >= 18, (
        f"corpus now exercises only {len(exercised)} of "
        f"{len(list(WheelStructureCheck))} checks"
    )
