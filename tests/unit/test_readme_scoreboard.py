"""The README's scoreboard must match what the tool measures.

Its `python-wheel` row said 90/100 gold with health 99 while the tool
reported 79/100 silver by default, `cli` said 41/43 after both remaining
checks gained tests, and `consumer` said 15 checks after the 0.4.0
re-pin added two. The claim is public and the numbers were written by
hand, so nothing noticed.
"""

import json
import re
from pathlib import Path

import pytest

from miri_py.features.score.engine import CheckRegistry

PROJECT_ROOT = Path(__file__).resolve().parents[2]
README = PROJECT_ROOT / "README.md"


def _definition_paths(subdir: str) -> list[Path]:
    """One family's definition files, from the standard's package.

    Filtered by family rather than globbed from a directory: surface
    and consumer share `checks/consumption`, so a directory listing
    returns 36 for each of two families that carry 18 apiece and score
    on separate 100-point scales.

    Args:
        subdir: The family's historical mirror subdirectory.

    Returns:
        That family's YAML paths.
    """
    import miri_standard_checks

    family = {
        "": "MIRI-PY",
        "cli": "MIRI-CLI",
        "surface": "MIRI-SURFACE",
        "consumer": "MIRI-CONSUMER",
    }[subdir]
    return list(miri_standard_checks.checks(family=family))


# (family, subdirectory under checks/data)
FAMILIES = (("cli", "cli"), ("surface", "surface"), ("consumer", "consumer"))


def scoreboard_row(family_marker: str) -> str:
    """The README table row naming a family."""
    for line in README.read_text(encoding="utf-8").splitlines():
        if line.startswith("|") and family_marker in line:
            return line
    raise AssertionError(f"no scoreboard row for {family_marker}")


# A marker may claim several ids at once —
# `@pytest.mark.conformance("MIRI-CLI-025", "MIRI-CLI-027")` — so match
# the whole call and pull every id out of it. Reading only the first
# argument reported 41 of 43 for a family that pins all 43.
CONFORMANCE_MARKER = re.compile(r"@pytest\.mark\.conformance\(([^)]*)\)", re.S)
CHECK_ID = re.compile(r'"(MIRI-[A-Z]+-\d{3})"')


def _vendored_ids(subdir: str) -> set[str]:
    """Every check id the vendored mirror carries for one family.

    Args:
        subdir: The family's directory under `checks/data`.

    Returns:
        The ids, from the definition filenames.
    """
    return {path.stem for path in _definition_paths(subdir)}


def _claimed_ids() -> set[str]:
    """Every check id some test claims conformance to.

    Read from the markers directly rather than by running collection:
    `scripts/conformance_map.py` gets the same set by invoking pytest,
    which is not something a test can do to itself.

    Returns:
        The claimed ids.
    """
    claimed: set[str] = set()
    test_roots = (
        PROJECT_ROOT / "tests",
        PROJECT_ROOT / "miri-framework" / "tests",
    )
    for root in test_roots:
        for path in root.rglob("*.py"):
            for call in CONFORMANCE_MARKER.findall(path.read_text(encoding="utf-8")):
                claimed.update(CHECK_ID.findall(call))
    return claimed


@pytest.mark.unit
class TestScoreboardCounts:
    """Every check count is the number of definitions we vendor."""

    @pytest.mark.parametrize(("family", "subdir"), FAMILIES)
    def test_the_row_states_the_vendored_count(self, family: str, subdir: str):
        """A re-pin that adds checks must move the README with it."""
        vendored = len(_definition_paths(subdir))
        row = scoreboard_row(f"MIRI-{family.upper()}-*")
        assert f"| {vendored} |" in row, (family, vendored, row)

    @pytest.mark.parametrize(("family", "subdir"), FAMILIES)
    def test_the_row_states_the_coverage_it_actually_has(
        self, family: str, subdir: str
    ):
        """The pinned column is measured, not assumed.

        This asserted `{vendored}/{vendored} pinned` — that coverage is
        always complete. So when MIRI-CONSUMER-052 arrived unpinned at
        0.5.0, the test did not catch the README overstating: it
        *required* the overstatement, and the row claimed 18/18 against
        a real 17/18. A guard that can only be satisfied by one answer
        does not check that answer.
        """
        vendored = _vendored_ids(subdir)
        pinned = vendored & _claimed_ids()
        row = scoreboard_row(f"MIRI-{family.upper()}-*")

        assert f"{len(pinned)}/{len(vendored)} pinned" in row, (
            family,
            f"measured {len(pinned)}/{len(vendored)}",
            sorted(vendored - pinned),
            row,
        )

    def test_the_python_wheel_row_states_the_vendored_count(self):
        """python-wheel is scored, not pinned, but the count still counts."""
        vendored = len(list(CheckRegistry.load().active()))
        assert f"| {vendored} |" in scoreboard_row("MIRI-PY-*")


@pytest.mark.unit
class TestScoreboardScore:
    """The headline is the default run, not the best case."""

    def test_the_row_leads_with_the_offline_score(self):
        """A reader reproduces the headline with `miri score`, no flags.

        The row led with the capability ceiling, which is a number no
        default run produces.
        """
        row = scoreboard_row("MIRI-PY-*")
        _, _, rest = row.partition("by default")
        assert rest, "the row must name a default score"
        # `N/100, band` until 0.5.0. A score is now a percentage of the
        # weight that was assessed, so the denominator travels with it —
        # 100% of 55 and 100% of 64 are the same score over different
        # amounts of evidence — and a run with an unassessed MUST has a
        # grade of `undetermined` rather than a band.
        assert re.search(r"\*\*\d+% of \d+\*\* by default", row), row
        assert "undetermined" in row, row

    def test_the_claimed_scores_are_the_measured_ones(self):
        """Both numbers in the row come from a real run.

        Read from the report we generate for our own wheel rather than
        re-running `miri score` here: the ladder is verified in the
        dogfood gate, and this test pins that the README quotes it.
        """
        report = PROJECT_ROOT / ".generated/json/miri_py-0.2.0-py3-none-any.json"
        if not report.exists():
            pytest.skip("no generated report; run `miri score --format json`")
        scores = json.loads(report.read_text(encoding="utf-8"))["scores"]
        row = scoreboard_row("MIRI-PY-*")
        assert (
            f"**{scores['conformance']}% of {scores['effective_denominator']}**" in row
        )
        assert f"grade **{scores['grade']}**" in row
        # `:g`, not `:.0f`: 99.8 rounded to "100", so the row could only
        # pass by overstating health, and failed when it stated the truth.
        assert f"health {scores['health']:g}" in row


@pytest.mark.unit
class TestStatedCheckCounts:
    """Every prose claim of "N checks" must be the number we run.

    The scoreboard table was guarded; the sentences around it were not.
    So the 0.6.0 re-pin took the checklist from 40 to 43 and left five
    places saying 40 — `miri score --help`, the README's own lead
    paragraph, the shipped `examples/quickstart.py`, the api reference,
    and `usage-patterns.json`, which is generated FROM that example and
    so carried the false claim into the wheel. A count in prose goes
    stale exactly as silently as a count in a table.
    """

    # Any "<number> ... check(s)" claim, however the sentence is built:
    # "all 43 active standard-defined checks", "the 43 checks", "43
    # committee-defined checks".
    COUNT_CLAIM = re.compile(r"\b(\d{2})\b[^.\n]{0,40}?\bchecks?\b")
    # Files whose prose states the count for a reader.
    SOURCES = (
        "README.md",
        "src/miri_py/features/score/cli/score.py",
        "src/miri_py/examples/quickstart.py",
        "src/miri_py/docs/api_reference.md",
    )

    def test_no_file_states_a_count_we_do_not_run(self):
        """A stale count is a lie the tool tells about itself."""
        active = len(list(CheckRegistry.load().active()))
        wrong: list[tuple[str, str]] = []
        for relative in self.SOURCES:
            text = (PROJECT_ROOT / relative).read_text(encoding="utf-8")
            for line in text.splitlines():
                for claim in self.COUNT_CLAIM.findall(line):
                    # Two-digit numbers near the word "checks" that are
                    # not the active count: a weight, a port, a year
                    # would all be false positives, so only flag values
                    # in the plausible checklist range.
                    if int(claim) == active or not 30 <= int(claim) <= 99:
                        continue
                    wrong.append((relative, line.strip()))
        assert not wrong, f"these state a check count that is not {active}: {wrong}"


@pytest.mark.unit
class TestCapabilityFlagRows:
    """What the capability table promises each flag unlocks.

    The `--previous-release` row described two checks, silent removals
    and the grace period, when four declare the requirement: the
    migration guide and the uncovered delta were missing, and both are
    MUST. A reader gating a release on the table's word ran without the
    flag and got two forfeited MUST checks they had no reason to expect
    (miri-py #36, reported against the upstream checklist and true of
    this table too).
    """

    def test_the_previous_release_row_names_every_check_that_needs_it(self):
        """The row's ids are exactly the registry's, not a subset."""
        from miri_py.features.score.engine.models import Requirement

        needed = {
            check.id.rsplit("-", 1)[-1]
            for check in CheckRegistry.load().active()
            if Requirement.PREVIOUS_RELEASE in check.requirements
        }
        row = next(
            line
            for line in README.read_text(encoding="utf-8").splitlines()
            if line.startswith("| `--previous-release")
        )
        named = set(re.findall(r"`(\d{3})`", row))
        assert named == needed, (
            f"the README row names {sorted(named)}; the registry says "
            f"{sorted(needed)} require a previous release"
        )


@pytest.mark.unit
class TestStatedToolVersions:
    """Docs that show `miri version` must show the version we are.

    `plugin.json` said 0.7.2 at tag v0.8.1, and nothing noticed because
    the number was written by hand in a file no test read (miri-py
    #53). The install guide's "check that it landed" step had the same
    defect for longer: it showed `# miri 0.7.2` while the tool printed
    `miri 0.8.1`, so a reader following it to confirm a good install
    saw a mismatch and had no way to know which half was wrong.
    """

    #: A shown `miri version` output line, as a comment on the command
    #: or on its own, which is how every guide presents it.
    SHOWN_VERSION = re.compile(r"\bmiri (\d+\.\d+\.\d+)\b")
    DOCS = PROJECT_ROOT / "docs"

    def test_no_page_shows_a_version_we_are_not(self):
        """A shown version is a claim about the installed tool."""
        from miri_py._version import package_version

        ours = package_version()
        wrong: list[str] = []
        for page in sorted(self.DOCS.rglob("*.md")):
            for number, line in enumerate(
                page.read_text(encoding="utf-8").splitlines(), start=1
            ):
                # Only lines presenting the tool's own output. A prose
                # sentence about "miri 0.7.2 added X" is history and
                # stays true; `# miri 0.7.2` beside a command is a
                # claim about what the reader will see right now.
                if "#" not in line and not line.strip().startswith("miri "):
                    continue
                for shown in self.SHOWN_VERSION.findall(line):
                    if shown == ours:
                        continue
                    wrong.append(
                        f"{page.relative_to(PROJECT_ROOT)}:{number} shows "
                        f"miri {shown}: {line.strip()}"
                    )
        assert not wrong, f"these show a version that is not {ours}: {wrong}"


@pytest.mark.unit
class TestDocumentedErrorCodes:
    """The README table is where the error-code set is documented.

    `ErrorCode`'s own docstring says so, and MIRI-CLI-013 asks that the
    codes come "from a closed, documented set". Nothing checked that the
    table and the enum agreed, so a code could be added in one and not
    the other, and a caller branching on the documented set would never
    see it.
    """

    #: A code cell in the error-code table: `| \\`CODE\\` | meaning |`.
    TABLE_CODE = re.compile(r"^\|\s*`([A-Z][A-Z_]+)`\s*\|")

    def test_the_table_lists_every_code_the_cli_can_emit(self):
        """A code nobody documented is one nobody can branch on."""
        from miri_framework.cli.output import ErrorCode

        documented = {
            match.group(1)
            for line in README.read_text(encoding="utf-8").splitlines()
            if (match := self.TABLE_CODE.match(line))
        }
        emitted = {code.value for code in ErrorCode}
        missing = emitted - documented
        assert not missing, (
            f"these codes are emitted but absent from the README table: "
            f"{sorted(missing)}"
        )


@pytest.mark.unit
class TestDocumentedCommands:
    """The command reference must name the commands that exist.

    It listed `miri lint` with a deprecation note recommending `score`,
    and `validate-rules` among the commands taking `--json`. Both were
    removed, in 0.7.0 and 0.4.0, and the CLI answers them with a removal
    notice rather than a command. It also omitted `analyze-code`,
    `conformance` and `trigger` for as long as they had existed.

    A reference nobody checks documents the tool someone remembers.
    """

    #: The command named in a table row's first cell: `| \\`miri score
    #: WHEEL\\` | ... |`. A row for a global flag (`miri --describe`) is
    #: not a command and is skipped.
    TABLE_COMMAND = re.compile(r"^\|\s*`miri ([a-z][a-z-]*)[^`]*`\s*\|")

    def _documented(self) -> set[str]:
        """Commands the README's reference table names.

        Returns:
            The command words from the table's first column.
        """
        return {
            match.group(1)
            for line in README.read_text(encoding="utf-8").splitlines()
            if (match := self.TABLE_COMMAND.match(line))
        }

    def test_it_documents_no_command_that_was_removed(self):
        """A removed command in the reference is a broken instruction."""
        from miri_py.cli.main import miri

        gone = self._documented() - set(miri.commands)
        assert not gone, f"these are documented but are not commands: {sorted(gone)}"

    def test_it_documents_every_command_the_cli_offers(self):
        """An undocumented command is one nobody finds."""
        from miri_py.cli.main import miri

        live = {name for name, command in miri.commands.items() if not command.hidden}
        missing = live - self._documented()
        assert (
            not missing
        ), f"these commands are not in the reference: {sorted(missing)}"
