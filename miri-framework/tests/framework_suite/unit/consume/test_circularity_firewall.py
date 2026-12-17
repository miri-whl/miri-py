"""The Circularity Firewall (Consumer Conformance §6), enforced.

miri-py ships both halves of MIRI: the surface that serves metadata and
the consumer that reads it. That makes a specific mistake very easy to
make and very hard to see — driving the consumer against our own surface,
so that both are graded on a single implementation agreeing with itself.
A bug shared between them stays invisible, and the suite reports 15/15
either way.

§6 states three requirements. Two of them are properties of how the tests
are written, and are asserted here:

1. **Checks derive from the specification, never from the
   implementation.** The consumer tests assert against the standard's own
   goldens, vendored from upstream at a pinned SHA.
2. **The reference consumer and reference surface MUST NOT share the code
   under test**; where they do, drive the consumer against recorded
   responses. Ours did share, so the suite now drives `RecordedSurface`,
   whose envelopes are authored from the Discovery Contract.
3. **Adversarial fixtures are authored against the threat model, not the
   tool.** They are upstream's, not ours — we did not write the attacks
   our consumer is asked to survive.

The strongest evidence is behavioural rather than structural: break the
surface and the consumer suite does not notice, because it is no longer
looking at it. That was verified by deliberately inverting the surface's
absent-versus-error decision — the single most consequential clause in
the Discovery Contract — after which `tests/unit/mcp` failed and this
suite stayed green. The tests below pin the structure that makes it hold.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest
from tests.support.recorded_surface import RECORDINGS_ROOT, Recording

# The variants the consumer suite drives. Each needs a recording, or a
# test would silently fall back to something else.
DRIVEN_VARIANTS = (
    "bare",
    "miri",
    "adversarial",
    "spoofed",
    "symlinked",
    "dynamic",
)

# The one miri_py module the recorded surface may import: the §4 envelope
# models are the contract's own shape, and a surface has to speak them to
# be a surface at all. Anything else would be the surface under test.
PERMITTED_IMPORT = "miri_py.features.consume.engine.envelope"


def _imported_modules(path: Path) -> set[str]:
    """Every module a source file imports, by dotted name.

    Args:
        path: The source file to scan.

    Returns:
        The imported module names, including those imported inside
        functions — a deferred import is still an import, and hiding a
        dependency inside a function body is exactly how an import-graph
        check gets defeated.
    """
    tree = ast.parse(path.read_text(encoding="utf-8"))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            modules.add(node.module)
    return modules


@pytest.mark.unit
def test_the_recorded_surface_does_not_import_the_live_one() -> None:
    """§6.2, checked the way §6 says to check it: by import graph."""
    from tests.support import recorded_surface

    imported = _imported_modules(Path(recorded_surface.__file__))
    from_miri = {name for name in imported if name.startswith("miri_py")}

    assert from_miri <= {PERMITTED_IMPORT}, (
        "the recorded surface reaches into miri_py beyond the envelope "
        f"models, which puts shared code back under test: {from_miri}"
    )


@pytest.mark.unit
def test_the_consumer_suite_never_constructs_the_live_surface() -> None:
    """No test may quietly reintroduce the live provider."""
    offenders: list[str] = []
    for module in sorted(Path(__file__).parent.glob("*.py")):
        imported = _imported_modules(module)
        if any("mcp.provider" in name for name in imported):
            offenders.append(module.name)
    assert offenders == [], f"consumer tests importing the live surface: {offenders}"


@pytest.mark.unit
@pytest.mark.parametrize("variant", DRIVEN_VARIANTS)
def test_every_driven_variant_has_a_recording(variant: str) -> None:
    """A variant with no recording would fall back to something else."""
    recording = Recording.load(variant)

    assert recording.package
    assert recording.purl.startswith("pkg:pypi/")
    assert recording.notes, (
        "a recording states why it answers as it does; one without that "
        "reasoning cannot be reviewed against the contract"
    )


@pytest.mark.unit
def test_recordings_declare_what_they_were_authored_from() -> None:
    """§6 turns on provenance: authored from the contract, not captured.

    A recording captured from our own surface would satisfy every other
    test here while defeating the entire point, and the two are
    indistinguishable by inspecting the values alone. The provenance
    statement is the reviewable artifact.
    """
    import json

    for variant in DRIVEN_VARIANTS:
        raw = json.loads((RECORDINGS_ROOT / f"{variant}.json").read_text())
        assert "Discovery Contract" in raw["$comment"]
        assert raw["authored_from"], f"{variant} does not say what it came from"


@pytest.mark.unit
def test_the_goldens_are_upstreams_not_ours() -> None:
    """§6.1 and §6.3: the checks and the attacks are the standard's.

    Fixtures we authored ourselves would let the consumer be graded
    against the attacks it already survives.
    """
    import json

    provenance = json.loads(
        (Path("tests/fixtures/consumption/PROVENANCE.json")).read_text()
    )
    assert provenance["upstream_repo"] == "miri-whl/miri-standard"
    assert provenance["commit_sha"], "the fixture pack is pinned to a commit"


@pytest.mark.unit
def test_recordings_live_outside_the_vendored_tree() -> None:
    """Authored recordings are not where a sync script can delete them.

    `sync_fixtures.py` is the sole writer of the vendored fixture
    directory and `rmtree`s it on every run. These recordings were
    written inside it once and vanished on the next sync — silently,
    because a deleted recording and an absent one are indistinguishable
    until a test asks for one. They now live beside it, and this fails if
    they are ever moved back.
    """
    from tests.support.consumption import FIXTURE_ROOT

    assert RECORDINGS_ROOT.is_dir()
    assert FIXTURE_ROOT not in RECORDINGS_ROOT.parents
    assert RECORDINGS_ROOT != FIXTURE_ROOT


@pytest.mark.unit
def test_the_two_upstream_pins_agree() -> None:
    """Checks and fixtures are vendored from the same upstream commit.

    They are separate sync scripts writing separate PROVENANCE files, so
    nothing forces them to agree — and they had drifted to different
    commits. The content happened to be identical, which is exactly why
    it went unnoticed: drift is only visible once it changes an answer.
    """
    import json
    from pathlib import Path

    # The checks pin is the installed package's, not a file in this
    # repository: the definitions are read from miri-standard-checks.
    import miri_standard_checks

    checks = miri_standard_checks.manifest()["checks_commit_sha"]
    fixtures = json.loads(
        Path("tests/fixtures/consumption/PROVENANCE.json").read_text()
    )["commit_sha"]
    assert checks == fixtures, (
        f"checks vendored at {checks[:12]}, fixtures at {fixtures[:12]} — "
        "re-run scripts/sync_fixtures.py at the installed package's commit"
    )
