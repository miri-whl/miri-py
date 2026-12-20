"""Unit tests for the branded PDF report renderer."""

from pathlib import Path

import pytest
from tests.unit.linter.checks.test_deprecation_coherence import COHERENT_OVERRIDES
from tests.unit.linter.checks.test_examples_discovery import RICH_OVERRIDES

from framework_suite.support import build_wheel, run_checks
from miri_framework.engine import CheckRegistry
from miri_framework.reporting.lint_report import LintReport
from miri_framework.reporting.pdf_report import (
    PdfRenderError,
    ReportArtifact,
    _presentation_rows,
    render_html,
    render_pdf,
)
from miri_framework.reporting.presentation import SectionTier
from miri_framework.reporting.report import build_lint_report


def chrome_available() -> bool:
    """Whether a Chrome/Chromium/Edge binary is discoverable."""
    from miri_framework.reporting.chrome_pdf import find_chrome

    return find_chrome() is not None


@pytest.fixture(scope="module")
def registry() -> CheckRegistry:
    """Load the vendored registry once per module."""
    return CheckRegistry.load()


def silver_report(tmp_path: Path, registry: CheckRegistry) -> LintReport:
    """A lint report for the maximal offline fixture.

    The model, not the document: `pdf_report` renders from the model,
    and `build_report` returns the wire form for published callers.
    """
    wheel = build_wheel(tmp_path, {**RICH_OVERRIDES, **COHERENT_OVERRIDES})
    outcomes = run_checks(wheel, registry)
    return build_lint_report(outcomes, registry, "example-pkg", "1.2.0")


def _measured_report() -> LintReport:
    """A report whose substance lenses were measured and maxed out.

    Every lens is at or past its target, which is the case that
    distinguishes the two tier ladders: on the section ladder these
    would all read `perfect`.

    Returns:
        The report.
    """
    from miri_framework.reporting.substance_models import SubstanceMetrics

    return LintReport.model_validate(
        {
            "scores": {
                "substance": SubstanceMetrics(
                    api_symbols=10,
                    symbols_exercised=10,
                    example_coverage=1.0,
                    symbols_mentioned=10,
                    docs_coverage=1.0,
                    purposes_fraction=1.0,
                    docstrings_documented=10,
                    docstrings_total=10,
                    patterns_naming_real=5,
                ).model_dump(),
            }
        }
    )


@pytest.mark.unit
class TestPresentationRows:
    """The renderer shapes report data without recomputing anything."""

    def test_rows_cover_every_outcome_in_checklist_order(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """Category groups cover all 40 outcomes in definition order."""
        categories, _failures = _presentation_rows(
            silver_report(tmp_path, registry), registry
        )
        row_count = sum(len(table.rows) for table in categories)
        # 40 -> 43 active at 0.6.0 (016 withdrawn, 041-044 added).
        assert row_count == 43
        assert categories[0].category == "Packaging Baseline"
        assert categories[0].section is not None

    def test_failures_carry_standard_fixes(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """Failed checks pair their violations with suggested_fix."""
        report = build_lint_report(
            run_checks(build_wheel(tmp_path), registry), registry, "pkg", "1.0"
        )
        _categories, failures = _presentation_rows(report, registry)
        assert failures
        assert all(failure.suggested_fix for failure in failures)
        assert all(failure.why for failure in failures)
        assert all(failure.compliant for failure in failures)
        # The definitions declare their own canonical page URLs; the
        # earlier lower-cased construction 404s on the real site.
        assert all(
            failure.docs_url.endswith(f"{failure.check_id}.html")
            for failure in failures
        )

    def test_section_bars_precompute_percentages(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """Bar rows mirror the report's sections with derived percentages."""
        from miri_framework.reporting.pdf_report import _section_bars

        report = silver_report(tmp_path, registry)
        bars = _section_bars(report)
        assert len(bars) == len(report.sections)
        assert all(0.0 <= bar.percent <= 100.0 for bar in bars)
        assert all(bar.tier is SectionTier.for_percent(bar.percent) for bar in bars)

    def test_substance_bars_are_models_not_dicts(self):
        """The lens rows were the one untyped thing the template read.

        A `list[dict[str, str | int]]` built from a literal, read by dot
        access beside five typed models doing the same job — so a
        renamed key would have produced a bar with no CSS class rather
        than an error.

        Measured metrics are attached directly rather than scored off a
        wheel: the shaping is what is under test, and a report with no
        substance yields no bars at all.
        """
        from miri_framework.reporting.pdf_summary import _substance_bars
        from miri_framework.reporting.presentation import SubstanceBar

        bars = _substance_bars(_measured_report())

        assert bars
        assert all(isinstance(bar, SubstanceBar) for bar in bars)
        assert all(isinstance(bar.tier, SectionTier) for bar in bars)
        assert all(0 <= bar.percent <= 100 for bar in bars)
        assert all(bar.label and bar.value for bar in bars)

    def test_a_lens_bar_never_claims_the_top_tier(self):
        """Saturating at a target is not the same as perfection.

        A lens caps at its own target, so a lens that merely met its
        target arrives at 100. On the section ladder that is the tier
        reserved for everything-earned, and this report's lenses are
        deliberately maxed out to prove the bars do not claim it.
        """
        from miri_framework.reporting.pdf_summary import _substance_bars

        bars = _substance_bars(_measured_report())

        assert any(bar.percent == 100 for bar in bars)
        assert all(bar.tier is not SectionTier.PERFECT for bar in bars)


@pytest.mark.unit
@pytest.mark.skipif(not chrome_available(), reason="no Chrome/Chromium found")
class TestPdfRendering:
    """Actual PDF output (needs an installed browser)."""

    def test_renders_valid_pdf(self, tmp_path: Path, registry: CheckRegistry):
        """The rendered file is a real PDF document."""
        target = tmp_path / "report.pdf"
        render_pdf(silver_report(tmp_path, registry), registry, target)
        assert target.read_bytes()[:5] == b"%PDF-"


@pytest.mark.unit
class TestHtmlRendering:
    """The same report, written out instead of printed and deleted.

    `render_pdf` built a complete HTML document, wrote it to a temporary
    file for Chrome to print, and deleted it. Chrome is an external
    binary a CI runner rarely has, so on those machines the only
    readable report was the terminal, which scrolls away. The document
    was always there; nothing exposed it.
    """

    def test_renders_a_complete_document(self, tmp_path: Path, registry: CheckRegistry):
        """A browser needs a doctype and a closed html element."""
        html = render_html(silver_report(tmp_path, registry), registry)

        assert html.startswith("<!DOCTYPE html>")
        assert html.rstrip().endswith("</html>")

    def test_the_document_is_self_contained(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """It has to open from disk, offline, with no sibling files.

        A report that fetches a stylesheet is a report that renders
        unstyled in the one place it matters: a CI artifact opened later
        on someone else's machine. The logo is inlined as a data URI for
        this reason.
        """
        html = render_html(silver_report(tmp_path, registry), registry)

        assert 'src="http' not in html
        assert "<link " not in html
        assert "<script" not in html

    def test_the_document_names_the_artifact_in_its_title(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """There was no title element at all.

        A PDF carries its identity in the page furniture, so nothing
        showed. Opened as HTML the same document is a browser tab, and
        an untitled tab shows a file path.
        """
        html = render_html(silver_report(tmp_path, registry), registry)

        assert "<title>" in html
        assert "example-pkg" in html.split("</title>")[0]

    def test_it_renders_without_a_browser(
        self, tmp_path: Path, registry: CheckRegistry, monkeypatch
    ):
        """The whole point of the format.

        `find_chrome` returning None makes `render_pdf` raise; HTML must
        not care, because the machines that lack a browser are exactly
        the ones that need a file they can read.
        """
        from miri_framework.reporting import chrome_pdf

        monkeypatch.setattr(chrome_pdf, "find_chrome", lambda: None)

        html = render_html(silver_report(tmp_path, registry), registry)

        assert html.startswith("<!DOCTYPE html>")

    def test_the_pdf_prints_the_same_document(
        self, tmp_path: Path, registry: CheckRegistry, monkeypatch
    ):
        """One renderer, so the two formats cannot drift apart.

        Without this, a fix made to the HTML path would quietly leave
        the PDF on the old markup.
        """
        captured: list[str] = []
        monkeypatch.setattr(
            "miri_framework.reporting.chrome_pdf.render_html_to_pdf",
            lambda document, path: captured.append(document),
        )
        report = silver_report(tmp_path, registry)

        render_pdf(report, registry, tmp_path / "report.pdf")

        assert captured, "render_pdf did not reach the renderer"
        assert captured[0] == render_html(report, registry)


@pytest.mark.unit
class TestGracefulDegradation:
    """Without a browser, rendering raises the installation hint."""

    def test_missing_browser_raises_hint(
        self, tmp_path: Path, registry: CheckRegistry, monkeypatch
    ):
        """No discoverable browser yields PdfRenderError with the hint."""
        from miri_framework.reporting import chrome_pdf

        monkeypatch.setattr(chrome_pdf, "find_chrome", lambda: None)
        with pytest.raises(PdfRenderError, match="Chrome"):
            render_pdf(silver_report(tmp_path, registry), registry, tmp_path / "x.pdf")


@pytest.mark.unit
class TestFirstMoveTriage:
    """Root-cause aggregation: N MUST failures → M root artifacts."""

    def _report(self) -> LintReport:
        """A minimal report shaped like the Patitur non-conforming run."""
        must = [
            "MIRI-PY-006",
            "MIRI-PY-007",
            "MIRI-PY-016",
            "MIRI-PY-018",
            "MIRI-PY-019",
        ]
        return LintReport.model_validate(
            {
                "must_failures": must,
                "outcomes": [
                    {"check_id": check_id, "status": "fail"} for check_id in must
                ],
                "scores": {"conformance_detail": {}, "core_conforming": False},
            }
        )

    def test_cascade_root_walks_to_the_ultimate_parent(self):
        """019 → 018 → 006 when the whole chain failed."""
        from miri_framework.reporting.pdf_report import _cascade_root

        failed = {"MIRI-PY-006", "MIRI-PY-018", "MIRI-PY-019"}
        assert _cascade_root("MIRI-PY-019", failed) == "MIRI-PY-006"

    def test_cascade_root_stops_at_a_passing_parent(self):
        """019 roots at 018 when the directory (006) exists."""
        from miri_framework.reporting.pdf_report import _cascade_root

        failed = {"MIRI-PY-018", "MIRI-PY-019"}
        assert _cascade_root("MIRI-PY-019", failed) == "MIRI-PY-018"

    def test_first_move_groups_by_root(self, registry: CheckRegistry):
        """Five MUST failures collapse to two roots; 006 clears three."""
        from miri_framework.reporting.pdf_report import _first_move

        report = self._report()
        failed = {entry.check_id for entry in report.outcomes}
        block = _first_move(report, registry, failed)

        assert block is not None
        assert block.total == 5
        roots = {group.root: group.clears for group in block.groups}
        assert set(roots) == {"MIRI-PY-006", "MIRI-PY-016"}
        assert set(roots["MIRI-PY-006"]) == {
            "MIRI-PY-007",
            "MIRI-PY-018",
            "MIRI-PY-019",
        }
        assert block.command

    def test_the_root_that_clears_the_most_comes_first(self, registry: CheckRegistry):
        """006 clears three checks and 016 none, so 006 leads whatever the input order.

        The server's instructions, its prompts and the producer skill tell
        an agent to take the first group, on the strength of this order.
        """
        from miri_framework.reporting.pdf_report import _first_move

        report = self._report()
        others = [check for check in report.must_failures if check != "MIRI-PY-016"]
        reordered = report.model_copy(
            update={"must_failures": ["MIRI-PY-016", *others]}
        )
        failed = {entry.check_id for entry in report.outcomes}
        block = _first_move(reordered, registry, failed)

        assert block is not None
        assert [group.root for group in block.groups] == [
            "MIRI-PY-006",
            "MIRI-PY-016",
        ]

    def test_no_must_failures_means_no_block(self, registry: CheckRegistry):
        """A conforming wheel renders no first-move banner."""
        from miri_framework.reporting.pdf_report import _first_move

        report = LintReport()
        assert _first_move(report, registry, set()) is None


@pytest.mark.unit
class TestIdentityLocalization:
    """Standard example copy is rewritten to the scored wheel."""

    ARTIFACT = ReportArtifact.model_validate(
        {
            "name": "acme-sdk",
            "version": "0.10.7",
            "purl": "pkg:pypi/acme-sdk@0.10.7",
        }
    )

    def test_placeholders_substitute(self):
        from miri_framework.reporting.pdf_report import _localize

        text = "add {{package}} at {{version}} ({{purl}})"
        assert (
            _localize(text, self.ARTIFACT)
            == "add acme-sdk at 0.10.7 (pkg:pypi/acme-sdk@0.10.7)"
        )

    def test_stranger_purls_become_the_wheel_purl(self):
        from miri_framework.reporting.pdf_report import _localize

        text = '"purl": "pkg:pypi/acme-billing@3.2.0"'
        assert _localize(text, self.ARTIFACT) == ('"purl": "pkg:pypi/acme-sdk@0.10.7"')

    def test_stranger_names_become_the_wheel_name(self):
        from miri_framework.reporting.pdf_report import _localize

        # A versioned token names a wheel FILE, so it localizes to a
        # filename that exists. It used to render `name@version`, which
        # no tool accepts — the fix cards were telling readers to run
        # `unzip -l dist/acme-sdk@0.10.7`.
        assert (
            _localize("install example_sdk-2.1.0 now", self.ARTIFACT)
            == "install acme_sdk-0.10.7-py3-none-any.whl now"
        )
        assert _localize("the weather-sdk-ng wheel", self.ARTIFACT) == (
            "the acme-sdk wheel"
        )

    def test_unknown_text_unchanged(self):
        from miri_framework.reporting.pdf_report import _localize

        assert _localize("no strangers here", self.ARTIFACT) == "no strangers here"


@pytest.mark.unit
class TestSkipAndVerdictPresentation:
    """Environmental skips and the verdict/core lines."""

    def test_skip_summary_separates_environmental_from_not_applicable(
        self, registry: CheckRegistry
    ):
        from miri_framework.reporting.pdf_report import _skip_summary

        report = LintReport.model_validate(
            {
                "outcomes": [
                    {
                        "check_id": "MIRI-PY-005",
                        "status": "skipped",
                        "skip_reason": "network_unavailable",
                    },
                    {
                        "check_id": "MIRI-PY-009",
                        "status": "skipped",
                        "skip_reason": "condition_not_applicable",
                    },
                    {"check_id": "MIRI-PY-001", "status": "pass"},
                ]
            }
        )
        summary = _skip_summary(report, registry)

        assert summary is not None
        assert summary.not_applicable == 1
        assert [entry.model_dump() for entry in summary.environmental] == [
            {"flag": "--network", "count": 1, "ids": ["MIRI-PY-005"]}
        ]

    def test_verdict_line_never_repeats_the_band(self):
        """The round-3 DX garble: band printed twice when non-conforming."""
        from miri_framework.reporting.pdf_report import _verdict_line

        # `must_failures` is carried twice — at report level, which the
        # schema requires, and on the detail, which is where the verdict
        # is decided. The builder fills both from one source; this
        # fixture sets both because it is not the builder.
        report = LintReport.model_validate(
            {
                "scores": {
                    "conformance_detail": {
                        "is_conforming": False,
                        "band": "non-conforming",
                        "must_failures": ["MIRI-PY-006", "MIRI-PY-016"],
                    }
                },
                "must_failures": ["MIRI-PY-006", "MIRI-PY-016"],
            }
        )
        line = _verdict_line(report)

        assert line.count("CONFORMING") == 1
        assert "2 MUST failed" in line

    def test_core_line_counts_the_on_ramp_distance(self, registry: CheckRegistry):
        from miri_framework.reporting.pdf_report import _core_line

        report = LintReport.model_validate(
            {
                "scores": {"core_conforming": False},
                "must_failures": ["MIRI-PY-006", "MIRI-PY-018", "MIRI-PY-019"],
            }
        )
        # 018 and 019 are Core; 006 is not.
        assert "2 Core check(s) still failing" in _core_line(report, registry)

    def test_core_line_conforming(self, registry: CheckRegistry):
        from miri_framework.reporting.pdf_report import _core_line

        report = LintReport.model_validate({"scores": {"core_conforming": True}})
        assert _core_line(report, registry) == "Miri Core profile: CONFORMING"


class TestFixCardsCiteTheirAuthority:
    """A card that says "PEP 770" must let the reader reach PEP 770.

    Definitions have always carried a standards trail — 15 of the
    MIRI-PY checks name 21 external documents between them — and the
    report parsed it into the model and dropped it. The result was a
    report that embedded 46 links, none of them to a PEP it cited by
    number, so the authority behind a MUST was unreachable text.
    """

    def _definition(self, registry: CheckRegistry, check_id: str) -> object:
        return registry.get(check_id)

    def test_external_references_reach_the_card(self, registry: CheckRegistry) -> None:
        """The PEP a check derives from is carried, with its url.

        This asserted the exact list `["PEP 770"]`, which is a claim
        about how many documents the committee cites rather than about
        this code. Standard 0.7.2 added CycloneDX and SPDX to the same
        check and the test failed, though nothing here was wrong —
        enriching the trail is the outcome we asked upstream for. It now
        asserts the one thing this code owes: that a named authority
        arrives with a url a reader can follow.
        """
        from miri_framework.reporting.pdf_report import REFERENCE_EXTERNAL

        definition = self._definition(registry, "MIRI-PY-024")
        external = [r for r in definition.references if r.type == REFERENCE_EXTERNAL]
        by_title = {r.title: r.url for r in external}
        assert "PEP 770" in by_title
        assert by_title["PEP 770"] == "https://peps.python.org/pep-0770/"
        assert all(url.startswith("https://") for url in by_title.values())

    def test_miri_documents_are_left_to_the_docs_link(
        self, registry: CheckRegistry
    ) -> None:
        """`spec` references are not repeated as authorities.

        The check id already links to the standard's page for this
        check; surfacing its own document again is a second route to
        one place, and the relative url would not resolve anyway.
        """
        from miri_framework.reporting.pdf_report import REFERENCE_EXTERNAL

        definition = self._definition(registry, "MIRI-PY-024")
        spec = [r for r in definition.references if r.type != REFERENCE_EXTERNAL]
        assert spec, "this check is expected to carry a spec reference too"
        assert all(not r.url.startswith("http") for r in spec)

    def test_a_card_carries_every_external_reference(self) -> None:
        """Several authorities all survive onto one card."""
        from miri_framework.reporting.presentation import Authority, FailureCard

        card = FailureCard(
            check_id="MIRI-PY-002",
            authorities=[
                Authority(title="PEP 639", url="https://peps.python.org/pep-0639/"),
                Authority(title="PEP 503", url="https://peps.python.org/pep-0503/"),
            ],
        )
        assert [a.title for a in card.authorities] == ["PEP 639", "PEP 503"]

    def test_a_card_without_authorities_renders_nothing(self) -> None:
        """A spec-only check shows no empty "Defined by" line."""
        from miri_framework.reporting.presentation import FailureCard

        assert FailureCard(check_id="MIRI-PY-006").authorities == []
