"""A failing check that tells the producer what to declare.

`miri score` on a wheel with no `agent-metadata/` printed eleven rows
reading `✗ fail  lifecycle.json` and no instruction anywhere. The
definitions carrying `suggested_fix` and `remediation` were loaded in
memory at that moment, and the prerequisite chain that collapses those
eleven failures into two roots was loaded with them. All of it reached
the PDF and nothing else, so the producers who most needed it were the
ones who never generated a PDF.

Two consumer teams reported the lifecycle checks as unsatisfiable in one
month. The remediation for the registry check names `[tool.miri.lifecycle]`
and shows the TOML; both teams read output that said which checks failed
and nothing about what to declare, and concluded the fields could not be
written truthfully.

The sharpest defect here is the one that would have shipped silently.
Rich reads a bracketed TOML table as style markup and prints nothing in
its place, so the renderer would have deleted the exact table name a
blocked producer came for, inside the one instruction that answers their
question.

Nothing here spells a check id. The cases are derived from the registry
and the policy: which checks name a TOML table, which offers both a
public and a private declaration, and which root has the most cascade
children. A check that gains bracketed fix copy next release is covered
without this file being touched.
"""

from __future__ import annotations

import io
import re
from collections import Counter
from typing import Final

import pytest
from rich.console import Console

from miri_framework.engine.policy import get_policy
from miri_framework.reporting.triage import failed_ids, first_move, localize
from miri_py.features.score.cli.render import render_first_move
from miri_py.features.score.engine import CheckRegistry, get_registry
from miri_py.features.score.engine.lint_report import LintReport

#: A TOML table as the fix copy writes one, which is also exactly what
#: Rich would read as a style tag and discard.
_TOML_TABLE: Final[re.Pattern[str]] = re.compile(r"\[(?:tool\.)?[a-z][a-z0-9._-]*\]")

#: The artifact name substituted into the standard's example copy.
_SCORED_NAME: Final[str] = "tinystat"


@pytest.fixture(scope="module")
def registry() -> CheckRegistry:
    """Load the vendored registry once per module.

    Returns:
        The check registry under test.
    """
    return CheckRegistry.load()


def _fix_copy(definition: object) -> str:
    """Every piece of fix text a definition carries, as one string.

    Args:
        definition: A check definition.

    Returns:
        Its one-line fix and its remediation steps, joined.
    """
    return " ".join(
        [
            getattr(definition, "suggested_fix", "") or "",
            *getattr(definition, "remediation", []),
        ]
    )


def _tables_named(registry: CheckRegistry) -> list[tuple[str, str]]:
    """Every (check, TOML table) pair the fix copy names.

    Args:
        registry: The check registry.

    Returns:
        One pair per table per check, so each table is asserted on its
        own and a swallowed one cannot hide behind a surviving sibling.
    """
    return [
        (definition.id, table)
        for definition in registry.active()
        for table in sorted(set(_TOML_TABLE.findall(_fix_copy(definition))))
    ]


def _offers_both_channels(registry: CheckRegistry) -> str:
    """The check whose steps cover a public and a private channel.

    Args:
        registry: The check registry.

    Returns:
        Its id. This is the check that proves truncating the steps to
        the first one would tell a private package to declare a public
        index.
    """
    for definition in registry.active():
        steps = " ".join(definition.remediation or [])
        if (
            "open-source" in steps
            and "private" in steps
            and len(definition.remediation) > 1
        ):
            return str(definition.id)
    pytest.skip("no check offers both a public and a private declaration")


def _widest_cascade() -> tuple[str, list[str]]:
    """The prerequisite with the most dependents, and those dependents.

    Returns:
        (root, children) read from the policy rather than written down,
        so the pair stays correct when the committee moves the chain.
    """
    get_registry()
    prerequisites = get_policy().prerequisites
    root, _ = Counter(prerequisites.values()).most_common(1)[0]
    children = sorted(
        child for child, parent in prerequisites.items() if parent == root
    )
    return str(root), children


def _report(*must: str) -> LintReport:
    """A report whose named MUST checks failed.

    Args:
        must: The failing check ids.

    Returns:
        The report with `first_move` attached, as the builder does.
    """
    report = LintReport.model_validate(
        {
            "must_failures": list(must),
            "artifact": {"name": _SCORED_NAME, "version": "1.0.0"},
            "outcomes": [{"check_id": check_id, "status": "fail"} for check_id in must],
            "scores": {"conformance_detail": {}, "core_conforming": False},
        }
    )
    return report.model_copy(
        update={
            "first_move": first_move(report, CheckRegistry.load(), failed_ids(report))
        }
    )


def _rendered(report: LintReport) -> str:
    """The terminal rendering of a report's first-move block.

    Args:
        report: The report to render.

    Returns:
        Plain text, wide enough that a wrap does not split a token the
        assertions look for.
    """
    out = io.StringIO()
    render_first_move(Console(file=out, width=200, no_color=True), report)
    return out.getvalue()


@pytest.mark.unit
class TestTheTableNameSurvivesTheRenderer:
    """Rich markup escaping, which is not cosmetic here.

    `console.print("[tool.miri.lifecycle] distribution = ...")` prints
    " distribution = ..." — Rich parses the brackets as a style and
    emits nothing for them. Unescaped, the renderer deletes the answer.
    """

    def test_some_check_names_a_toml_table(self, registry: CheckRegistry) -> None:
        """The guard: this file is pointless if no fix copy has one."""
        assert _tables_named(registry)

    def test_each_named_table_survives(self, registry: CheckRegistry) -> None:
        """Every TOML table the fix copy names is printed intact.

        Each table is asserted by name rather than by "contains a
        bracket": the steps also carry JSON arrays, so a bare bracket
        test passes on `["agent-metadata/*.json"]` while the table name
        beside it has been swallowed.

        Args:
            registry: The check registry.
        """
        missing = [
            (check_id, table)
            for check_id, table in _tables_named(registry)
            if table not in _rendered(_report(check_id))
        ]

        assert missing == []


@pytest.mark.unit
class TestEveryStepIsPublishedNotJustTheFirst:
    """The steps are alternatives, so one of them is not a summary."""

    def test_the_private_case_is_not_truncated_away(
        self, registry: CheckRegistry
    ) -> None:
        """A check offering both channels publishes both.

        Its first step declares the public index and a later one is the
        private case. Printing only the first tells a package that is
        not on a public index to declare that it is, which is the false
        claim the lifecycle table exists to prevent.

        Counted by bullet, not by keyword. Asserting that "private" and
        "open-source" both appear passes on the one-line `suggested_fix`
        alone, which names both channels in a single sentence — so that
        assertion survived a run with the steps truncated to the first.

        Args:
            registry: The check registry.
        """
        check_id = _offers_both_channels(registry)
        steps = registry.get(check_id).remediation

        rendered = _rendered(_report(check_id))

        assert rendered.count("•") == len(steps)

    def test_the_group_carries_the_copy_for_every_channel(
        self, registry: CheckRegistry
    ) -> None:
        """The fix rides the report, so the JSON channel gets it too.

        Looked up per renderer, it existed only in the renderer that did
        the lookup. The group is where all three channels read it.

        Args:
            registry: The check registry.
        """
        move = _report(_offers_both_channels(registry)).first_move

        assert move is not None
        assert move.groups[0].suggested_fix
        assert len(move.groups[0].steps) > 1


@pytest.mark.unit
class TestTheCascadeSetsTheSizeOfTheJob:
    """Many failures with one root is one piece of work, not many."""

    def test_children_are_counted_but_not_instructed(self) -> None:
        """The root is the only group; its children are listed on it.

        A fix line each would misreport the work: they re-evaluate on
        their own once their prerequisite passes.
        """
        root, children = _widest_cascade()

        move = _report(root, *children).first_move

        assert move is not None
        assert move.total == len(children) + 1
        assert [group.root for group in move.groups] == [root]
        assert set(move.groups[0].clears) == set(children)

    def test_the_cleared_list_stays_on_one_line(self) -> None:
        """Numeric suffixes, so the ids fit an indented line.

        Appended to the check name the list ran past 80 columns and Rich
        broke it mid-list, so two ids landed on separate lines and read
        as two separate facts.
        """
        root, children = _widest_cascade()
        numbers = ", ".join(child.rsplit("-", 1)[-1] for child in children)

        rendered = _rendered(_report(root, *children))

        assert f"clears {len(children)}: {numbers}" in rendered

    def test_a_conforming_wheel_renders_nothing(self) -> None:
        """No MUST failures, no block, no empty heading."""
        assert _rendered(LintReport()) == ""


@pytest.mark.unit
class TestTheCopyIsAboutThisWheel:
    """Stranger packages in the standard's examples are rewritten."""

    def test_the_scored_name_replaces_the_example_name(
        self, registry: CheckRegistry
    ) -> None:
        """A producer should not have to translate `example_sdk`.

        Args:
            registry: The check registry.
        """
        named = [
            definition.id
            for definition in registry.active()
            if "example_sdk" in _fix_copy(definition)
            or "example-sdk" in _fix_copy(definition)
        ]
        if not named:
            pytest.skip("no fix copy mentions the standard's example package")

        rendered = _rendered(_report(named[0]))

        assert _SCORED_NAME in rendered

    def test_a_symbol_claim_is_left_generic(self) -> None:
        """`example_sdk.Client` is not renamed to `tinystat.Client`.

        Substituting there asserts the wheel defines that symbol, which
        nothing in the triage has checked. Pinned at this level because
        the renderer is now what publishes this copy to a terminal.
        """
        artifact = _report().artifact

        assert localize("except example_sdk.AuthError:", artifact) == (
            "except example_sdk.AuthError:"
        )
