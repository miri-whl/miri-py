"""The run does the work the plan describes.

`miri generate --help` promises that "both read it from the generator,
so the preview cannot describe work the run does not do". That was
false. Four document writers carried
`if path.exists() and not self.force: return`, and `miri generate` had
no `--force` flag, so on any project that had generated once before,
three of six documents were skipped while the results table printed
each one as generated and the command exited 0.

The visible consequence was a stamp spread. A plain run moved only
`lifecycle.json`, leaving this project's own metadata carrying three
different `generated_at` values almost nine hours apart — the
cross-file spread `MIRI-PY-011` fails beyond its twenty-four hour
tolerance, and `MIRI-PY-011` is a MUST. So the generator drifted its
own output toward failing one of its own checks, and could not be used
to correct it.

The plan is now the only decision point, and it already separates
regenerate (`WRITE`) from preserve-content (`REFRESH_STAMP`).
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import pytest

from miri_py.features.generate.engine.generator import MetadataGenerator, PlannedAction

pytestmark = pytest.mark.unit

# One build run's stamps belong together. The check's own tolerance is
# a day; a generator that cannot keep its documents inside a minute is
# not writing them in one pass.
ONE_RUN_SECONDS = 60


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A minimal generatable project."""
    root = tmp_path / "demo_proj"
    package = root / "demo_pkg"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text('"""Demo."""\n\n__all__ = ["greet"]\n')
    (package / "api.py").write_text(
        '"""API."""\n\n\ndef greet(name: str) -> str:\n'
        '    """Greet someone.\n\n    Args:\n        name: Who.\n\n'
        '    Returns:\n        A greeting.\n    """\n    return f"hi {name}"\n'
    )
    (root / "pyproject.toml").write_text(
        '[project]\nname = "demo-pkg"\nversion = "1.0.0"\n'
    )
    examples = package / "examples"
    examples.mkdir()
    (examples / "quickstart.py").write_text(
        '"""Quickstart: call the package once and print what came back."""\n\n\ndef main() -> None:\n    """Run the example."""\n    print("ok")\n\n\nif __name__ == "__main__":\n    main()\n'
    )
    return root


def _stamps(output_dir: Path) -> dict[str, dt.datetime]:
    """Every document's `generated_at`, parsed."""
    found: dict[str, dt.datetime] = {}
    for path in sorted(output_dir.glob("*.json")):
        stamp = json.loads(path.read_text()).get("generated_at")
        if stamp:
            found[path.name] = dt.datetime.fromisoformat(stamp)
    return found


class TestPlanParity:
    """What the plan promises, the run delivers."""

    def test_a_second_run_rewrites_everything_the_plan_writes(
        self, project: Path
    ) -> None:
        """Generating twice regenerates, rather than skipping.

        The second run is the one that mattered: the guards only fired
        when the file already existed, so a first run on a clean tree
        always looked correct, and the whole suite ran on clean trees.

        Checked by modification time rather than by content, because a
        rerun a second later produces byte-identical output — the
        stamps are written to second precision — and a skipped write
        and an identical rewrite are indistinguishable by content.
        """
        generator = MetadataGenerator(project_path=project)
        generator.generate_all_metadata()

        planned_writes = {
            entry.name
            for entry in generator.plan_metadata()
            if entry.action is PlannedAction.WRITE
        }
        assert planned_writes, "the plan writes nothing"

        before = {
            name: (generator.output_dir / name).stat().st_mtime_ns
            for name in planned_writes
            if (generator.output_dir / name).exists()
        }
        assert before, "the first run produced none of the planned documents"

        results = MetadataGenerator(project_path=project).generate_all_metadata()

        untouched = sorted(
            name
            for name, mtime in before.items()
            if (generator.output_dir / name).stat().st_mtime_ns == mtime
        )
        assert not untouched, (
            f"the plan says WRITE for {untouched} and the run did not touch "
            "them - the preview is describing work the run does not do"
        )
        for name in planned_writes:
            assert results.get(name) is True, f"{name} planned but not generated"

    def test_one_run_leaves_one_stamp(self, project: Path) -> None:
        """Every document a run writes shares that run's stamp.

        This is the clause `MIRI-PY-011` fails on, and the state a
        plain `miri generate` used to produce: one document moved, the
        rest frozen at whenever they were last forced.
        """
        generator = MetadataGenerator(project_path=project)
        generator.generate_all_metadata()
        MetadataGenerator(project_path=project).generate_all_metadata()

        stamps = _stamps(generator.output_dir)
        assert len(stamps) >= 2, f"expected several documents, got {sorted(stamps)}"
        spread = (max(stamps.values()) - min(stamps.values())).total_seconds()
        assert spread <= ONE_RUN_SECONDS, (
            f"stamps spread {spread:.0f}s across one run: "
            + ", ".join(f"{n}={v.isoformat()}" for n, v in sorted(stamps.items()))
        )

    def test_a_hand_authored_guide_is_preserved(self, project: Path) -> None:
        """Regenerating everything must not mean rewriting everything.

        `migration-guide.json` is planned as `REFRESH_STAMP`, not
        `WRITE`, because its content is not derivable from one version's
        source. Removing the force guards must not have taken this with
        it.
        """
        generator = MetadataGenerator(project_path=project)
        generator.generate_all_metadata()

        guide = generator.output_dir / "migration-guide.json"
        guide.write_text(
            json.dumps(
                {
                    "generated_at": "2020-01-01T00:00:00+00:00",
                    "hand_written": "do not lose me",
                },
                indent=2,
            )
        )

        planned = {entry.name: entry.action for entry in generator.plan_metadata()}
        assert planned.get("migration-guide.json") is PlannedAction.REFRESH_STAMP

        MetadataGenerator(project_path=project).generate_all_metadata()
        after = json.loads(guide.read_text())
        assert after["hand_written"] == "do not lose me"
        assert (
            after["generated_at"] != "2020-01-01T00:00:00+00:00"
        ), "the stamp should move with the run even though content is kept"
